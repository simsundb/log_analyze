"""HyFramework 错误分析 Excel 导出(openpyxl)。

面向开发的交付物: 每个聚合维度一个 sheet(错误种类 / 接口 / SQL /
数据库 / Java文件), 加「错误明细」「公司调用链」两个明细 sheet。
计数列加 SUM 合计行, 表头冻结 + 自动筛选, 列宽按内容适配, 超长文本
(wrap_text)自动换行——错误再多也能在 Excel 里直接筛看/下钻。
"""
from __future__ import annotations

from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from ..analysis.hyframework import HyFrameworkAnalyzers

_FONT = "Microsoft YaHei"  # 中文商务文档统一用微软雅黑

_HEADER_FILL = PatternFill("solid", start_color="4C72B0")
_HEADER_FONT = Font(name=_FONT, bold=True, color="FFFFFF", size=11)
_BODY_FONT = Font(name=_FONT, size=10)
_BOLD_FONT = Font(name=_FONT, bold=True, size=10)
_THIN = Side(style="thin", color="D0D3D9")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
_WRAP = Alignment(vertical="top", wrap_text=True)
_CENTER = Alignment(vertical="center", horizontal="center", wrap_text=True)


def _sheet(
    wb: Workbook,
    title: str,
    headers: list[str],
    rows: list[list[Any]],
    sum_cols: tuple = (),
    widths: tuple = (),
) -> None:
    """写一个 sheet: 表头样式 + 数据 + 数值列 SUM 合计 + 冻结/筛选。"""
    ws = wb.create_sheet(title)
    ws.append(headers)
    for c in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=c)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = _CENTER
        cell.border = _BORDER
    ws.row_dimensions[1].height = 22

    for r in rows:
        ws.append(["" if v is None else v for v in r])

    # 合计行(仅在有数据时): 数值列用 SUM 公式, 避免手工算错
    n_rows = len(rows)
    total_row_no = None
    if sum_cols and n_rows:
        total_row_no = n_rows + 2
        ws.cell(row=total_row_no, column=1, value="合计")
        for col in sum_cols:
            L = get_column_letter(col)
            ws[f"{L}{total_row_no}"] = f"=SUM({L}2:{L}{n_rows + 1})"
        for c in range(1, len(headers) + 1):
            cell = ws.cell(row=total_row_no, column=c)
            cell.font = _BOLD_FONT
            cell.border = _BORDER

    # 正文样式: 等宽不适用于中文, 用 wrap_text 防长文本撑破
    for r in range(2, ws.max_row + 1):
        for c in range(1, len(headers) + 1):
            cell = ws.cell(row=r, column=c)
            cell.font = _BOLD_FONT if r == total_row_no else _BODY_FONT
            cell.border = _BORDER
            cell.alignment = _WRAP

    ws.freeze_panes = "A2"
    if ws.max_row > 1:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{ws.max_row}"

    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w


def export_error_excel(
    engine, dest_xlsx: str, file_ids: list[int] | None = None
) -> str:
    """把 HyFramework 错误分析结果导出为多 sheet Excel。返回路径。"""
    an = HyFrameworkAnalyzers(engine)
    an.set_scope(file_ids)
    err = an.error

    wb = Workbook()
    wb.remove(wb.active)  # 去掉默认空 sheet

    # 1) 错误种类(核心)
    kinds = err.by_kind(limit=200)
    _sheet(
        wb, "错误种类",
        ["次数", "异常链", "根因（归一化）", "入口方法", "最近时间", "示例接口"],
        [
            [k["count"], k["exc_chain"], k["root"], k["entry_point"],
             k["sample_ts"], k["sample_url"]]
            for k in kinds
        ],
        sum_cols=(1,),
        widths=(10, 36, 48, 42, 18, 42),
    )

    # 2) 接口
    urls = err.by_interface(limit=200)
    _sheet(
        wb, "接口",
        ["次数", "服务", "接口", "方法数"],
        [[r["n"], r["service"], r["url"], r["methods"]] for r in urls],
        sum_cols=(1,),
        widths=(10, 30, 62, 10),
    )

    # 3) SQL
    sqls = err.by_sql(limit=200)
    _sheet(
        wb, "SQL",
        ["次数", "方法数", "SQL（归一化）"],
        [[r["n"], r["methods"], r["sql"]] for r in sqls],
        sum_cols=(1, 2),
        widths=(10, 10, 100),
    )

    # 4) 数据库错误
    dbs = err.by_db(limit=50)
    _sheet(
        wb, "数据库错误",
        ["次数", "错误性质", "示例表", "方法数"],
        [[r["n"], r["db_err_type"], r["db_table"], r["methods"]] for r in dbs],
        sum_cols=(1,),
        widths=(10, 18, 26, 10),
    )

    # 5) 涉及 Java 文件
    files = err.by_java_file(limit=200)
    _sheet(
        wb, "Java文件",
        ["错误块数", "Java 文件", "方法数", "帧出现次数"],
        [[r["n"], r["file"], r["methods"], r["occurrences"]] for r in files],
        sum_cols=(1, 3),
        widths=(12, 56, 10, 12),
    )

    # 6) 错误明细：每种错误一条代表样例(最近一次)
    reps: list[dict] = []
    for k in err.by_kind(limit=200):
        rows = err.details_for_kind(k["exc_chain"], k["root"], limit=1)
        if rows:
            rows[0]["count"] = k["count"]
            reps.append(rows[0])
    _sheet(
        wb, "错误明细",
        ["次数", "时间", "部署", "接口", "异常链", "根因", "入口", "触发SQL"],
        [
            [r.get("count", 1), r["ts"], r["deployment"], r["url_norm"],
             r["exc_chain"], r["root_cause_raw"], r["entry_point"],
             r["trigger_sql_raw"]]
            for r in reps
        ],
        sum_cols=(1,),
        widths=(10, 19, 26, 46, 36, 52, 40, 80),
    )

    # 7) 公司调用链(各代表样例的链, 入口→根因)
    chain_rows: list[list[Any]] = []
    for d in reps[:200]:
        det = err.block_detail(d["id"])
        if not det:
            continue
        frames = det.get("frames") or []
        top = det.get("top_frame_count") or 0
        chain = list(reversed(frames[:top])) + frames[top:]
        n = len(chain)
        for i, f in enumerate(chain):
            mark = "入口" if i == 0 else ("根因" if i == n - 1 else "")
            chain_rows.append(
                [det["ts"], det.get("deployment", ""), i + 1,
                 (f.get("cls") or "").split(".")[-1],
                 f.get("method"), f.get("file"), f.get("line") or "", mark]
            )
    _sheet(
        wb, "公司调用链",
        ["时间", "部署", "序号", "类", "方法", "文件", "行号", "标记"],
        chain_rows,
        widths=(19, 26, 8, 40, 32, 30, 8, 8),
    )

    wb.save(dest_xlsx)
    return dest_xlsx
