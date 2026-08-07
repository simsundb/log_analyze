"""报告导出：单文件直接输出 HTML，全部文件输出压缩包。

结构约定：
  * 单文件导出：一个 .html 文件（无需压缩包）
  * 全部导出：一个 .zip，内含每个文件的 <文件名>.html
"""
from __future__ import annotations

import os
import zipfile

from ..storage.query_engine import QueryEngine
from .html_exporter import exporter_for


def sanitize_filename(path: str) -> str:
    """Derive a safe file name from a log path."""
    base = os.path.basename(path)
    return base.rsplit(".log", 1)[0] if base.endswith(".log") else base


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
