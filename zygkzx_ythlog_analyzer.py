#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# ============================================================
# SpringBoot 应用日志分析工具
# ============================================================
#
# 使用示例：
#
# 1. 分析单个日志文件
# python .\zygkzx_ythlog_analyzer.py -f .\application.log
#
# 2. 分析整个日志目录
# python .\zygkzx_ythlog_analyzer.py -d .\2026-08-22
#
# 3. 指定并行线程数
# python .\zygkzx_ythlog_analyzer.py -d .\2026-08-22 -w 4
#
# 4. 指定输出目录
# python .\zygkzx_ythlog_analyzer.py -d .\2026-08-22 -o .\report
#
# 5. 指定单个文件和输出目录
# python .\zygkzx_ythlog_analyzer.py ^
#     -f .\application.log ^
#     -o .\report
#
# 6. 指定目录、线程和输出目录
# python .\zygkzx_ythlog_analyzer.py ^
#     -d .\2026-08-22 ^
#     -w 4 ^
#     -o .\report
#
# 7. 指定输出文件名前缀
# python .\zygkzx_ythlog_analyzer.py ^
#     -d .\2026-08-22 ^
#     --prefix my_log
#
# 参数：
#
# -f, --file
#     分析单个日志文件。
#
# -d, --dir
#     分析日志目录，递归扫描 *.log。
#
# -w, --workers
#     并行线程数，默认 8。
#
# -o, --output
#     HTML、Excel 输出目录，默认 report。
#
# --prefix
#     输出文件名前缀。
#     默认 zygkzx_ythwfw_log
#
# 注意：
# -f 和 -d 二选一。
#
# ============================================================

import os
import re
import random
import argparse
import hashlib
import html

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from string import Template

try:
    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter
except ImportError:
    print("错误：请安装 openpyxl：pip install openpyxl")
    raise SystemExit(1)


# ============================================================
# 常量
# ============================================================

TIME_RE = re.compile(
    r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d+"
)

BUSINESS_PREFIXES = (
    "com.csg.",
    "com.haiyisoft.",
)

FRAMEWORK_PREFIXES = (
    "org.springframework.",
    "org.apache.",
    "org.hibernate.",
    "java.lang.",
    "java.util.",
    "java.io.",
    "java.net.",
    "java.sql.",
    "java.lang.reflect.",
    "jdk.internal.reflect.",
    "java.base/",
    "jakarta.servlet.",
    "javax.servlet.",
    "sun.",
    "com.zaxxer.",
    "com.cvicse.bixi.",
    "com.cvicse.inforsuite.",
)

SQL_KEYS = (
    "sqlgrammar",
    "sqlexception",
    "jdbc exception",
    "syntax error",
    "duplicate key",
    "unique constraint",
    "deadlock",
    "lock timeout",
    "connection refused",
    "connection timed out",
    "too many connections",
    "relation ",
    "column ",
    "does not exist",
    "postgresql",
    "gaussdb",
    "psqlexception",
    "errorcode",
)

INTERFACE_KEYS = (
    "feign",
    "restserviceexception",
    "resttemplate",
    "httpclient",
    "socketexception",
    "connectexception",
    "connection refused",
    "connection timed out",
    "remote service",
    "远程服务",
    "服务调用",
)

JVM_KEYS = (
    "nullpointerexception",
    "outofmemoryerror",
    "stackoverflowerror",
    "classnotfoundexception",
    "nosuchmethodexception",
    "numberformatexception",
)


# ============================================================
# 微服务对照表
#
# 每一项：
# 微应用英文 | 模块 | 微服务名称 | 微服务英文
#
# 原 Excel 中合并单元格导致的空白已经在这里展开。
# ============================================================

SERVICE_ROWS = [

    # mk-ams-bi
    ("mk-ams-bi", "抄核（崔兆峰）", "电价微服务",
     "gbc-ebsc-elecprice-service"),
    ("mk-ams-bi", "抄核（崔兆峰）", "月度计划微服务",
     "gbc-ebsc-mrplan-service"),
    ("mk-ams-bi", "抄核（崔兆峰）", "月度抄表微服务",
     "gbc-ebsc-mr-service"),
    ("mk-ams-bi", "抄核（崔兆峰）", "月度核算微服务",
     "gbc-ebsc-calc-service"),
    ("mk-ams-bi", "抄核（崔兆峰）", "月度发行微服务",
     "gbc-ebsc-invoicing-service"),
    ("mk-ams-bi", "抄核（崔兆峰）", "账单微服务",
     "gbc-ebsc-bill-service"),
    ("mk-ams-bi", "抄核（崔兆峰）", "退补工单微服务",
     "gbc-ebsc-workorder-service"),
    ("mk-ams-bi", "抄核（崔兆峰）", "计费辅助微服务",
     "gbc-ebsc-assist-service"),
    ("mk-ams-bi", "抄核（崔兆峰）", "算费后台服务微服务",
     "gbc-ebsc-calcengine-service"),
    ("mk-ams-bi", "抄核（崔兆峰）", "计费外部渠道接口微服务",
     "gbc-ebsc-external-service"),
    ("mk-ams-bi", "抄核（崔兆峰）", "计费外部接口微服务",
     "gbc-ebsc-restful-service"),
    ("mk-ams-bi", "抄核（崔兆峰）", "模拟算费微服务",
     "gbc-ebsc-simulation-service"),
    ("mk-ams-bi", "抄核（崔兆峰）", "月度开放微服务",
     "gbc-ebsc-monthlyplan-service"),
    ("mk-ams-bi", "抄核（崔兆峰）", "费控日开放微服务",
     "gbc-ebsc-dailyplan-service"),
    ("mk-ams-bi", "抄核（崔兆峰）", "费控日抄表算费微服务",
     "gbc-ebsc-dailycharge-service"),
    ("mk-ams-bi", "抄核（崔兆峰）", "月度抄表算费流程微服务",
     "gbc-ebsc-chargeflow-service"),
    ("mk-ams-bi", "抄核（崔兆峰）", "费控日抄表算费流程微服务",
     "gbc-ebsc-dailychargeflow-service"),
    ("mk-ams-bi", "抄核（崔兆峰）", "计费中心APP个性化微服务",
     "gbc-ebsc-app-service"),

    # mk-ams-ac
    ("mk-ams-ac", "收款（崔兆峰）", "收退费微服务",
     "gbc-assc-charge-service"),
    ("mk-ams-ac", "收款（崔兆峰）", "对账微服务",
     "gbc-assc-check-service"),
    ("mk-ams-ac", "收款（崔兆峰）", "欠费微服务",
     "gbc-assc-arrears-service"),
    ("mk-ams-ac", "收款（崔兆峰）", "催收微服务",
     "gbc-assc-collection-service"),
    ("mk-ams-ac", "收款（崔兆峰）", "信用评价微服务",
     "gbc-assc-credit-service"),
    ("mk-ams-ac", "收款（崔兆峰）", "票单微服务",
     "gbc-assc-invoice-service"),
    ("mk-ams-ac", "收款（崔兆峰）", "费控微服务",
     "gbc-assc-costcntl-service"),
    ("mk-ams-ac", "收款（崔兆峰）", "账务辅助微服务",
     "gbc-assc-assist-service"),
    ("mk-ams-ac", "收款（崔兆峰）", "账务外部接口微服务",
     "gbc-assc-restful-service"),
    ("mk-ams-ac", "收款（崔兆峰）", "银电联网微服务",
     "gbc-assc-bankpower-service"),
    ("mk-ams-ac", "收款（崔兆峰）", "账务中心APP个性化微服务",
     "gbc-assc-app-service"),

    # mk-ams-wo
    ("mk-ams-wo", "业扩管理(杨泽星 张伟)", "业务报装管理微服务",
     "gbc-wosc-apply-service"),
    ("mk-ams-wo", "业扩管理(杨泽星 张伟)", "勘察装拆管理微服务",
     "gbc-wosc-prospecting-service"),
    ("mk-ams-wo", "业扩管理(杨泽星 张伟)", "供用电合同及供电方案管理微服务",
     "gbc-wosc-contract-service"),
    ("mk-ams-wo", "业扩管理(杨泽星 张伟)", "业扩工程管理微服务",
     "gbc-wosc-project-service"),
    ("mk-ams-wo", "业扩管理(杨泽星 张伟)", "工作单管理微服务",
     "gbc-wosc-workorder-service"),
    ("mk-ams-wo", "业扩管理(杨泽星 张伟)", "外部集成协同管理微服务",
     "gbc-wosc-integrate-service"),
    ("mk-ams-wo", "业扩管理(杨泽星 张伟)", "报表统计查询管理微服务",
     "gbc-wosc-report-service"),
    ("mk-ams-wo", "业扩管理(杨泽星 张伟)", "电网档案管理微服务",
     "gbc-wosc-powergrid-service"),
    ("mk-ams-wo", "业扩管理(杨泽星 张伟)", "客户档案管理微服务",
     "gbc-wosc-customer-service"),
    ("mk-ams-wo", "业扩管理(杨泽星 张伟)", "业扩中心APP个性化微服务",
     "gbc-wosc-app-service"),

    # mk-ams-sv
    ("mk-ams-sv", "渠道管理（卜宪祥）", "诉求处理微服务",
     "gbc-cssc-appealprocess-service"),
    ("mk-ams-sv", "渠道管理（卜宪祥）", "业务分析微服务",
     "gbc-cssc-busianalysis-service"),
    ("mk-ams-sv", "渠道管理（卜宪祥）", "工作管理微服务",
     "gbc-cssc-workmgt-service"),
    ("mk-ams-sv", "渠道管理（卜宪祥）", "渠道管理微服务",
     "gbc-cssc-channelmgt-service"),
    ("mk-ams-sv", "渠道管理（卜宪祥）", "知识管理微服务",
     "gbc-cssc-knowledgemgt-service"),
    ("mk-ams-sv", "渠道管理（卜宪祥）", "外部集成管理微服务",
     "gbc-cssc-restful-service"),

    # mk-ams-so
    ("mk-ams-so", "评价反馈管理（卜宪祥）", "评价管理微服务",
     "gbc-cssc-evaluationmgt-service"),
    ("mk-ams-so", "评价反馈管理（卜宪祥）", "考核管理微服务",
     "gbc-cssc-assessmgt-service"),
    ("mk-ams-so", "评价反馈管理（卜宪祥）", "调度管理微服务",
     "gbc-cssc-dispatchmgt-service"),

    # mk-ams-sr
    ("mk-ams-sr", "客户管理（卜宪祥）", "客户管理微服务",
     "gbc-cssc-customermgt-service"),
    ("mk-ams-sr", "客户管理（卜宪祥）", "活动管理微服务",
     "gbc-cssc-eventmgt-service"),
    ("mk-ams-sr", "客户管理（卜宪祥）", "产品管理微服务",
     "gbc-cssc-productmgt-service"),
    ("mk-ams-sr", "客户管理（卜宪祥）", "客服中心APP个性化微服务",
     "gbc-cssc-app-service"),

    # mk-ams-ts
    ("mk-ams-ts", "市场化交易（柳晓鹏）", "市场化档案微服务",
     "gbc-tssc-files-service"),
    ("mk-ams-ts", "市场化交易（柳晓鹏）", "市场化月度抄表微服务",
     "gbc-tssc-mr-service"),
    ("mk-ams-ts", "市场化交易（柳晓鹏）", "市场化月度结算微服务",
     "gbc-tssc-settle-service"),
    ("mk-ams-ts", "市场化交易（柳晓鹏）", "现货日清结算微服务",
     "gbc-tssc-spotsettle-service"),
    ("mk-ams-ts", "市场化交易（柳晓鹏）", "现货准入微服务",
     "gbc-tssc-spotaccess-service"),
    ("mk-ams-ts", "市场化交易（柳晓鹏）", "市场化对外接口微服务",
     "gbc-tssc-restful-service"),
    ("mk-ams-ts", "市场化交易（柳晓鹏）", "市场化交易APP个性化微服务",
     "gbc-tssc-app-service"),

    # mk-ams-pe
    ("mk-ams-pe", "购电交易（柳晓鹏）", "电厂档案微服务",
     "gbc-pesc-files-service"),
    ("mk-ams-pe", "购电交易（柳晓鹏）", "新能源日清结算微服务",
     "gbc-pesc-nedaysettle-service"),
    ("mk-ams-pe", "购电交易（柳晓鹏）", "新能源月度结算微服务",
     "gbc-pesc-nemonthsettle-service"),
    ("mk-ams-pe", "购电交易（柳晓鹏）", "市场化日清结算微服务",
     "gbc-pesc-mtdaysettle-service"),
    ("mk-ams-pe", "购电交易（柳晓鹏）", "非新能源结算微服务",
     "gbc-pesc-monthsettle-service"),
    ("mk-ams-pe", "购电交易（柳晓鹏）", "跨省跨区结算微服务",
     "gbc-pesc-crossprsettle-service"),
    ("mk-ams-pe", "购电交易（柳晓鹏）", "绿证核发微服务",
     "gbc-pesc-gcissuance-service"),
    ("mk-ams-pe", "购电交易（柳晓鹏）", "购电数据分析微服务",
     "gbc-pesc-datasa-service"),
    ("mk-ams-pe", "购电交易（柳晓鹏）", "购电模拟算费微服务",
     "gbc-pesc-simulation-service"),
    ("mk-ams-pe", "购电交易（柳晓鹏）", "购电对外接口微服务",
     "gbc-pesc-restful-service"),
    ("mk-ams-pe", "购电交易（柳晓鹏）", "购电与结算APP个性化微服务",
     "gbc-pesc-appl-service"),

    # mk-ams-mc
    ("mk-ams-mc", "电力市场建设（柳晓鹏）", "市场建设业务办理微服务",
     "gbc-mcsc-process-service"),
    ("mk-ams-mc", "电力市场建设（柳晓鹏）", "市场建设外接口微服务",
     "gbc-mcsc-restful-service"),
    ("mk-ams-mc", "电力市场建设（柳晓鹏）", "市场建设APP个性化微服务",
     "gbc-mcsc-app-service"),

    # mk-ams-mt
    ("mk-ams-mt", "计量（姜博）", "项目微服务",
     "gbc-mmsc-pmo-service"),
    ("mk-ams-mt", "计量（姜博）", "需求需用微服务",
     "gbc-mmsc-annualdemand-service"),
    ("mk-ams-mt", "计量（姜博）", "建档检定微服务",
     "gbc-mmsc-assetarchive-service"),
    ("mk-ams-mt", "计量（姜博）", "计量包微服务",
     "gbc-mmsc-mtwarehouse-service"),
    ("mk-ams-mt", "计量（姜博）", "计量总线微服务",
     "gbc-mmsc-mtbus-service"),
    ("mk-ams-mt", "计量（姜博）", "领用竣工微服务",
     "gbc-mmsc-prerun-service"),
    ("mk-ams-mt", "计量（姜博）", "计量装拆微服务",
     "gbc-mmsc-install-service"),
    ("mk-ams-mt", "计量（姜博）", "计量运维微服务",
     "gbc-mmsc-runfault-service"),
    ("mk-ams-mt", "计量（姜博）", "计量退运微服务",
     "gbc-mmsc-returnscrap-service"),
    ("mk-ams-mt", "计量（姜博）", "计量质量微服务",
     "gbc-mmsc-equipquality-service"),
    ("mk-ams-mt", "计量（姜博）", "实验室微服务",
     "gbc-mmsc-labmanage-service"),
    ("mk-ams-mt", "计量（姜博）", "施工微服务",
     "gbc-mmsc-construction-service"),
    ("mk-ams-mt", "计量（姜博）", "计量中心APP个性化微服务",
     "gbc-mmsc-app-service"),

    # mk-ams-tm
    ("mk-ams-tm", "班组标准化（周慎河）", "班组计划微服务",
     "gbc-tmsc-plan-service"),
    ("mk-ams-tm", "班组标准化（周慎河）", "班组工作票微服务",
     "gbc-tmsc-workticket-service"),
    ("mk-ams-tm", "班组标准化（周慎河）", "班组工作台管理微服务",
     "gbc-tmsc-workbench-service"),
    ("mk-ams-tm", "班组标准化（周慎河）", "班组班务微服务",
     "gbc-tmsc-classaffairs-service"),
    ("mk-ams-tm", "班组标准化（周慎河）", "班组APP个性化微服务",
     "gbc-tmsc-app-service"),

    # mk-ams-ec
    ("mk-ams-ec", "用检（周慎河）", "用检微服务",
     "gbc-ecsc-elecinspect-service"),
    ("mk-ams-ec", "用检（周慎河）", "用检APP个性化微服务",
     "gbc-ecsc-app-service"),

    # mk-ams-de
    ("mk-ams-de", "需求侧（柳晓鹏）", "需求侧微服务",
     "gbc-desc-demandside-service"),
    ("mk-ams-de", "需求侧（柳晓鹏）", "需求侧对外接口微服务",
     "gbc-desc-restful-service"),
    ("mk-ams-de", "需求侧（柳晓鹏）", "需求侧APP个性化微服务",
     "gbc-desc-app-service"),

    # mk-ams-ne
    ("mk-ams-ne", "新能源档案（杨泽星）", "新能源档案外部接口微服务",
     "gbc-nesc-integrate-service"),
    ("mk-ams-ne", "新能源档案（杨泽星）", "新能源业务报装管理微服务",
     "gbc-nesc-apply-service"),
    ("mk-ams-ne", "新能源档案（杨泽星）", "新能源勘察装拆管理微服务",
     "gbc-nesc-prospecting-service"),
    ("mk-ams-ne", "新能源档案（杨泽星）", "新能源合同、协议、方案管理微服务",
     "gbc-nesc-contract-service"),
    ("mk-ams-ne", "新能源档案（杨泽星）", "新能源工程管理微服务",
     "gbc-nesc-project-service"),
    ("mk-ams-ne", "新能源档案（杨泽星）", "工作单管理微服务",
     "gbc-nesc-workorder-service"),
    ("mk-ams-ne", "新能源档案（杨泽星）", "新能源档案微服务",
     "gbc-nesc-newenergy-service"),
    ("mk-ams-ne", "新能源档案（杨泽星）", "新能源档案APP个性化微服务",
     "gbc-nesc-app-service"),

    # mk-ams-lm
    ("mk-ams-lm", "线损（周慎河）", "线损微服务",
     "gbc-lmsc-lineloss-service"),
    ("mk-ams-lm", "线损（周慎河）", "线损APP个性化微服务",
     "gbc-lmsc-app-service"),

    # mk-ams-mi
    ("mk-ams-mi", "稽查（周慎河）", "稽查微服务",
     "gbc-misc-inspect-service"),
    ("mk-ams-mi", "稽查（周慎河）", "稽查APP个性化微服务",
     "gbc-misc-app-service"),

    # mk-ams-po
    ("mk-ams-po", "停电（周慎河）", "停电微服务",
     "gbc-posc-outage-service"),
    ("mk-ams-po", "停电（周慎河）", "停电APP个性化微服务",
     "gbc-posc-app-service"),

    # mk-ams-common
    ("mk-ams-common", "公共服务中心（张牧阳）", "定时任务微服务",
     "gbc-pssc-taskschedule-service"),
    ("mk-ams-common", "公共服务中心（张牧阳）", "公共支撑微服务",
     "gbc-pssc-syssupport-service"),
    ("mk-ams-common", "公共服务中心（张牧阳）", "工单微服务",
     "gbc-pssc-workflow-service"),
    ("mk-ams-common", "公共服务中心（张牧阳）", "工作流引擎微服务",
     "gbc-workflow-engine-service"),
    ("mk-ams-common", "公共服务中心（张牧阳）", "外部接口微服务",
     "gbc-pssc-restful-service"),
    ("mk-ams-common", "公共服务中心（张牧阳）", "引擎微服务",
     "gbc-pssc-engin-service"),
    ("mk-ams-common", "公共服务中心（张牧阳）", "接口基础平台微服务",
     "gbc-pssc-interfaceplat-service"),
    ("mk-ams-common", "公共服务中心（张牧阳）", "公共服务中心APP个性化微服务",
     "gbc-pssc-app-service"),

    # 报表
    ("mk-ams-report", "报表微服务", "报表微服务",
     "gbc-pssc-report-service"),

    # 消息中心
    ("mk-ams-message", "消息中心微服务", "消息中心微服务",
     "gbc-pssc-message-service"),

    # mk-ams-ai
    ("mk-ams-ai", "人工智能中心", "智能助手微服务",
     "gbc-ai-assistant-service"),
    ("mk-ams-ai", "人工智能中心", "智能推荐微服务",
     "gbc-ai-recommend-service"),
    ("mk-ams-ai", "人工智能中心", "智能提醒微服务",
     "gbc-ai-remind-service"),
    ("mk-ams-ai", "人工智能中心", "智能文档微服务",
     "gbc-ai-doc-service"),
    ("mk-ams-ai", "人工智能中心", "智能问数微服务",
     "gbc-ai-data-service"),
    ("mk-ams-ai", "人工智能中心", "智能运营微服务",
     "gbc-ai-operation-service"),

    # 大屏展示
    ("", "大屏静态资源", "大屏展示微服务",
     "gbc-mkpv-panoramicview-service"),
]


SERVICE_MAPPING = {
    service_en.lower(): {
        "app": app,
        "module": module,
        "service_name": service_name,
        "service_en": service_en,
    }
    for app, module, service_name, service_en in SERVICE_ROWS
}


# ============================================================
# HTML 转义
# ============================================================

def esc(text):
    if text is None:
        return ""
    return html.escape(str(text), quote=True)


# ============================================================
# 处理日志中的字面量 \n \t
# ============================================================

def normalize_log_escaped_newlines(text):
    if not text:
        return text

    text = text.replace("\\r\\n", "\n")
    text = text.replace("\\n", "\n")
    text = text.replace("\\r", "\r")
    text = text.replace("\\t", "\t")

    return text


# ============================================================
# 动态值归一化
# ============================================================

def normalize_dynamic_values(text):
    if not text:
        return ""

    lines = text.splitlines()
    result = []

    for line in lines:
        line = line.lower()

        line = re.sub(
            r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d+",
            "<TIME>",
            line
        )

        line = re.sub(
            r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-"
            r"[0-9a-f]{4}-[0-9a-f]{12}\b",
            "<UUID>",
            line,
            flags=re.I
        )

        line = re.sub(
            r"\b(?:\d{1,3}\.){3}\d{1,3}\b",
            "<IP>",
            line
        )

        line = re.sub(
            r"\b[0-9a-f]{16,}\b",
            "<TOKEN>",
            line,
            flags=re.I
        )

        line = re.sub(
            r"(token|traceid|chainid|requestid|taskid|sessionid)"
            r"\s*[:=]\s*[^,\s}\]]+",
            r"\1=<DYNAMIC>",
            line,
            flags=re.I
        )

        line = re.sub(
            r"\b\d+\b",
            "<NUM>",
            line
        )

        line = re.sub(
            r"\s+",
            " ",
            line
        ).strip()

        result.append(line)

    return "\n".join(result)


# ============================================================
# 删除归一化第一行中的日志前缀
#
# 例如：
# <TIME> [http-nio-8280-exec-7] error xxx
#
# 变成：
# xxx
# ============================================================

def remove_normalized_log_prefix(line):
    if not line:
        return line

    s = line.strip()

    s = re.sub(
        r"^<TIME>\s*"
        r"\[[^\]]+\]\s*"
        r"(?:error|warn|warning|info|debug|trace)"
        r"\s*[:\-]?\s*",
        "",
        s,
        flags=re.I
    )

    return s.strip()


# ============================================================
# 归一化
#
# 只保留：
# 第一行
# Caused by
# Caused by
#
# 不保留 at。
# ============================================================

def normalize_error(text):
    if not text:
        return ""

    text = normalize_log_escaped_newlines(text)
    text = normalize_dynamic_values(text)

    text = re.sub(
        r"\(\w+\.java:\d+\)",
        "(JAVA_LINE)",
        text
    )

    lines = text.splitlines()

    if not lines:
        return ""

    result = []

    first = remove_normalized_log_prefix(lines[0])

    if first:
        result.append(first)

    for line in lines[1:]:
        stripped = line.strip()

        if "caused by:" in stripped.lower():
            result.append(stripped)

    final_lines = []
    seen = set()

    for line in result:
        key = line.strip()

        if not key or key in seen:
            continue

        seen.add(key)
        final_lines.append(line)

    return "\n".join(final_lines)


# ============================================================
# 分类
# ============================================================

def classify(text):
    t = text.lower()

    if any(k in t for k in SQL_KEYS):
        return "数据库错误"

    if any(k in t for k in JVM_KEYS):
        return "JVM/应用错误"

    if any(k in t for k in INTERFACE_KEYS):
        return "接口错误"

    return "业务异常"


# ============================================================
# 判断业务堆栈
# ============================================================

def is_business_line(line):
    s = line.strip()

    if not s.startswith("at "):
        return False

    return s[3:].strip().startswith(
        BUSINESS_PREFIXES
    )


# ============================================================
# 判断框架堆栈
# ============================================================

def is_framework_line(line):
    s = line.strip()

    if not s.startswith("at "):
        return False

    target = s[3:].strip()

    return any(
        target.startswith(p)
        for p in FRAMEWORK_PREFIXES
    )


# ============================================================
# 过滤详细错误中的框架堆栈
#
# 保留：
# at com.csg
# at com.haiyisoft
# Caused by
# 普通异常信息
#
# 删除框架：
# com.cvicse.bixi
# com.cvicse.inforsuite
# org.springframework
# org.apache
# java.*
# jakarta.*
# javax.*
# ============================================================

def filter_detail_framework_lines(text):
    if not text:
        return ""

    text = normalize_log_escaped_newlines(text)

    lines = text.splitlines()
    result = []

    for line in lines:
        stripped = line.strip()

        if not stripped:
            result.append("")
            continue

        if stripped.lower().startswith("caused by:"):
            result.append(stripped)
            continue

        if is_framework_line(stripped):
            continue

        result.append(line.rstrip())

    return "\n".join(result).strip()


# ============================================================
# 提取错误详细内容
#
# 这里完全不做归一化。
#
# 随机详细样本：
# 第一行
# at com.csg
# at com.haiyisoft
# Caused by
# 其他非框架内容
#
# 但框架 at 会被过滤。
# ============================================================

def extract_detail(block):
    if not block:
        return None

    whole = "".join(block)

    if not re.search(
        r"exception|error|failed|failure|caused by:",
        whole,
        re.I
    ):
        return None

    raw = normalize_log_escaped_newlines(whole)

    lines = raw.splitlines()

    if not lines:
        return None

    detail = filter_detail_framework_lines(
        "\n".join(lines)
    )

    if not detail:
        return None

    if len(detail) > 12000:
        detail = (
            detail[:12000]
            + "\n... [detail truncated]"
        )

    return detail


# ============================================================
# ★ 文件名解析
#
# 例如：
#
# gbc-workflow-engine-service_hyframework2026-08-22.0.log
#
# 提取：
#
# gbc-workflow-engine-service
#
# 如果没有 _hyframework，则尝试：
# 去掉 .log 后再根据常见轮转格式处理。
# ============================================================

def parse_service_from_filename(filename):
    if not filename:
        return ""

    name = os.path.basename(filename)

    match = re.match(
        r"^(.+?)_hyframework",
        name,
        flags=re.I
    )

    if match:
        return match.group(1).strip()

    # 兜底：没有 hyframework 时，尝试匹配
    # gbc-xxx-service
    match = re.match(
        r"^(.*?gbc-[A-Za-z0-9-]+-service)",
        name,
        flags=re.I
    )

    if match:
        return match.group(1).strip()

    return ""


# ============================================================
# ★ 根据文件名匹配微服务
#
# 返回：
# {
#     app,
#     module,
#     service_name,
#     service_en
# }
# ============================================================

def match_service_info(filename):
    service_en = parse_service_from_filename(filename)

    if not service_en:
        return {
            "app": "未匹配",
            "module": "未匹配",
            "service_name": "未匹配",
            "service_en": "",
        }

    item = SERVICE_MAPPING.get(
        service_en.lower()
    )

    if item:
        return dict(item)

    return {
        "app": "未匹配",
        "module": "未匹配",
        "service_name": "未匹配",
        "service_en": service_en,
    }


# ============================================================
# 处理单个异常块
# ============================================================

def process(block, path, data, stats):
    detail = extract_detail(block)

    if not detail:
        return

    stats["error_blocks"] += 1

    normalized = normalize_error(detail)

    if not normalized:
        return

    fp = hashlib.md5(
        normalized.encode("utf-8")
    ).hexdigest()

    item = data.get(fp)

    if item is None:
        first = TIME_RE.match(block[0])

        first_time = (
            first.group(0)
            if first
            else ""
        )

        item = {
            "count": 0,
            "category": classify(detail),
            "files": set(),
            "services": set(),
            "normalized": normalized,
            "sample": None,
            "sample_seen": 0,
            "first_time": first_time,
            "last_time": first_time,
        }

        data[fp] = item

    item["count"] += 1

    filename = os.path.basename(path)

    # 原始文件名保持不变
    item["files"].add(filename)

    # 根据原始文件名匹配微服务信息
    service_info = match_service_info(filename)

    item["services"].add(
        (
            service_info["app"],
            service_info["module"],
            service_info["service_name"],
            service_info["service_en"],
        )
    )

    m = TIME_RE.match(block[0])

    if m:
        item["last_time"] = m.group(0)

    item["sample_seen"] += 1

    if (
        item["sample"] is None
        or random.randint(
            1,
            item["sample_seen"]
        ) == 1
    ):
        item["sample"] = detail


# ============================================================
# 分析文件
# ============================================================

def analyze_file(path):
    data = {}

    stats = {
        "files": 1,
        "bytes": 0,
        "error_blocks": 0,
        "error": None,
    }

    try:
        stats["bytes"] = os.path.getsize(path)

        with open(
            path,
            "r",
            encoding="utf-8",
            errors="ignore",
            buffering=1024 * 1024
        ) as f:

            block = []

            for line in f:

                if TIME_RE.match(line):

                    if block:
                        process(
                            block,
                            path,
                            data,
                            stats
                        )

                    block = [line]

                else:
                    block.append(line)

            if block:
                process(
                    block,
                    path,
                    data,
                    stats
                )

    except Exception as exc:
        stats["error"] = (
            f"{type(exc).__name__}: {exc}"
        )

    return data, stats


# ============================================================
# 合并多文件
# ============================================================

def merge(results):
    merged = {}

    total = {
        "files": 0,
        "bytes": 0,
        "error_blocks": 0,
        "errors": [],
    }

    for local, stats in results:

        total["files"] += stats["files"]
        total["bytes"] += stats["bytes"]
        total["error_blocks"] += stats["error_blocks"]

        if stats["error"]:
            total["errors"].append(
                stats["error"]
            )

        for fp, src in local.items():

            dst = merged.get(fp)

            if dst is None:
                merged[fp] = {
                    **src,
                    "files": set(src["files"]),
                    "services": set(src["services"]),
                }
                continue

            old_count = dst["count"]
            new_count = src["count"]

            dst["count"] += new_count

            dst["files"].update(
                src["files"]
            )

            dst["services"].update(
                src["services"]
            )

            if (
                src["first_time"]
                and (
                    not dst["first_time"]
                    or src["first_time"]
                    < dst["first_time"]
                )
            ):
                dst["first_time"] = (
                    src["first_time"]
                )

            if (
                src["last_time"]
                and src["last_time"]
                > dst["last_time"]
            ):
                dst["last_time"] = (
                    src["last_time"]
                )

            total_seen = (
                old_count + new_count
            )

            if (
                src["sample"]
                and random.randint(
                    1,
                    total_seen
                ) <= new_count
            ):
                dst["sample"] = src["sample"]

            dst["sample_seen"] = total_seen

    return merged, total


# ============================================================
# 文件大小
# ============================================================

def format_size(size):
    value = float(size)

    for unit in (
        "B",
        "KB",
        "MB",
        "GB",
        "TB"
    ):
        if value < 1024 or unit == "TB":
            return f"{value:.2f} {unit}"

        value /= 1024

    return f"{size} B"


# ============================================================
# 目录摘要
#
# 与归一化完全一致：
#
# 第一行
# Caused by
# Caused by
#
# 鼠标悬停显示完整内容。
# ============================================================

def extract_insight(normalized, category=None):
    if not normalized:
        return ""

    lines = normalized.splitlines()
    result = []

    for line in lines:
        line = line.strip()

        if line:
            result.append(line)

    return "\n".join(result)


# ============================================================
# 服务信息格式化
# ============================================================

def get_service_values(item):
    apps = set()
    modules = set()
    service_names = set()
    service_ens = set()

    for app, module, service_name, service_en in item.get(
        "services",
        set()
    ):
        if app:
            apps.add(app)

        if module:
            modules.add(module)

        if service_name:
            service_names.add(service_name)

        if service_en:
            service_ens.add(service_en)

    def join_values(values):
        return "；".join(
            sorted(values)
        )

    return (
        join_values(apps) or "未匹配",
        join_values(modules) or "未匹配",
        join_values(service_names) or "未匹配",
        join_values(service_ens) or "未匹配",
    )


# ============================================================
# Excel
# ============================================================

def write_excel(
    output,
    base_name,
    rows,
    category_stats,
):
    wb = Workbook()

    # --------------------------------------------------------
    # Sheet1：错误分类汇总
    # --------------------------------------------------------

    ws1 = wb.active
    ws1.title = "错误分类汇总"

    ws1.append([
        "错误分类",
        "错误类型数",
        "总发生次数",
    ])

    for category, values in sorted(
        category_stats.items(),
        key=lambda x: x[1][0],
        reverse=True
    ):
        ws1.append([
            category,
            values[1],
            values[0],
        ])

    for col in range(1, 4):
        ws1.column_dimensions[
            get_column_letter(col)
        ].width = 22

    # --------------------------------------------------------
    # Sheet2：错误明细
    # --------------------------------------------------------

    ws2 = wb.create_sheet(
        "错误明细"
    )

    ws2.append([
        "错误分类",
        "发生次数",
        "涉及文件数",
        "首次时间",
        "最后时间",
        "归一化错误",
        "随机详细样本",
        "微应用英文",
        "模块",
        "微服务名称",
        "微服务英文",
    ])

    for _, item in rows:

        app, module, service_name, service_en = (
            get_service_values(item)
        )

        ws2.append([
            item["category"],
            item["count"],
            len(item["files"]),
            item["first_time"],
            item["last_time"],
            item["normalized"],
            item["sample"] or "",
            app,
            module,
            service_name,
            service_en,
        ])

    widths = {
        1: 20,
        2: 15,
        3: 15,
        4: 22,
        5: 22,
        6: 70,
        7: 100,
        8: 22,
        9: 28,
        10: 32,
        11: 40,
    }

    for col, width in widths.items():
        ws2.column_dimensions[
            get_column_letter(col)
        ].width = width

    for row in ws2.iter_rows(
        min_row=2,
        max_col=11
    ):
        for cell in row:
            cell.alignment = (
                cell.alignment.copy(
                    wrap_text=True,
                    vertical="top"
                )
            )

    excel_file = os.path.join(
        output,
        f"{base_name}.xlsx"
    )

    wb.save(excel_file)

    return os.path.abspath(
        excel_file
    )


# ============================================================
# HTML
# ============================================================

def build_html(
    now_str,
    stats,
    data,
    toc_html,
    category_html,
    detail_html,
    total_errors,
):
    template = Template(
r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>资源管控中心-应用服务日志分析</title>

<style>

* {
    box-sizing: border-box;
}

body {
    margin: 24px;
    background: #f5f6f8;
    color: #222;
    font-family: Arial, "Microsoft YaHei", sans-serif;
}

.header {
    background: linear-gradient(135deg, #1e3c72, #2a5298);
    color: #fff;
    padding: 28px 20px;
    border-radius: 14px;
    text-align: center;
    box-shadow: 0 5px 18px rgba(0,0,0,.16);
}

.header h1 {
    margin: 0 0 8px;
    font-size: 30px;
}

.header .subtitle {
    opacity: .85;
    font-size: 16px;
}

.header .datetime {
    margin-top: 8px;
    opacity: .8;
    font-size: 14px;
}

.summary {
    display: inline-block;
    margin-top: 16px;
    padding: 9px 20px;
    border-radius: 30px;
    background: rgba(255,255,255,.14);
}

.summary span {
    margin: 0 12px;
}

.summary b {
    margin-left: 5px;
}

.cards {
    display: flex;
    gap: 12px;
    flex-wrap: wrap;
    justify-content: center;
    margin: 20px 0;
}

.card {
    min-width: 160px;
    padding: 14px 20px;
    background: #fff;
    border: 1px solid #ddd;
    border-radius: 9px;
    text-align: center;
}

.card b {
    display: block;
    margin-top: 5px;
    font-size: 25px;
}

#toc {
    margin: 24px 0;
    padding: 20px;
    background: #fff;
    border-radius: 12px;
    box-shadow: 0 2px 8px rgba(0,0,0,.07);
}

#toc h2 {
    margin-top: 0;
}

.toc-table {
    width: 100%;
    border-collapse: collapse;
}

.toc-table th,
.toc-table td {
    border-bottom: 1px solid #eee;
    padding: 9px 10px;
    text-align: left;
    vertical-align: top;
}

.toc-table th {
    background: #f7f8fa;
}

.toc-link {
    display: inline-block;
    padding: 3px 10px;
    border-radius: 12px;
    background: #edf3ff;
    color: #2563a6;
    text-decoration: none;
    white-space: nowrap;
}

.toc-link:hover {
    background: #dbe9ff;
}

.toc-link.visited {
    color: #999;
    background: #eee;
}

.toc-summary {
    max-width: 900px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    cursor: help;
}

.error-card {
    margin: 18px 0;
    padding: 18px;
    background: #fff;
    border: 1px solid #ddd;
    border-radius: 10px;
    box-shadow: 0 2px 6px rgba(0,0,0,.04);
}

.error-title {
    font-size: 17px;
    font-weight: bold;
    margin-bottom: 12px;
}

.meta {
    margin: 5px 0;
    color: #555;
}

.service-box {
    margin-top: 12px;
    padding: 12px 14px;
    background: #f5f8fc;
    border-left: 4px solid #4b78a8;
    border-radius: 5px;
}

.service-row {
    margin: 4px 0;
}

pre {
    margin: 8px 0 0;
    padding: 12px;
    background: #f7f8fa;
    border: 1px solid #e6e8eb;
    border-radius: 6px;
    white-space: pre-wrap;
    word-break: break-word;
    tab-size: 4;
    font-family: Consolas, "Microsoft YaHei", monospace;
    line-height: 1.55;
}

.category-table {
    width: 100%;
    border-collapse: collapse;
    background: #fff;
    margin: 20px 0;
}

.category-table th,
.category-table td {
    border: 1px solid #ddd;
    padding: 9px;
}

.footer {
    margin-top: 40px;
    padding: 18px;
    text-align: center;
    color: #888;
    border-top: 1px solid #ddd;
}

</style>
</head>

<body>

<div class="header">

<h1>🔍 资源管控中心 · 应用服务日志分析</h1>

<div class="subtitle">
📊 SpringBoot 错误聚类分析报告
</div>

<div class="datetime">
生成时间：$now_str
</div>

<div class="summary">
<span>日志文件 <b>$file_count</b></span>
<span>错误类型 <b>$error_type_count</b></span>
<span>错误总次数 <b>$total_errors</b></span>
</div>

</div>

<div class="cards">

<div class="card">
日志文件
<b>$file_count</b>
</div>

<div class="card">
日志大小
<b>$file_size</b>
</div>

<div class="card">
异常块
<b>$error_blocks</b>
</div>

<div class="card">
错误类型
<b>$error_type_count</b>
</div>

<div class="card">
错误总次数
<b>$total_errors</b>
</div>

</div>

$toc_html

<h2>📊 错误分类统计</h2>

<table class="category-table">

<tr>
<th>错误分类</th>
<th>总次数</th>
<th>错误类型数</th>
</tr>

$category_html

</table>

<h2>📋 错误明细</h2>

<p>
点击目录中的短链接，只定位到对应错误明细。
明细中保留业务堆栈及 Caused by，并过滤框架堆栈。
</p>

$detail_html

<div class="footer">
✍️ 作者：SunZH
</div>

<script>

(function() {

    const STORAGE_KEY = "error_marker_state";

    let visited = new Set();

    try {
        const saved =
            localStorage.getItem(STORAGE_KEY);

        if (saved) {
            visited =
                new Set(JSON.parse(saved));
        }
    } catch (e) {
    }

    function saveState() {
        try {
            localStorage.setItem(
                STORAGE_KEY,
                JSON.stringify(
                    Array.from(visited)
                )
            );
        } catch (e) {
        }
    }

    function updateLinks() {

        document
            .querySelectorAll(".toc-link")
            .forEach(function(link) {

                const fp =
                    link.getAttribute("data-fp");

                if (visited.has(fp)) {
                    link.classList.add("visited");
                } else {
                    link.classList.remove("visited");
                }

            });

    }

    document.addEventListener(
        "click",
        function(e) {

            const link =
                e.target.closest(".toc-link");

            if (!link) {
                return;
            }

            const fp =
                link.getAttribute("data-fp");

            if (fp) {
                visited.add(fp);
                saveState();
                updateLinks();
            }

        }
    );

    updateLinks();

})();

</script>

</body>
</html>
'''
    )

    return template.substitute(
        now_str=esc(now_str),
        file_count=str(stats["files"]),
        file_size=esc(
            format_size(stats["bytes"])
        ),
        error_blocks=str(
            stats["error_blocks"]
        ),
        error_type_count=str(
            len(data)
        ),
        total_errors=str(
            total_errors
        ),
        toc_html=toc_html,
        category_html=category_html,
        detail_html=detail_html,
    )


# ============================================================
# HTML 报告
# ============================================================

def write_html(
    output,
    base_name,
    data,
    stats,
    category_stats,
):
    rows = sorted(
        data.items(),
        key=lambda x: x[1]["count"],
        reverse=True
    )

    groups = defaultdict(list)

    for fp, item in rows:
        groups[
            item["category"]
        ].append(
            (fp, item)
        )

    # ========================================================
    # 目录
    #
    # 只有两列：
    # 1. 超链接
    # 2. 摘要
    #
    # 摘要 = 归一化内容
    # 即第一行 + 所有 Caused by
    # ========================================================

    toc = []

    toc.append(
        '<div id="toc">'
    )

    toc.append(
        '<h2>📑 错误目录</h2>'
    )

    toc.append(
        '<table class="toc-table">'
    )

    toc.append(
        '<tr>'
        '<th style="width:110px">定位</th>'
        '<th>摘要</th>'
        '</tr>'
    )

    for category, items in groups.items():

        for fp, item in items:

            summary = extract_insight(
                item["normalized"],
                item["category"]
            )

            link_text = (
                "错误-"
                + fp[:8]
            )

            toc.append(
                '<tr>'
                '<td>'
                '<a class="toc-link" '
                'href="#err-'
                + esc(fp)
                + '" '
                'data-fp="'
                + esc(fp)
                + '" '
                'title="'
                + esc(summary)
                + '">'
                + esc(link_text)
                + '</a>'
                '</td>'
                '<td class="toc-summary" '
                'title="'
                + esc(summary)
                + '">'
                + esc(summary)
                + '</td>'
                '</tr>'
            )

    toc.append(
        "</table>"
    )

    toc.append(
        "</div>"
    )

    toc_html = "".join(toc)

    # ========================================================
    # 分类统计
    # ========================================================

    category_html = []

    for category, values in sorted(
        category_stats.items(),
        key=lambda x: x[1][0],
        reverse=True
    ):
        category_html.append(
            "<tr>"
            "<td>"
            + esc(category)
            + "</td>"
            "<td>"
            + str(values[0])
            + "</td>"
            "<td>"
            + str(values[1])
            + "</td>"
            "</tr>"
        )

    category_html = "".join(
        category_html
    )

    # ========================================================
    # 错误明细
    #
    # 不再显示归一化。
    # 这里只展示：
    # 原始文件名
    # 服务匹配信息
    # 随机详细样本
    # ========================================================

    detail = []

    for category, items in groups.items():

        detail.append(
            '<h2>🔹 '
            + esc(category)
            + '</h2>'
        )

        for fp, item in items:

            detail.append(
                '<section class="error-card" '
                'id="err-'
                + esc(fp)
                + '">'
            )

            detail.append(
                '<div class="error-title">'
                '错误详情'
                '</div>'
            )

            detail.append(
                '<div class="meta">'
                '<b>分类：</b>'
                + esc(item["category"])
                + '</div>'
            )

            detail.append(
                '<div class="meta">'
                '<b>次数：</b>'
                + str(item["count"])
                + '</div>'
            )

            # ------------------------------------------------
            # 原始文件名
            # ------------------------------------------------

            detail.append(
                '<div class="meta">'
                '<b>文件：</b>'
                + esc(
                    ", ".join(
                        sorted(item["files"])
                    )
                )
                + '</div>'
            )

            detail.append(
                '<div class="meta">'
                '<b>首次：</b>'
                + esc(item["first_time"])
                + '</div>'
            )

            detail.append(
                '<div class="meta">'
                '<b>最后：</b>'
                + esc(item["last_time"])
                + '</div>'
            )

            # ------------------------------------------------
            # 服务匹配信息
            # ------------------------------------------------

            app, module, service_name, service_en = (
                get_service_values(item)
            )

            detail.append(
                '<div class="service-box">'
                '<div class="service-row">'
                '<b>微应用英文：</b>'
                + esc(app)
                + '</div>'
                '<div class="service-row">'
                '<b>模块：</b>'
                + esc(module)
                + '</div>'
                '<div class="service-row">'
                '<b>微服务名称：</b>'
                + esc(service_name)
                + '</div>'
                '<div class="service-row">'
                '<b>微服务英文：</b>'
                + esc(service_en)
                + '</div>'
                '</div>'
            )

            # ------------------------------------------------
            # 随机详细样本
            #
            # 注意：
            # 这里保持原来的详细内容逻辑，
            # 不替换成归一化内容。
            # ------------------------------------------------

            detail.append(
                '<div style="margin-top:12px">'
                '<b>随机详细样本：</b>'
                '<pre>'
                + esc(
                    item["sample"] or ""
                )
                + '</pre>'
                '</div>'
            )

            detail.append(
                '<div style="margin-top:12px">'
                '<a href="#toc">⬆ 返回目录</a>'
                '</div>'
            )

            detail.append(
                '</section>'
            )

    detail_html = "".join(
        detail
    )

    now_str = datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    total_errors = sum(
        item["count"]
        for item in data.values()
    )

    return build_html(
        now_str=now_str,
        stats=stats,
        data=data,
        toc_html=toc_html,
        category_html=category_html,
        detail_html=detail_html,
        total_errors=total_errors,
    )


# ============================================================
# 输出报告
# ============================================================

def write_reports(
    output,
    data,
    stats,
    prefix,
    date_str,
):
    os.makedirs(
        output,
        exist_ok=True
    )

    rows = sorted(
        data.items(),
        key=lambda x: x[1]["count"],
        reverse=True
    )

    category_stats = defaultdict(
        lambda: [0, 0]
    )

    for _, item in rows:

        category_stats[
            item["category"]
        ][0] += item["count"]

        category_stats[
            item["category"]
        ][1] += 1

    base_name = (
        f"{prefix}_{date_str}_错误聚类分析报告"
    )

    # Excel
    excel_file = write_excel(
        output,
        base_name,
        rows,
        category_stats,
    )

    # HTML
    html_content = write_html(
        output,
        base_name,
        data,
        stats,
        category_stats,
    )

    html_file = os.path.join(
        output,
        f"{base_name}.html"
    )

    with open(
        html_file,
        "w",
        encoding="utf-8"
    ) as f:
        f.write(html_content)

    return (
        os.path.abspath(excel_file),
        os.path.abspath(html_file),
    )


# ============================================================
# 收集日志文件
# ============================================================

def collect_files(
    file_path,
    dir_path,
):
    if file_path:

        if not os.path.isfile(file_path):
            raise FileNotFoundError(
                file_path
            )

        if os.path.getsize(file_path) == 0:
            return []

        return [
            os.path.abspath(file_path)
        ]

    if (
        not dir_path
        or not os.path.isdir(dir_path)
    ):
        raise NotADirectoryError(
            dir_path or ""
        )

    files = []

    for root, _, names in os.walk(
        dir_path
    ):

        for name in names:

            if not name.lower().endswith(
                ".log"
            ):
                continue

            path = os.path.join(
                root,
                name
            )

            try:

                if (
                    os.path.isfile(path)
                    and os.path.getsize(path) > 0
                ):
                    files.append(
                        os.path.abspath(path)
                    )

            except OSError:
                pass

    return sorted(files)


# ============================================================
# 主函数
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description="SpringBoot日志分析 V5"
    )

    group = parser.add_mutually_exclusive_group(
        required=True
    )

    group.add_argument(
        "-f",
        "--file",
        help="分析单个日志文件"
    )

    group.add_argument(
        "-d",
        "--dir",
        help="分析日志目录，递归扫描 *.log"
    )

    parser.add_argument(
        "-w",
        "--workers",
        type=int,
        default=8,
        help="并行线程数，默认8"
    )

    parser.add_argument(
        "-o",
        "--output",
        default="report",
        help="输出目录，默认report"
    )

    parser.add_argument(
        "--prefix",
        default="zygkzx_ythwfw_log",
        help="输出文件名前缀"
    )

    args = parser.parse_args()

    if args.workers < 1:
        parser.error(
            "-w 必须大于等于1"
        )

    try:

        files = collect_files(
            args.file,
            args.dir
        )

    except Exception as exc:

        print(
            f"错误：{exc}"
        )

        return 2

    if not files:

        print(
            "没有找到可分析的非空日志文件"
        )

        return 0

    print(
        f"发现日志文件：{len(files)}"
    )

    print(
        f"并行线程数：{args.workers}"
    )

    results = []

    if len(files) == 1:

        results.append(
            analyze_file(files[0])
        )

    else:

        with ThreadPoolExecutor(
            max_workers=min(
                args.workers,
                len(files)
            )
        ) as pool:

            future_map = {
                pool.submit(
                    analyze_file,
                    path
                ): path
                for path in files
            }

            for future in as_completed(
                future_map
            ):

                try:

                    results.append(
                        future.result()
                    )

                except Exception as exc:

                    print(
                        "分析失败："
                        f"{future_map[future]}"
                        f" -> {exc}"
                    )

    data, stats = merge(
        results
    )

    date_str = datetime.now().strftime(
        "%Y-%m-%d"
    )

    excel_file, html_file = write_reports(
        args.output,
        data,
        stats,
        args.prefix,
        date_str
    )

    total_errors = sum(
        item["count"]
        for item in data.values()
    )

    print("=" * 60)

    print(
        "SpringBoot日志分析完成"
    )

    print(
        f"日志文件：{stats['files']}"
    )

    print(
        "日志大小："
        f"{format_size(stats['bytes'])}"
    )

    print(
        f"异常块：{stats['error_blocks']}"
    )

    print(
        f"错误类型：{len(data)}"
    )

    print(
        f"错误总次数：{total_errors}"
    )

    print(
        "报告目录："
        f"{os.path.abspath(args.output)}"
    )

    print(
        "Excel文件："
        f"{excel_file}"
    )

    print(
        "HTML文件："
        f"{html_file}"
    )

    if stats["errors"]:

        print(
            "读取错误："
        )

        for error in stats["errors"]:

            print(
                f"  {error}"
            )

    print("=" * 60)

    return 0


# ============================================================
# 程序入口
# ============================================================

if __name__ == "__main__":
    raise SystemExit(
        main()
    )