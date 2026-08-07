"""报告打包：单个文件报告压缩包 / 全部文件两级压缩包。

结构约定：
  * 单文件导出：一个 .zip，内含 <文件名>.html
  * 全部导出：外层 .zip 内含 N 个 .zip（每个文件一个报告压缩包），
    即两层结构 —— 外层 zip 的每项又是一个独立 zip。
"""
from __future__ import annotations

import os
import zipfile
from typing import Optional

from ..storage.query_engine import QueryEngine
from .html_exporter import HtmlExporter


def sanitize_filename(path: str) -> str:
    """Derive a safe zip-entry name from a log path."""
    base = os.path.basename(path)
    return base.rsplit(".log", 1)[0] if base.endswith(".log") else base


def export_single(engine: QueryEngine, file_id: int, dest_zip: str) -> str:
    """Export one file's report as a standalone zip. Returns zip path."""
    info = next((f for f in engine.files() if f["id"] == file_id), None)
    if info is None:
        raise ValueError(f"file_id {file_id} not found")
    name = sanitize_filename(info["path"]) + ".html"
    html = HtmlExporter(engine, file_id).render()

    with zipfile.ZipFile(dest_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(name, html, compress_type=zipfile.ZIP_DEFLATED)
    return dest_zip


def export_all(engine: QueryEngine, dest_zip: str) -> str:
    """Export every file's report: outer zip containing one inner zip per file."""
    files = engine.files()
    with zipfile.ZipFile(dest_zip, "w", zipfile.ZIP_DEFLATED) as outer:
        for info in files:
            name = sanitize_filename(info["path"])
            html = HtmlExporter(engine, info["id"]).render()
            # inner zip in memory
            inner_buf = _zip_bytes({name + ".html": html})
            outer.writestr(f"{name}/reports.zip", inner_buf,
                           compress_type=zipfile.ZIP_DEFLATED)
    return dest_zip


def _zip_bytes(entries: dict[str, str]) -> bytes:
    import io

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in entries.items():
            zf.writestr(name, content, compress_type=zipfile.ZIP_DEFLATED)
    return buf.getvalue()
