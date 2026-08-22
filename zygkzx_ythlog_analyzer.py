#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# ============================================================
# SpringBoot 应用日志分析工具
# ============================================================
#
# 【使用示例】
#
# 1. 分析单个日志文件
#    python .\zygkzx_ythlog_analyzer.py -f .\application.log
#
# 2. 分析整个日志目录
#    python .\zygkzx_ythlog_analyzer.py -d .\2026-08-22\
#
# 3. 指定并行线程数
#    python .\zygkzx_ythlog_analyzer.py -d .\2026-08-22\ -w 4
#
# 4. 指定输出目录
#    python .\zygkzx_ythlog_analyzer.py -d .\2026-08-22\ -o .\report
#
# 5. 指定日志文件和输出目录
#    python .\zygkzx_ythlog_analyzer.py ^
#        -f .\application.log ^
#        -o .\report
#
# 6. 指定线程和输出目录
#    python .\zygkzx_ythlog_analyzer.py ^
#        -d .\2026-08-22\ ^
#        -w 4 ^
#        -o .\report
#
# 7. 指定输出文件名前缀
#    python .\zygkzx_ythlog_analyzer.py ^
#        -d .\2026-08-22\ ^
#        --prefix my_log
#
#
# 【参数说明】
#
# -f, --file
#     指定单个日志文件。
#
# -d, --dir
#     指定日志目录。
#     程序递归扫描目录下所有 *.log 文件。
#
# -w, --workers
#     并行分析线程数。
#     默认：8
#
# -o, --output
#     HTML 和 Excel 报告输出目录。
#     默认：report
#
# --prefix
#     输出文件名前缀。
#     默认：zygkzx_ythwfw_log
#
# 【注意】
#
# -f 和 -d 二选一，不能同时使用。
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
# HTML 转义
# ============================================================

def esc(text):
    if text is None:
        return ""
    return html.escape(str(text), quote=True)


# ============================================================
# 处理日志正文中的字面量 \n \t
# ============================================================

def normalize_log_escaped_newlines(text):
    """
    处理开发人员写入日志中的字面量：

        \\n
        \\t
        \\r\\n

    例如：

        abc\\n\\tat com.csg.xxx.A.test(A.java:10)

    转换为：

        abc
            at com.csg.xxx.A.test(A.java:10)

    本函数只负责格式恢复，不负责归一化，
    不删除 at，不删除 Caused by。
    """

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

        # 时间
        line = re.sub(
            r"\d{4}-\d\d-\d\d \d\d:\d\d:\d+\.\d+",
            "<TIME>",
            line
        )

        # UUID
        line = re.sub(
            r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-"
            r"[0-9a-f]{4}-[0-9a-f]{12}\b",
            "<UUID>",
            line,
            flags=re.I
        )

        # IP
        line = re.sub(
            r"\b(?:\d{1,3}\.){3}\d{1,3}\b",
            "<IP>",
            line
        )

        # 长十六进制 Token
        line = re.sub(
            r"\b[0-9a-f]{16,}\b",
            "<TOKEN>",
            line,
            flags=re.I
        )

        # 动态 ID
        line = re.sub(
            r"(token|traceid|chainid|requestid|taskid|sessionid)"
            r"\s*[:=]\s*[^,\s}\]]+",
            r"\1=<DYNAMIC>",
            line,
            flags=re.I
        )

        # 普通数字
        line = re.sub(
            r"\b\d+\b",
            "<NUM>",
            line
        )

        # 空白压缩
        line = re.sub(
            r"\s+",
            " ",
            line
        ).strip()

        result.append(line)

    return "\n".join(result)


# ============================================================
# 去除归一化第一行的日志固定前缀
#
# 例如：
#
# <TIME> [http-nio-8280-exec-7] error xxx
#
# 归一化后：
#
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
# 只产生：
#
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

    # Java 行号归一化
    text = re.sub(
        r"\(\w+\.java:\d+\)",
        "(JAVA_LINE)",
        text
    )

    lines = text.splitlines()

    if not lines:
        return ""

    result = []

    # 第一行
    first = remove_normalized_log_prefix(
        lines[0]
    )

    if first:
        result.append(first)

    # 所有 Caused by
    for line in lines[1:]:

        stripped = line.strip()

        if "caused by:" in stripped.lower():
            result.append(stripped)

    # 去重
    final_lines = []
    seen = set()

    for line in result:

        key = line.strip()

        if not key:
            continue

        if key in seen:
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
# 过滤详细内容中的框架堆栈
#
# 保留：
#   at com.csg
#   at com.haiyisoft
#   Caused by
#   普通异常信息
#
# 删除：
#   com.cvicse.bixi
#   com.cvicse.inforsuite
#   Spring
#   Apache
#   java.*
#   jakarta.*
#   javax.*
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

        # Caused by 永远保留
        if stripped.lower().startswith(
            "caused by:"
        ):
            result.append(stripped)
            continue

        # 框架 at 堆栈删除
        if is_framework_line(stripped):
            continue

        # 业务 at 保留
        result.append(line.rstrip())

    return "\n".join(result).strip()


# ============================================================
# 提取错误详情
#
# 这里负责原始详细内容。
#
# 不做归一化。
# 不删除 com.csg。
# 不删除 com.haiyisoft。
# 最后单独过滤框架。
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

    # 处理日志中的字面量 \n \t
    raw = normalize_log_escaped_newlines(
        whole
    )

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
# 处理异常块
# ============================================================

def process(block, path, data, stats):

    detail = extract_detail(block)

    if not detail:
        return

    stats["error_blocks"] += 1

    # 归一化
    normalized = normalize_error(detail)

    if not normalized:
        return

    # MD5 聚类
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
            "normalized": normalized,
            "sample": None,
            "sample_seen": 0,
            "first_time": first_time,
            "last_time": first_time,
        }

        data[fp] = item

    item["count"] += 1

    item["files"].add(
        os.path.basename(path)
    )

    m = TIME_RE.match(block[0])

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
# 分析单个文件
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
# 鼠标悬停时显示完整摘要。
# ============================================================

def extract_insight(
    normalized,
    category=None
):

    if not normalized:
        return ""

    lines = normalized.splitlines()

    result = []

    for line in lines:

        line = line.strip()

        if not line:
            continue

        result.append(line)

    return "\n".join(result)


# ============================================================
# Excel
# ============================================================

def write_excel(
    output,
    base_name,
    rows,
    category_stats
):

    wb = Workbook()

    # --------------------------------------------------------
    # Sheet1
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
    # Sheet2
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
    ])

    for _, item in rows:

        ws2.append([
            item["category"],
            item["count"],
            len(item["files"]),
            item["first_time"],
            item["last_time"],
            item["normalized"],
            item["sample"] or "",
        ])

    widths = {
        1: 20,
        2: 15,
        3: 15,
        4: 22,
        5: 22,
        6: 70,
        7: 100,
    }

    for col, width in widths.items():

        ws2.column_dimensions[
            get_column_letter(col)
        ].width = width

    for row in ws2.iter_rows(
        min_row=2,
        max_col=7
    ):

        for cell in (
            row[5],
            row[6]
        ):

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
    total_errors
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
    background: linear-gradient(
        135deg,
        #1e3c72,
        #2a5298
    );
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

.toc-category {
    font-weight: 700;
    font-size: 14px;
    padding: 11px 12px !important;
}

.toc-category.db {
    background: #fff1f1;
    border-left: 4px solid #d9534f;
    color: #b52b27;
}

.toc-category.iface {
    background: #eef7ff;
    border-left: 4px solid #3498db;
    color: #2878ad;
}

.toc-category.jvm {
    background: #fff7e8;
    border-left: 4px solid #f0ad4e;
    color: #b87300;
}

.toc-category.biz {
    background: #eefaf1;
    border-left: 4px solid #42a85f;
    color: #34864a;
}

.toc-category.other {
    background: #f5f6f8;
    border-left: 4px solid #999;
    color: #555;
}

.toc-category-count {
    font-size: 12px;
    font-weight: 400;
    opacity: .75;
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

pre {
    margin: 8px 0 0;
    padding: 12px;
    background: #f7f8fa;
    border: 1px solid #e6e8eb;
    border-radius: 6px;
    white-space: pre-wrap;
    word-break: break-word;
    tab-size: 4;
    font-family: Consolas,
        "Microsoft YaHei",
        monospace;
    line-height: 1.55;
}

.footer {
    margin-top: 40px;
    padding: 18px;
    text-align: center;
    color: #888;
    border-top: 1px solid #ddd;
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

</style>
</head>

<body>

<div class="header">

<h1>
🔍 资源管控中心 · 应用服务日志分析
</h1>

<div class="subtitle">
📊 SpringBoot 错误聚类分析报告
</div>

<div class="datetime">
生成时间：$now_str
</div>

<div class="summary">

<span>
日志文件
<b>$file_count</b>
</span>

<span>
错误类型
<b>$error_type_count</b>
</span>

<span>
错误总次数
<b>$total_errors</b>
</span>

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


<h2>
📊 错误分类统计
</h2>

<table class="category-table">

<tr>
<th>错误分类</th>
<th>总次数</th>
<th>错误类型数</th>
</tr>

$category_html

</table>


<h2>
📋 错误明细
</h2>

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

    const STORAGE_KEY =
        "error_marker_state";

    let visited = new Set();

    try {

        const saved =
            localStorage.getItem(
                STORAGE_KEY
            );

        if (saved) {
            visited =
                new Set(
                    JSON.parse(saved)
                );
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
                    link.getAttribute(
                        "data-fp"
                    );

                if (visited.has(fp)) {

                    link.classList.add(
                        "visited"
                    );

                } else {

                    link.classList.remove(
                        "visited"
                    );

                }

            });

    }


    document.addEventListener(
        "click",
        function(e) {

            const link =
                e.target.closest(
                    ".toc-link"
                );

            if (!link) {
                return;
            }

            const fp =
                link.getAttribute(
                    "data-fp"
                );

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
        file_count=str(
            stats["files"]
        ),
        file_size=esc(
            format_size(
                stats["bytes"]
            )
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
    category_stats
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
    # ★ 目录
    #
    # 只有两列：
    #
    #   定位
    #   摘要
    #
    # 排序：
    #
    #   第一层：错误分类
    #   第二层：摘要
    #
    # 分类作为分组标题，
    # 不增加第三列。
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


    category_order = {
        "数据库错误": 1,
        "接口错误": 2,
        "JVM/应用错误": 3,
        "业务异常": 4,
    }


    category_css = {
        "数据库错误": "db",
        "接口错误": "iface",
        "JVM/应用错误": "jvm",
        "业务异常": "biz",
    }


    # --------------------------------------------------------
    # 分类排序
    # --------------------------------------------------------

    sorted_groups = sorted(
        groups.items(),
        key=lambda x: (
            category_order.get(
                x[0],
                99
            ),
            x[0]
        )
    )


    for category, items in sorted_groups:

        # ----------------------------------------------------
        # ★ 分类内部按照摘要排序
        #
        # 摘要就是：
        # 第一行 + Caused by
        # ----------------------------------------------------

        sorted_items = sorted(
            items,
            key=lambda x: (
                extract_insight(
                    x[1]["normalized"],
                    x[1]["category"]
                ).lower(),
                -x[1]["count"],
                x[0]
            )
        )


        css_class = category_css.get(
            category,
            "other"
        )


        # ----------------------------------------------------
        # 分类标题
        # ----------------------------------------------------

        toc.append(
            '<tr>'
            '<td colspan="2" '
            'class="toc-category '
            + css_class
            + '">'
            '🔹 '
            + esc(category)
            + ' '
            '<span class="toc-category-count">'
            + str(len(sorted_items))
            + ' 个错误类型'
            + '</span>'
            '</td>'
            '</tr>'
        )


        # ----------------------------------------------------
        # 分类下面的错误
        # ----------------------------------------------------

        for fp, item in sorted_items:

            summary = extract_insight(
                item["normalized"],
                item["category"]
            )

            if not summary:
                summary = "未提取到摘要"


            # 短链接
            link_text = (
                "错误-"
                + fp[:8]
            )


            # ------------------------------------------------
            # 表格显示时：
            #
            # 换行转换成视觉分隔符，
            # 防止目录被撑得很高。
            #
            # title 中仍然保留完整换行。
            # ------------------------------------------------

            display_summary = (
                summary
                .replace(
                    "\r\n",
                    "  |  "
                )
                .replace(
                    "\n",
                    "  |  "
                )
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
                + '">'
                + esc(link_text)
                + '</a>'
                '</td>'
                '<td class="toc-summary" '
                'title="'
                + esc(summary)
                + '">'
                + esc(display_summary)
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
    # 不显示归一化。
    # 只显示随机详细样本。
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
                + esc(
                    item["category"]
                )
                + '</div>'
            )


            detail.append(
                '<div class="meta">'
                '<b>次数：</b>'
                + str(item["count"])
                + '</div>'
            )


            detail.append(
                '<div class="meta">'
                '<b>文件：</b>'
                + esc(
                    ", ".join(
                        sorted(
                            item["files"]
                        )
                    )
                )
                + '</div>'
            )


            detail.append(
                '<div class="meta">'
                '<b>首次：</b>'
                + esc(
                    item["first_time"]
                )
                + '</div>'
            )


            detail.append(
                '<div class="meta">'
                '<b>最后：</b>'
                + esc(
                    item["last_time"]
                )
                + '</div>'
            )


            # ------------------------------------------------
            # 随机详细样本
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
                '<a href="#toc">'
                '⬆ 返回目录'
                '</a>'
                '</div>'
            )


            detail.append(
                '</section>'
            )


    detail_html = "".join(detail)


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
    date_str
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
        category_stats
    )


    # HTML
    html_content = write_html(
        output,
        base_name,
        data,
        stats,
        category_stats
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
        os.path.abspath(
            excel_file
        ),
        os.path.abspath(
            html_file
        ),
    )


# ============================================================
# 收集日志文件
# ============================================================

def collect_files(
    file_path,
    dir_path
):

    # --------------------------------------------------------
    # 单文件
    # --------------------------------------------------------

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


    # --------------------------------------------------------
    # 目录
    # --------------------------------------------------------

    if (
        not dir_path
        or not os.path.isdir(
            dir_path
        )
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
                        os.path.abspath(
                            path
                        )
                    )

            except OSError:

                pass


    return sorted(files)


# ============================================================
# 主函数
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description=
        "SpringBoot日志分析 V4"
    )


    group = (
        parser
        .add_mutually_exclusive_group(
            required=True
        )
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


    # --------------------------------------------------------
    # 参数检查
    # --------------------------------------------------------

    if args.workers < 1:

        parser.error(
            "-w 必须大于等于1"
        )


    # --------------------------------------------------------
    # 收集文件
    # --------------------------------------------------------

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


    # --------------------------------------------------------
    # 合并
    # --------------------------------------------------------

    data, stats = merge(
        results
    )


    # --------------------------------------------------------
    # 日期
    # --------------------------------------------------------

    date_str = datetime.now().strftime(
        "%Y-%m-%d"
    )


    # --------------------------------------------------------
    # 输出
    # --------------------------------------------------------

    excel_file, html_file = (
        write_reports(
            args.output,
            data,
            stats,
            args.prefix,
            date_str
        )
    )


    # --------------------------------------------------------
    # 统计
    # --------------------------------------------------------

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