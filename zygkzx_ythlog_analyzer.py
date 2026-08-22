#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
============================================================
SpringBoot 应用日志分析工具
============================================================

【基本用法】

1. 分析单个日志文件：

    python .\\zygkzx_ythlog_analyzer.py ^
        -f .\\2026-08-22\\application.log

Linux：

    python3 ./zygkzx_ythlog_analyzer.py \
        -f ./2026-08-22/application.log


2. 分析整个日志目录：

    python .\\zygkzx_ythlog_analyzer.py ^
        -d .\\2026-08-22


3. 指定并行线程数：

    python .\\zygkzx_ythlog_analyzer.py ^
        -d .\\2026-08-22 ^
        -w 4


4. 指定输出目录：

    python .\\zygkzx_ythlog_analyzer.py ^
        -d .\\2026-08-22 ^
        -o .\\report


5. 指定输出文件名前缀：

    python .\\zygkzx_ythlog_analyzer.py ^
        -d .\\2026-08-22 ^
        --prefix my_springboot_log


6. 单文件 + 线程数 + 输出目录：

    python .\\zygkzx_ythlog_analyzer.py ^
        -f .\\2026-08-22\\application.log ^
        -w 4 ^
        -o .\\report


【参数说明】

-f / --file
    指定单个日志文件。

    示例：

    -f .\\2026-08-22\\application.log


-d / --dir
    指定日志目录，会递归扫描目录下面所有 *.log 文件。

    示例：

    -d .\\2026-08-22


-w / --workers
    并行分析线程数，默认 8。

    示例：

    -w 4


-o / --output
    HTML 和 Excel 输出目录，默认 report。

    示例：

    -o .\\report


--prefix
    输出文件名前缀。

    默认：
    zygkzx_ythwfw_log

    示例：

    --prefix springboot


【日志文件名识别】

例如：

    gbc-workflow-engine-service_hyframework2026-08-22.0.log

程序会提取：

    gbc-workflow-engine-service

然后匹配微服务对照表。

也支持：

    mk-ams-common_hyframework2026-08-22.0.log

此时直接按照一级微应用：

    mk-ams-common

进行匹配。


【输出】

生成：

    XXX_YYYY-MM-DD_错误聚类分析报告.xlsx
    XXX_YYYY-MM-DD_错误聚类分析报告.html

============================================================
"""

import os
import re
import random
import argparse
import hashlib
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from string import Template
from html import escape as html_escape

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
# 微应用 / 微服务映射表
#
# 第一列 mk-ams-* 出现时开启一个新的一级分组。
# 后续空白第一列自动继承当前分组。
# ============================================================

SERVICE_MAPPING_TEXT = r"""
mk-ams-bi|抄核（崔兆峰）|电价微服务|gbc-ebsc-elecprice-service
||月度计划微服务|gbc-ebsc-mrplan-service
||月度抄表微服务|gbc-ebsc-mr-service
||月度核算微服务|gbc-ebsc-calc-service
||月度发行微服务|gbc-ebsc-invoicing-service
||账单微服务|gbc-ebsc-bill-service
||退补工单微服务|gbc-ebsc-workorder-service
||计费辅助微服务|gbc-ebsc-assist-service
||算费后台服务微服务|gbc-ebsc-calcengine-service
||计费外部渠道接口微服务|gbc-ebsc-external-service
||计费外部接口微服务|gbc-ebsc-restful-service
||模拟算费微服务|gbc-ebsc-simulation-service
||月度开放微服务|gbc-ebsc-monthlyplan-service
||费控日开放微服务|gbc-ebsc-dailyplan-service
||费控日抄表算费微服务|gbc-ebsc-dailycharge-service
||月度抄表算费流程微服务|gbc-ebsc-chargeflow-service
||费控日抄表算费流程微服务|gbc-ebsc-dailychargeflow-service
||计费中心APP个性化微服务|gbc-ebsc-app-service

mk-ams-ac|收款（崔兆峰）|收退费微服务|gbc-assc-charge-service
||对账微服务|gbc-assc-check-service
||欠费微服务|gbc-assc-arrears-service
||催收微服务|gbc-assc-collection-service
||信用评价微服务|gbc-assc-credit-service
||票单微服务|gbc-assc-invoice-service
||费控微服务|gbc-assc-costcntl-service
||账务辅助微服务|gbc-assc-assist-service
||账务外部接口微服务|gbc-assc-restful-service
||银电联网微服务|gbc-assc-bankpower-service
||账务中心APP个性化微服务|gbc-assc-app-service

mk-ams-wo|业扩管理(杨泽星 张伟)|业务报装管理微服务|gbc-wosc-apply-service
||勘察装拆管理微服务|gbc-wosc-prospecting-service
||供用电合同及供电方案管理微服务|gbc-wosc-contract-service
||业扩工程管理微服务|gbc-wosc-project-service
||工作单管理微服务|gbc-wosc-workorder-service
||外部集成协同管理微服务|gbc-wosc-integrate-service
||报表统计查询管理微服务|gbc-wosc-report-service
||电网档案管理微服务|gbc-wosc-powergrid-service
||客户档案管理微服务|gbc-wosc-customer-service
||业扩中心APP个性化微服务|gbc-wosc-app-service

mk-ams-sv|渠道管理（卜宪祥）|诉求处理微服务|gbc-cssc-appealprocess-service
||业务分析微服务|gbc-cssc-busianalysis-service
||工作管理微服务|gbc-cssc-workmgt-service
||渠道管理微服务|gbc-cssc-channelmgt-service
||知识管理微服务|gbc-cssc-knowledgemgt-service
||外部集成管理微服务|gbc-cssc-restful-service

mk-ams-so|评价反馈管理（卜宪祥）|评价管理微服务|gbc-cssc-evaluationmgt-service
||考核管理微服务|gbc-cssc-assessmgt-service
||调度管理微服务|gbc-cssc-dispatchmgt-service

mk-ams-sr|客户管理（卜宪祥）|客户管理微服务|gbc-cssc-customermgt-service
||活动管理微服务|gbc-cssc-eventmgt-service
||产品管理微服务|gbc-cssc-productmgt-service
||客服中心APP个性化微服务|gbc-cssc-app-service

mk-ams-ts|市场化交易（柳晓鹏）|市场化档案微服务|gbc-tssc-files-service
||市场化月度抄表微服务|gbc-tssc-mr-service
||市场化月度结算微服务|gbc-tssc-settle-service
||现货日清结算微服务|gbc-tssc-spotsettle-service
||现货准入微服务|gbc-tssc-spotaccess-service
||市场化对外接口微服务|gbc-tssc-restful-service
||市场化交易APP个性化微服务|gbc-tssc-app-service

mk-ams-pe|购电交易（柳晓鹏）|电厂档案微服务|gbc-pesc-files-service
||新能源日清结算微服务|gbc-pesc-nedaysettle-service
||新能源月度结算微服务|gbc-pesc-nemonthsettle-service
||市场化日清结算微服务|gbc-pesc-mtdaysettle-service
||非新能源结算微服务|gbc-pesc-monthsettle-service
||跨省跨区结算微服务|gbc-pesc-crossprsettle-service
||绿证核发微服务|gbc-pesc-gcissuance-service
||购电数据分析微服务|gbc-pesc-datasa-service
||购电模拟算费微服务|gbc-pesc-simulation-service
||购电对外接口微服务|gbc-pesc-restful-service
||购电与结算APP个性化微服务|gbc-pesc-appl-service

mk-ams-mc|电力市场建设（柳晓鹏）|市场建设业务办理微服务|gbc-mcsc-process-service
||市场建设外接口微服务|gbc-mcsc-restful-service
||市场建设APP个性化微服务|gbc-mcsc-app-service

mk-ams-mt|计量（姜博）|项目微服务|gbc-mmsc-pmo-service
||需求需用微服务|gbc-mmsc-annualdemand-service
||建档检定微服务|gbc-mmsc-assetarchive-service
||计量包微服务|gbc-mmsc-mtwarehouse-service
||计量总线微服务|gbc-mmsc-mtbus-service
||领用竣工微服务|gbc-mmsc-prerun-service
||计量装拆微服务|gbc-mmsc-install-service
||计量运维微服务|gbc-mmsc-runfault-service
||计量退运微服务|gbc-mmsc-returnscrap-service
||计量质量微服务|gbc-mmsc-equipquality-service
||实验室微服务|gbc-mmsc-labmanage-service
||施工微服务|gbc-mmsc-construction-service
||计量中心APP个性化微服务|gbc-mmsc-app-service

mk-ams-tm|班组标准化（周慎河）|班组计划微服务|gbc-tmsc-plan-service
||班组工作票微服务|gbc-tmsc-workticket-service
||班组工作台管理微服务|gbc-tmsc-workbench-service
||班组班务微服务|gbc-tmsc-classaffairs-service
||班组APP个性化微服务|gbc-tmsc-app-service

mk-ams-ec|用检（周慎河）|用检微服务|gbc-ecsc-elecinspect-service
||用检APP个性化微服务|gbc-ecsc-app-service

mk-ams-de|需求侧（柳晓鹏）|需求侧微服务|gbc-desc-demandside-service
||需求侧对外接口微服务|gbc-desc-restful-service
||需求侧APP个性化微服务|gbc-desc-app-service

mk-ams-ne|新能源档案（杨泽星）|新能源档案外部接口微服务|gbc-nesc-integrate-service
||新能源业务报装管理微服务|gbc-nesc-apply-service
||新能源勘察装拆管理微服务|gbc-nesc-prospecting-service
||新能源合同、协议、方案管理微服务|gbc-nesc-contract-service
||新能源工程管理微服务|gbc-nesc-project-service
||工作单管理微服务|gbc-nesc-workorder-service
||新能源档案微服务|gbc-nesc-newenergy-service
||新能源档案APP个性化微服务|gbc-nesc-app-service

mk-ams-lm|线损（周慎河）|线损微服务|gbc-lmsc-lineloss-service
||线损APP个性化微服务|gbc-lmsc-app-service

mk-ams-mi|稽查（周慎河）|稽查微服务|gbc-misc-inspect-service
||稽查APP个性化微服务|gbc-misc-app-service

mk-ams-po|停电（周慎河）|停电微服务|gbc-posc-outage-service
||停电APP个性化微服务|gbc-posc-app-service

mk-ams-common|公共服务中心（张牧阳）|定时任务微服务|gbc-pssc-taskschedule-service
||公共支撑微服务|gbc-pssc-syssupport-service
||工单微服务|gbc-pssc-workflow-service
||工作流引擎微服务|gbc-workflow-engine-service
||外部接口微服务|gbc-pssc-restful-service
|||gbc-pssc-engin-service
||接口基础平台微服务|gbc-pssc-interfaceplat-service
||公共服务中心APP个性化微服务|gbc-pssc-app-service

mk-ams-report|报表微服务|gbc-pssc-report-service|
mk-ams-message|消息中心微服务|gbc-pssc-message-service|
mk-ams-ai|人工智能中心|智能助手微服务|gbc-ai-assistant-service
||智能推荐微服务|gbc-ai-recommend-service
||智能提醒微服务|gbc-ai-remind-service
||智能文档微服务|gbc-ai-doc-service
||智能问数微服务|gbc-ai-data-service
||智能运营微服务|gbc-ai-operation-service

mkpvdummy|大屏展示微服务|大屏静态资源|gbc-mkpv-panoramicview-service
"""


def build_service_mapping():
    """
    将带有合并单元格语义的映射表转换为完整字典。

    支持：
        第一列出现 mk-ams-* -> 开启新分组
        后续第一列为空 -> 继承当前分组

    返回：
        service_mapping:
            微服务英文 -> 完整信息

        app_mapping:
            一级微应用英文 -> 完整信息
    """

    service_mapping = {}
    app_mapping = {}

    current_app = ""
    current_module = ""

    for raw in SERVICE_MAPPING_TEXT.splitlines():

        line = raw.strip()

        if not line:
            continue

        parts = line.split("|")

        while len(parts) < 4:
            parts.append("")

        col1 = parts[0].strip()
        col2 = parts[1].strip()
        col3 = parts[2].strip()
        col4 = parts[3].strip()

        # ----------------------------------------------------
        # 一级微应用
        # ----------------------------------------------------

        if col1.startswith("mk-ams-"):
            current_app = col1
            current_module = col2

            app_mapping[current_app.lower()] = {
                "micro_app": current_app,
                "module": current_module,
                "service_name": "",
                "service_en": "",
            }

        elif col1 and col1 != current_app:
            # 对特殊非 mk-ams 行保持兼容
            current_app = col1
            current_module = col2

        # ----------------------------------------------------
        # 处理服务名称 / 服务英文
        #
        # 正常格式：
        # col3 = 微服务名称
        # col4 = 微服务英文
        #
        # 特殊格式：
        # mk-ams-report|报表微服务|gbc-pssc-report-service|
        #
        # 此时 col3 本身就是微服务英文。
        # ----------------------------------------------------

        service_name = col3
        service_en = col4

        if (
            service_name
            and not service_en
            and re.match(
                r"^[A-Za-z0-9][A-Za-z0-9.-]*-service$",
                service_name
            )
        ):
            service_en = service_name
            service_name = col2 if col2 else ""

        if not service_en:
            continue

        if not current_app:
            continue

        info = {
            "micro_app": current_app,
            "module": current_module,
            "service_name": service_name,
            "service_en": service_en,
        }

        service_mapping[
            service_en.lower()
        ] = info

    return service_mapping, app_mapping


SERVICE_MAPPING, APP_MAPPING = build_service_mapping()


# ============================================================
# 文件名 -> 微服务 / 微应用
# ============================================================

def extract_service_from_filename(path):
    """
    从日志文件名提取：

        gbc-workflow-engine-service_hyframework2026-08-22.0.log

    -> gbc-workflow-engine-service

    同时支持：

        mk-ams-common_hyframework2026-08-22.0.log

    -> mk-ams-common
    """

    filename = os.path.basename(path)

    stem = filename

    # 优先取 _hyframework 前面的内容
    m = re.match(
        r"^(.*?)_hyframework",
        filename,
        re.I
    )

    if m:
        stem = m.group(1)

    else:
        # 兼容没有 hyframework 的文件名
        stem = re.sub(
            r"\.log$",
            "",
            stem,
            flags=re.I
        )

        # 尝试去除日期
        stem = re.sub(
            r"\d{4}-\d\d-\d\d.*$",
            "",
            stem
        )

    return stem.strip()


def resolve_file_mapping(path):
    """
    根据文件名匹配微服务。

    优先级：

    1. 完整微服务英文匹配
    2. mk-ams-* 一级微应用匹配
    3. 无匹配
    """

    service_key = extract_service_from_filename(path)

    key = service_key.lower()

    # --------------------------------------------------------
    # 第一优先：微服务英文
    # --------------------------------------------------------

    if key in SERVICE_MAPPING:

        info = dict(
            SERVICE_MAPPING[key]
        )

        info["file_service_key"] = service_key
        info["match_type"] = "微服务"

        return info

    # --------------------------------------------------------
    # 第二优先：一级微应用
    # --------------------------------------------------------

    if key in APP_MAPPING:

        info = dict(
            APP_MAPPING[key]
        )

        info["file_service_key"] = service_key
        info["match_type"] = "一级微应用"

        return info

    # --------------------------------------------------------
    # 未匹配
    # --------------------------------------------------------

    return {
        "micro_app": "",
        "module": "",
        "service_name": "",
        "service_en": "",
        "file_service_key": service_key,
        "match_type": "未匹配",
    }


# ============================================================
# 动态值归一化
# ============================================================

def normalize_dynamic_values(text):
    """
    只负责动态值归一化，不负责删除业务内容。
    """

    lines = text.splitlines()
    new_lines = []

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
            r"\b\d+\b",
            "<NUM>",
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
            r"\s+",
            " ",
            line
        ).strip()

        new_lines.append(line)

    return "\n".join(new_lines)


# ============================================================
# 日志中字面量 \n \t 处理
# ============================================================

def expand_literal_newlines(text):
    """
    处理开发人员把：

        \n\tat com.xxx.A
        \n\tat com.xxx.B

    直接写入日志的问题。

    同时兼容：

        \\n\\t
        \n\t
        \r\n\t

    不改变正常已经存在的换行。
    """

    if not text:
        return text

    text = text.replace(
        "\\r\\n",
        "\n"
    )

    text = text.replace(
        "\\n\\r",
        "\n"
    )

    text = text.replace(
        "\\n",
        "\n"
    )

    text = text.replace(
        "\\t",
        "\t"
    )

    return text


# ============================================================
# 错误归一化
# ============================================================

def normalize_error(text):
    """
    归一化只负责：

    1. 动态值归一化
    2. Java 行号归一化
    3. exec 线程号归一化

    不在这里处理 at。
    """

    text = expand_literal_newlines(
        text
    )

    text = normalize_dynamic_values(
        text
    )

    text = re.sub(
        r"\(\w+\.java:\d+\)",
        "(JAVA_LINE)",
        text
    )

    text = re.sub(
        r"exec-\d+",
        "exec-<NUM>",
        text
    )

    return text


# ============================================================
# 去掉归一化开头公共前缀
# ============================================================

def remove_normalized_prefix(text):
    """
    去掉类似：

        <TIME> [http-nio-<NUM>-exec-<NUM>] error

    但绝不删除后续内容。

    例如：

        <TIME> [xxx] error java.lang.Exception: xxx
        at com.csg.xxx.A
        Caused by: ...

    变成：

        java.lang.Exception: xxx
        at com.csg.xxx.A
        Caused by: ...
    """

    if not text:
        return text

    lines = text.splitlines()

    if not lines:
        return text

    first = lines[0].strip()

    # 时间
    first = re.sub(
        r"^<TIME>\s*",
        "",
        first,
        flags=re.I
    )

    # [http-nio-xxx-exec-xxx]
    first = re.sub(
        r"^\[[^\]]*exec-[^]]*\]\s*",
        "",
        first,
        flags=re.I
    )

    # error / warn / ERROR / WARN
    first = re.sub(
        r"^(error|warn|warning|info|debug|trace)\s*[:\-]?\s*",
        "",
        first,
        flags=re.I
    )

    # 常见日志级别前缀
    first = re.sub(
        r"^\[[A-Z]+\]\s*",
        "",
        first
    )

    lines[0] = first

    return "\n".join(lines)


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
# 堆栈行识别
# ============================================================

def is_business_line(line):
    s = line.strip()

    if not s.startswith("at "):
        return False

    after_at = s[3:].strip()

    return after_at.startswith(
        BUSINESS_PREFIXES
    )


def is_framework_line(line):
    s = line.strip()

    if not s.startswith("at "):
        return False

    return any(
        s[3:].strip().startswith(p)
        for p in FRAMEWORK_PREFIXES
    )


# ============================================================
# 提取随机详细样本
# ============================================================

def extract_detail(block):
    """
    随机详细样本保留：

    1. 第一行
    2. at com.csg.*
    3. at com.haiyisoft.*
    4. Caused by:
    5. Caused by 后面的业务 at

    删除框架 at，例如：

        at com.cvicse.bixi.*
        at org.springframework.*
        at org.apache.*
        at java.*
        at jakarta.*
        at javax.*

    同时处理日志中的字面量：

        \\n\\tat com.csg.xxx
    """

    if not block:
        return None

    whole = expand_literal_newlines(
        "".join(block)
    )

    if not re.search(
        r"exception|error|failed|failure|caused by:",
        whole,
        re.I
    ):
        return None

    lines = whole.splitlines()

    if not lines:
        return None

    selected = []

    # 第一行
    selected.append(
        lines[0].rstrip()
    )

    for line in lines[1:]:

        stripped = line.strip()

        if not stripped:
            continue

        lower = stripped.lower()

        # Caused by 永远保留
        if "caused by:" in lower:
            selected.append(
                stripped
            )
            continue

        # 业务堆栈保留
        if is_business_line(stripped):
            selected.append(
                stripped
            )
            continue

        # 框架堆栈直接删除
        if is_framework_line(stripped):
            continue

    # 去重
    result = []
    seen = set()

    for line in selected:

        key = line.strip()

        if not key:
            continue

        if key in seen:
            continue

        seen.add(key)
        result.append(line)

    detail = "\n".join(result)

    if len(detail) > 12000:
        detail = (
            detail[:12000]
            + "\n... [detail truncated]"
        )

    return detail


# ============================================================
# 生成摘要
# ============================================================

def build_summary(normalized):
    """
    摘要与归一化保持一致：

        第一行
        Caused by...
        Caused by...

    不包含 at。

    同时去掉第一行的：

        <TIME>
        [http-nio-xxx-exec-xxx]
        error

    """

    if not normalized:
        return ""

    text = expand_literal_newlines(
        normalized
    )

    lines = text.splitlines()

    if not lines:
        return ""

    result = []

    # 第一行
    first = lines[0].strip()

    first = re.sub(
        r"^<TIME>\s*",
        "",
        first,
        flags=re.I
    )

    first = re.sub(
        r"^\[[^\]]*exec-[^]]*\]\s*",
        "",
        first,
        flags=re.I
    )

    first = re.sub(
        r"^(error|warn|warning|info|debug|trace)"
        r"\s*[:\-]?\s*",
        "",
        first,
        flags=re.I
    )

    if first:
        result.append(first)

    # 所有 Caused by
    for line in lines[1:]:

        stripped = line.strip()

        if "caused by:" in stripped.lower():
            result.append(stripped)

    # 去重
    output = []
    seen = set()

    for line in result:

        key = line.lower()

        if key in seen:
            continue

        seen.add(key)
        output.append(line)

    return "\n".join(output)


# ============================================================
# 处理异常块
# ============================================================

def process(block, path, data, stats):

    detail = extract_detail(block)

    if not detail:
        return

    stats["error_blocks"] += 1

    normalized = normalize_error(
        detail
    )

    # 去掉归一化开头公共前缀
    normalized = remove_normalized_prefix(
        normalized
    )

    fp = hashlib.md5(
        normalized.encode("utf-8")
    ).hexdigest()

    item = data.get(fp)

    if item is None:

        first = TIME_RE.match(
            block[0]
        )

        first_time = (
            first.group(0)
            if first
            else ""
        )

        file_mapping = resolve_file_mapping(
            path
        )

        item = {
            "count": 0,
            "category": classify(detail),
            "files": set(),
            "normalized": normalized,
            "summary": build_summary(
                normalized
            ),
            "sample": None,
            "sample_seen": 0,
            "first_time": first_time,
            "last_time": first_time,

            # 微服务信息
            "micro_app": file_mapping[
                "micro_app"
            ],
            "module": file_mapping[
                "module"
            ],
            "service_name": file_mapping[
                "service_name"
            ],
            "service_en": file_mapping[
                "service_en"
            ],
            "file_service_key": file_mapping[
                "file_service_key"
            ],
            "match_type": file_mapping[
                "match_type"
            ],
        }

        data[fp] = item

    item["count"] += 1

    item["files"].add(
        os.path.basename(path)
    )

    m = TIME_RE.match(
        block[0]
    )

    if m:
        item["last_time"] = m.group(0)

    # 随机样本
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
# 分析单文件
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

        stats["bytes"] = os.path.getsize(
            path
        )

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
# 合并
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
        total["error_blocks"] += (
            stats["error_blocks"]
        )

        if stats["error"]:
            total["errors"].append(
                stats["error"]
            )

        for fp, src in local.items():

            dst = merged.get(fp)

            if dst is None:

                merged[fp] = {
                    **src,
                    "files": set(
                        src["files"]
                    ),
                }

                continue

            old_count = dst["count"]
            new_count = src["count"]

            dst["count"] += new_count

            dst["files"].update(
                src["files"]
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
                old_count
                + new_count
            )

            if (
                src["sample"]
                and random.randint(
                    1,
                    total_seen
                ) <= new_count
            ):
                dst["sample"] = (
                    src["sample"]
                )

            dst["sample_seen"] = (
                total_seen
            )

    return merged, total


# ============================================================
# HTML 工具
# ============================================================

def esc(text):
    if text is None:
        return ""

    return html_escape(
        str(text),
        quote=True
    )


def html_pre(text):
    """
    HTML pre 内容处理。

    特别处理：

        \\n
        \\t

    防止日志里的字面量 \\n \\t 直接显示。
    """

    if text is None:
        return ""

    text = expand_literal_newlines(
        str(text)
    )

    return esc(text)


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
# 摘要排序
# ============================================================

def summary_sort_key(item):

    summary = (
        item[1]
        .get("summary", "")
        .lower()
        .strip()
    )

    # 让相似摘要尽量靠近
    first_line = (
        summary.splitlines()[0]
        if summary
        else ""
    )

    return (
        first_line,
        summary,
        -item[1]["count"]
    )


# ============================================================
# 生成 HTML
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
r'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>资源管控中心-应用服务日志分析</title>

<style>
body{
    font-family:Arial,"Microsoft YaHei";
    background:#f5f6f8;
    margin:24px;
    color:#222;
}
.header{
    background:linear-gradient(135deg,#1e3c72,#2a5298);
    color:#fff;
    padding:30px 20px 20px;
    border-radius:16px;
    margin-bottom:28px;
    text-align:center;
    box-shadow:0 6px 18px rgba(0,0,0,.2);
}
.header h1{
    margin:0 0 6px;
    font-size:34px;
}
.header .subtitle{
    font-size:18px;
    opacity:.85;
    margin:4px 0 10px;
}
.header .datetime{
    font-size:15px;
    opacity:.8;
}
.header .summary{
    margin-top:14px;
    display:inline-block;
    background:rgba(255,255,255,.15);
    padding:8px 24px;
    border-radius:30px;
}
.header .summary span{
    margin:0 12px;
}
.cards{
    display:flex;
    gap:12px;
    flex-wrap:wrap;
    justify-content:center;
}
.card{
    background:#fff;
    border:1px solid #ddd;
    border-radius:8px;
    padding:14px 18px;
    min-width:160px;
    text-align:center;
}
.card b{
    font-size:26px;
    display:block;
    margin-top:6px;
}
table{
    border-collapse:collapse;
    width:100%;
    background:#fff;
    margin:20px 0;
}
th,td{
    border:1px solid #ddd;
    padding:8px;
    text-align:left;
    vertical-align:top;
}
.error-card{
    background:#fff;
    border:1px solid #ddd;
    border-radius:8px;
    margin:14px 0;
    padding:16px;
}
pre{
    white-space:pre-wrap;
    word-break:break-word;
    background:#f7f7f7;
    padding:10px;
    border:1px solid #eee;
    border-radius:4px;
}
.footer{
    margin-top:40px;
    padding:16px 0;
    text-align:center;
    font-size:14px;
    color:#888;
    border-top:1px solid #ddd;
}

#toc{
    background:#fff;
    border-radius:12px;
    box-shadow:0 2px 8px rgba(0,0,0,.08);
    padding:20px 24px;
    margin:24px 0;
}
#toc h2{
    margin-top:0;
    border-bottom:2px solid #eee;
    padding-bottom:10px;
}
.cat-group{
    margin:16px 0 12px;
}
.cat-title{
    font-size:17px;
    font-weight:600;
    padding:6px 16px;
    border-radius:20px;
    display:inline-block;
    margin-bottom:8px;
}
#toc ul{
    list-style:none;
    padding-left:0;
    margin:0;
}
.err-item{
    display:flex;
    align-items:center;
    padding:5px 8px;
    border-radius:5px;
    gap:8px;
    min-height:30px;
}
.err-item:hover{
    background:#f0f4f8;
}
.marker{
    display:inline-block;
    width:18px;
    height:18px;
    line-height:18px;
    text-align:center;
    border-radius:50%;
    background:#e0e0e0;
    color:#555;
    font-size:12px;
    cursor:pointer;
    flex-shrink:0;
}
.marker.marked{
    background:#27ae60;
    color:#fff;
}
.marker.marked::before{
    content:"✓";
}
.summary-link{
    display:inline-block;
    max-width:90%;
    white-space:nowrap;
    overflow:hidden;
    text-overflow:ellipsis;
    font-size:13px;
    color:#2c3e50;
    text-decoration:none;
    cursor:pointer;
}
.summary-link:hover{
    text-decoration:underline;
}
.summary-link.visited{
    color:#999;
    text-decoration:line-through;
}
.count{
    color:#888;
    font-size:12px;
    white-space:nowrap;
}
</style>
</head>

<body>

<div class="header">
<h1>🔍 资源管控中心 · 应用服务日志分析</h1>
<div class="subtitle">📊 错误聚类分析报告</div>
<div class="datetime">📅 生成时间：$now_str</div>

<div class="summary">
<span>📁 日志文件 <b>$file_count</b></span>
<span>📦 错误类型 <b>$error_type_count</b></span>
<span>⚠️ 错误总次数 <b>$total_errors</b></span>
</div>
</div>

<div class="cards">
<div class="card">日志文件<b>$file_count</b></div>
<div class="card">日志大小<b>$file_size</b></div>
<div class="card">异常块<b>$error_blocks</b></div>
<div class="card">错误类型<b>$error_type_count</b></div>
<div class="card">错误总次数<b>$total_errors</b></div>
</div>

$toc_html

<h2>📊 错误分类统计</h2>

<table>
<tr>
<th>分类</th>
<th>总次数</th>
<th>错误类型数</th>
</tr>
$category_html
</table>

<h2>📋 错误明细</h2>

<p>
随机详细样本保留业务 at com.csg / at com.haiyisoft
以及 Caused by，框架堆栈自动过滤。
</p>

$detail_html

<div class="footer">
✍️ 作者：SunZH
</div>

<script>
(function(){

const STORAGE_KEY="error_marker_state";
let marked=new Set();

try{
    const saved=localStorage.getItem(STORAGE_KEY);
    if(saved) marked=new Set(JSON.parse(saved));
}catch(e){}

function updateMarkers(){

    document.querySelectorAll(".err-item")
    .forEach(function(item){

        const fp=item.getAttribute("data-fp");
        const marker=item.querySelector(".marker");
        const link=item.querySelector(".summary-link");

        if(marked.has(fp)){

            if(marker) marker.classList.add("marked");
            if(link) link.classList.add("visited");

        }else{

            if(marker) marker.classList.remove("marked");
            if(link) link.classList.remove("visited");
        }
    });
}

function saveState(){

    try{
        localStorage.setItem(
            STORAGE_KEY,
            JSON.stringify([...marked])
        );
    }catch(e){}
}

function mark(fp){

    if(marked.has(fp))
        marked.delete(fp);
    else
        marked.add(fp);

    updateMarkers();
    saveState();
}

document.addEventListener(
    "click",
    function(e){

        const marker=e.target.closest(".marker");

        if(marker){

            mark(
                marker.getAttribute("data-fp")
            );

            e.preventDefault();
            return;
        }

        const link=e.target.closest(".summary-link");

        if(link){

            const fp=link.getAttribute("data-fp");

            if(fp){
                marked.add(fp);
                updateMarkers();
                saveState();
            }
        }
    }
);

updateMarkers();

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
# 输出报告
# ============================================================

def write_reports(
    output,
    data,
    stats,
    prefix,
    date_str
):

    os.makedirs(
        output,
        exist_ok=True
    )

    rows = sorted(
        data.items(),
        key=lambda x: (
            -x[1]["count"],
            x[1].get(
                "summary",
                ""
            )
        )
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

    # ========================================================
    # Excel
    # ========================================================

    wb = Workbook()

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
        ].width = 20

    # --------------------------------------------------------
    # Sheet2
    # --------------------------------------------------------

    ws2 = wb.create_sheet(
        "错误明细"
    )

    ws2.append([
        "错误分类",
        "微应用英文",
        "模块",
        "微服务名称",
        "微服务英文",
        "文件名",
        "发生次数",
        "涉及文件数",
        "首次时间",
        "最后时间",
        "归一化错误",
        "随机详细样本",
    ])

    for _, item in rows:

        ws2.append([
            item["category"],
            item["micro_app"],
            item["module"],
            item["service_name"],
            item["service_en"],
            ", ".join(
                sorted(item["files"])
            ),
            item["count"],
            len(item["files"]),
            item["first_time"],
            item["last_time"],
            item["normalized"],
            item["sample"] or "",
        ])

    widths = {
        1: 18,
        2: 18,
        3: 24,
        4: 30,
        5: 36,
        6: 60,
        7: 12,
        8: 12,
        9: 24,
        10: 24,
        11: 80,
        12: 100,
    }

    for col, width in widths.items():
        ws2.column_dimensions[
            get_column_letter(col)
        ].width = width

    for row in ws2.iter_rows(
        min_row=2,
        max_col=12
    ):

        for idx in (10, 11):

            row[idx].alignment = (
                row[idx].alignment.copy(
                    wrap_text=True
                )
            )

    excel_file = os.path.join(
        output,
        f"{base_name}.xlsx"
    )

    wb.save(excel_file)

    # ========================================================
    # HTML 分组
    # ========================================================

    groups = defaultdict(list)

    for fp, item in rows:

        groups[
            item["category"]
        ].append(
            (fp, item)
        )

    # --------------------------------------------------------
    # 目录中：
    # 只保留短超链接 + 摘要
    #
    # 摘要排序：
    # 第一行 + Caused by
    # --------------------------------------------------------

    for cat in groups:

        groups[cat].sort(
            key=summary_sort_key
        )

    cat_color_map = {
        "数据库错误": (
            "#fde8e8",
            "#c0392b"
        ),
        "JVM/应用错误": (
            "#fef3e2",
            "#e67e22"
        ),
        "接口错误": (
            "#e8f4fd",
            "#2980b9"
        ),
        "业务异常": (
            "#e8f8e8",
            "#27ae60"
        ),
    }

    # ========================================================
    # HTML 目录
    # ========================================================

    toc_parts = [
        '<div id="toc">',
        '<h2>📑 错误目录</h2>',
    ]

    for cat, items in groups.items():

        bg, color = cat_color_map.get(
            cat,
            ("#f5f5f5", "#333")
        )

        toc_parts.append(
            '<div class="cat-group">'
        )

        toc_parts.append(
            '<div class="cat-title" '
            'style="background:'
            + esc(bg)
            + ';color:'
            + esc(color)
            + ';">'
            + esc(cat)
            + '</div>'
        )

        toc_parts.append(
            '<ul>'
        )

        for index, (fp, item) in enumerate(
            items,
            1
        ):

            summary = item.get(
                "summary",
                ""
            ).strip()

            if not summary:
                summary = (
                    item["normalized"][:120]
                )

            # 页面显示的摘要可以稍短
            short_summary = summary.replace(
                "\n",
                " | "
            )

            if len(short_summary) > 160:
                short_summary = (
                    short_summary[:160]
                    + "..."
                )

            # 短超链接
            link_text = (
                f"错误-{index:03d}"
            )

            # 鼠标提示显示全部摘要
            title = summary

            toc_parts.append(
                '<li>'
            )

            toc_parts.append(
                '<div class="err-item" '
                'data-fp="'
                + esc(fp)
                + '">'
            )

            toc_parts.append(
                '<span class="marker" '
                'data-fp="'
                + esc(fp)
                + '">○</span>'
            )

            toc_parts.append(
                '<a href="#err-'
                + esc(fp)
                + '" '
                'class="summary-link" '
                'data-fp="'
                + esc(fp)
                + '" '
                'title="'
                + esc(title)
                + '">'
                + esc(link_text)
                + '</a>'
            )

            toc_parts.append(
                '<span class="count">'
                + esc(short_summary)
                + '　次数: '
                + str(item["count"])
                + '</span>'
            )

            toc_parts.append(
                '</div>'
            )

            toc_parts.append(
                '</li>'
            )

        toc_parts.append(
            '</ul></div>'
        )

    toc_parts.append(
        '</div>'
    )

    toc_html = "".join(
        toc_parts
    )

    # ========================================================
    # HTML 错误明细
    # ========================================================

    detail_parts = []

    for cat, items in groups.items():

        cat_slug = re.sub(
            r"[^A-Za-z0-9_-]",
            "_",
            cat
        )

        detail_parts.append(
            '<h2 id="cat-'
            + esc(cat_slug)
            + '">🔹 '
            + esc(cat)
            + '</h2>'
        )

        for fp, item in items:

            detail_parts.append(
                '<section class="error-card" '
                'id="err-'
                + esc(fp)
                + '">'
            )

            detail_parts.append(
                '<div><b>分类：</b>'
                + esc(item["category"])
                + '</div>'
            )

            detail_parts.append(
                '<div><b>微应用：</b>'
                + esc(item["micro_app"])
                + '</div>'
            )

            detail_parts.append(
                '<div><b>模块：</b>'
                + esc(item["module"])
                + '</div>'
            )

            detail_parts.append(
                '<div><b>微服务名称：</b>'
                + esc(item["service_name"])
                + '</div>'
            )

            detail_parts.append(
                '<div><b>微服务英文：</b>'
                + esc(item["service_en"])
                + '</div>'
            )

            detail_parts.append(
                '<div><b>文件名：</b>'
                + esc(
                    ", ".join(
                        sorted(item["files"])
                    )
                )
                + '</div>'
            )

            detail_parts.append(
                '<div><b>文件名识别：</b>'
                + esc(
                    item["file_service_key"]
                )
                + '</div>'
            )

            detail_parts.append(
                '<div><b>匹配方式：</b>'
                + esc(
                    item["match_type"]
                )
                + '</div>'
            )

            detail_parts.append(
                '<div><b>次数：</b>'
                + str(item["count"])
                + '</div>'
            )

            detail_parts.append(
                '<div><b>首次：</b>'
                + esc(item["first_time"])
                + '</div>'
            )

            detail_parts.append(
                '<div><b>最后：</b>'
                + esc(item["last_time"])
                + '</div>'
            )

            # ------------------------------------------------
            # 这里显示归一化
            # ------------------------------------------------

            detail_parts.append(
                '<div>'
                '<b>归一化：</b>'
                '<pre>'
                + html_pre(
                    item["normalized"]
                )
                + '</pre>'
                '</div>'
            )

            # ------------------------------------------------
            # 随机详细样本
            # ------------------------------------------------

            detail_parts.append(
                '<div>'
                '<b>随机详细样本：</b>'
                '<pre>'
                + html_pre(
                    item["sample"] or ""
                )
                + '</pre>'
                '</div>'
            )

            detail_parts.append(
                '<div style="margin-top:10px">'
                '<a href="#toc">'
                '⬆ 返回目录'
                '</a>'
                '</div>'
            )

            detail_parts.append(
                '</section>'
            )

    detail_html = "".join(
        detail_parts
    )

    # ========================================================
    # 分类统计
    # ========================================================

    category_parts = []

    for category, values in sorted(
        category_stats.items(),
        key=lambda x: x[1][0],
        reverse=True
    ):

        category_parts.append(
            '<tr>'
            '<td>'
            + esc(category)
            + '</td>'
            '<td>'
            + str(values[0])
            + '</td>'
            '<td>'
            + str(values[1])
            + '</td>'
            '</tr>'
        )

    category_html = "".join(
        category_parts
    )

    now_str = datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    total_errors = sum(
        v["count"]
        for v in data.values()
    )

    html = build_html(
        now_str=now_str,
        stats=stats,
        data=data,
        toc_html=toc_html,
        category_html=category_html,
        detail_html=detail_html,
        total_errors=total_errors,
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
        f.write(html)

    return (
        os.path.abspath(excel_file),
        os.path.abspath(html_file)
    )


# ============================================================
# 文件收集
# ============================================================

def collect_files(
    file_path,
    dir_path
):

    if file_path:

        if not os.path.isfile(
            file_path
        ):
            raise FileNotFoundError(
                file_path
            )

        if os.path.getsize(
            file_path
        ) == 0:
            return []

        return [
            os.path.abspath(
                file_path
            )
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
        description="SpringBoot日志分析 V4"
    )

    group = parser.add_mutually_exclusive_group(
        required=True
    )

    group.add_argument(
        "-f",
        "--file",
        help="单个日志文件"
    )

    group.add_argument(
        "-d",
        "--dir",
        help="日志目录，递归扫描 *.log"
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

    # --------------------------------------------------------
    # 显示文件匹配结果
    # --------------------------------------------------------

    print("-" * 60)
    print("文件微服务匹配：")

    for path in files:

        mapping = resolve_file_mapping(
            path
        )

        print(
            f"  {os.path.basename(path)}"
        )

        print(
            f"    服务键："
            f"{mapping['file_service_key']}"
        )

        if mapping["micro_app"]:

            print(
                f"    微应用："
                f"{mapping['micro_app']}"
            )

            print(
                f"    模块："
                f"{mapping['module']}"
            )

            print(
                f"    微服务："
                f"{mapping['service_name']}"
            )

            print(
                f"    英文："
                f"{mapping['service_en']}"
            )

            print(
                f"    匹配方式："
                f"{mapping['match_type']}"
            )

        else:

            print(
                "    匹配方式：未匹配"
            )

    print("-" * 60)

    # --------------------------------------------------------
    # 分析
    # --------------------------------------------------------

    results = []

    if len(files) == 1:

        results.append(
            analyze_file(
                files[0]
            )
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
        v["count"]
        for v in data.values()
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