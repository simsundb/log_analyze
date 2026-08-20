"""报告导出：单文件 HTML、全部文件压缩包、错误分析汇总(HTML/Excel)。

文件命名约定: 日志文件名 = ``<部署名>_<原始日志名>``, 导出文件名取
第一个 ``_`` 之前的部分(部署名)。多部署合并导出时用 ``_`` 连接。

结构约定:
  * 单文件导出: 一个 .html 文件
  * 全部导出: 一个 .zip, 内含每个文件 <部署名>.html
  * 错误分析汇总: 整个分析范围(单文件或全部)一份 HTML / 一份 Excel,
    面向开发交付(按错误种类聚合 + 接口/SQL/数据库/Java文件维度)。
"""
from __future__ import annotations

import os
import zipfile

from ..storage.query_engine import QueryEngine
from .html_exporter import exporter_for


def deployment_prefix(path: str) -> str:
    """部署名 = 日志文件名第一个 ``_`` 之前的部分(用户约定: 部署名_原始日志名)。"""
    base = os.path.basename(path)
    head = base.split("_", 1)[0]
    return head or base.rsplit(".", 1)[0]


def scope_report_name(engine: QueryEngine, file_ids: list[int] | None = None) -> str:
    """导出范围内的部署名: 单一部署名, 少数用 ``_`` 连接, 太多用缩写。"""
    files = engine.files()
    if file_ids:
        keep = set(file_ids)
        files = [f for f in files if f["id"] in keep]
    names = list(dict.fromkeys(deployment_prefix(f["path"]) for f in files))
    if not names:
        return "错误分析报告"
    if len(names) == 1:
        return names[0]
    if len(names) <= 3:
        return "_".join(names)
    return f"{names[0]}_{names[1]}_等{len(names)}个部署"


def sanitize_filename(path: str) -> str:
    """Derive a safe file name from a log path (kept for zip export)."""
    return deployment_prefix(path)


# ----------------------------------------------------------------------
# HTML
# ----------------------------------------------------------------------

def export_single(engine: QueryEngine, file_id: int, dest_html: str) -> str:
    """Export one file's report as a standalone HTML file. Returns path."""
    info = next((f for f in engine.files() if f["id"] == file_id), None)
    if info is None:
        raise ValueError(f"file_id {file_id} not found")
    parser_name = info.get("parser_name") or "HyCommon"
    html = exporter_for(parser_name, engine, file_id).render()
    with open(dest_html, "w", encoding="utf-8") as fh:
        fh.write(html)
    return dest_html


def export_all(engine: QueryEngine, dest_zip: str) -> str:
    """Export every file's report into one zip, each as its own .html."""
    files = engine.files()
    with zipfile.ZipFile(dest_zip, "w", zipfile.ZIP_DEFLATED) as outer:
        for info in files:
            name = sanitize_filename(info["path"]) + ".html"
            parser_name = info.get("parser_name") or "HyCommon"
            html = exporter_for(parser_name, engine, info["id"]).render()
            outer.writestr(name, html, compress_type=zipfile.ZIP_DEFLATED)
    return dest_zip


def export_scope_html(
    engine: QueryEngine, dest_html: str, file_ids: list[int] | None = None
) -> str:
    """导出错误分析汇总 HTML(整个分析范围, 不按单文件拆)。

    ``file_ids`` 为 None/多文件 → 全量; 单文件 → 限该文件。
    """
    from .html_exporter import HyFrameworkHtmlExporter

    fid = file_ids[0] if file_ids and len(file_ids) == 1 else None
    html = HyFrameworkHtmlExporter(engine, fid).render()
    with open(dest_html, "w", encoding="utf-8") as fh:
        fh.write(html)
    return dest_html


# ----------------------------------------------------------------------
# Excel
# ----------------------------------------------------------------------

def export_scope_excel(
    engine: QueryEngine, dest_xlsx: str, file_ids: list[int] | None = None
) -> str:
    """导出错误分析汇总 Excel(openpyxl), 面向开发交付。"""
    from .excel_exporter import export_error_excel

    return export_error_excel(engine, dest_xlsx, file_ids=file_ids)
