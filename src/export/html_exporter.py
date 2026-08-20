"""HTML 报告导出器。

对单个文件生成自包含的 HTML 报告（内嵌图表为 base64 PNG）。
按日志类型分派到不同导出器子类：
  * HyCommonHtmlExporter  — 概览 / SQL 性能 / 接口统计 / 错误分析 / 大结果集
  * HyFrameworkHtmlExporter — 概览 / 服务调用 / 错误分析 / 配置警告
"""
from __future__ import annotations

import base64
import io
from datetime import datetime
from typing import Any, Optional

from ..storage.query_engine import QueryEngine
from ..analysis.hycommon.sql_perf import sql_with_params, split_params

#: 明细表格每类最大行数（数据量正常时）
_MAX_ROWS = 50
#: 数据量特别大时，每类只保留 Top 10，报告保持紧凑
_MAX_ROWS_HUGE = 10
#: 判定「数据特别多」的总记录数阈值
_HUGE_ENTRIES = 200_000


def _fmt_num(v) -> str:
    try:
        return f"{v:,.0f}"
    except (TypeError, ValueError):
        return str(v)


def _fmt_ms(v) -> str:
    try:
        return f"{v:,.0f} ms"
    except (TypeError, ValueError):
        return "-"


def _chart_to_png(fig) -> str:
    """Render a matplotlib Figure to a base64 PNG data URI."""
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight",
                facecolor="white")
    buf.seek(0)
    data = base64.b64encode(buf.read()).decode("ascii")
    buf.close()
    return f"data:image/png;base64,{data}"


def _html_table(
    headers: list[str],
    rows: list[list[Any]],
    max_rows: int = _MAX_ROWS,
    col_classes: list[str] | None = None,
) -> str:
    """Render a data table as HTML; truncate and note overflow.

    ``col_classes`` maps each column to a CSS class controlling its width
    (e.g. "w-col-param", "w-col-sql"), so narrow/long columns keep a stable
    proportion instead of auto-sizing to content.
    """
    shown = rows[:max_rows]
    overflow = len(rows) - len(shown)
    head = "".join(f"<th>{h}</th>" for h in headers)
    body = ""
    for r in shown:
        cells = "".join(f"<td>{_esc(str(c))}</td>" for c in r)
        body += f"<tr>{cells}</tr>"
    note = (
        f'<p class="note">… 还有 {overflow} 行未显示</p>'
        if overflow > 0 else ""
    )
    if col_classes:
        colgroup = "<colgroup>" + "".join(
            f'<col class="{c}">' for c in col_classes
        ) + "</colgroup>"
    else:
        colgroup = ""
    return (
        f"<table>{colgroup}<thead><tr>{head}</tr></thead>"
        f"<tbody>{body}</tbody></table>{note}"
    )


def _esc(s: str) -> str:
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _card(title: str, value: str) -> str:
    return (
        f'<div class="card"><div class="card-title">{_esc(title)}</div>'
        f'<div class="card-value">{_esc(value)}</div></div>'
    )


_CSS = """
    body { font-family: -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif;
           margin: 0; padding: 24px; background: #eef1f5; color: #222; }
    .wrap { max-width: 1200px; margin: 0 auto; }
    h1 { font-size: 22px; border-bottom: 2px solid #4c72b0; padding-bottom: 8px; }
    h2 { font-size: 17px; color: #2b3a55; margin-top: 28px;
          border-left: 4px solid #4c72b0; padding-left: 8px; }
    h3 { font-size: 14px; color: #3a4a66; margin-top: 18px; }
    .meta { color: #666; font-size: 13px; margin-bottom: 8px; }
    .cards { display: flex; flex-wrap: wrap; gap: 10px; margin: 12px 0; }
    .card { background: #fff; border: 1px solid #e0e3e8; border-radius: 6px;
             padding: 10px 16px; min-width: 120px; }
    .card-title { color: #6b7078; font-size: 12px; }
    .card-value { font-size: 18px; font-weight: 600; color: #1c232c; margin-top: 4px; }
    table { width: 100%; border-collapse: collapse; background: #fff;
             font-size: 12.5px; margin-top: 6px; }
    colgroup col { width: auto; }
    th { background: #4c72b0; color: #fff; padding: 6px 8px; text-align: left;
          position: sticky; top: 0; }
    td { padding: 5px 8px; border-bottom: 1px solid #eef0f3;
          vertical-align: top; word-break: break-all; }
    tr:nth-child(even) td { background: #f8fafc; }
    /* 参数列：等宽字体 + 允许换行，避免挤占 SQL 列 */
    .w-col-param { width: 22%; min-width: 140px; }
    .w-col-sql { width: 40%; }
    .w-col-url { width: 30%; }
    .w-col-func { width: 26%; }
    .w-col-time { width: 14%; }
    .w-col-num { width: 8%; }
    td.w-col-param, td.w-col-url, td.w-col-func, td.w-col-sql {
        font-size: 11.5px; }
    .param-text { font-family: Menlo, Consolas, monospace; font-size: 11px;
                   word-break: break-all;
                   display: block; max-height: 130px; overflow: auto;
                   white-space: pre-wrap; }
    .param-filled { font-family: Menlo, Consolas, monospace; font-size: 10.5px;
                     word-break: break-all; display: block;
                     max-height: 180px; overflow: auto;
                     white-space: pre-wrap; margin: 4px 0 2px 0; }
    .note { color: #999; font-size: 12px; margin: 4px 0; }
    .chart { margin: 8px 0; }
    .chart img { max-width: 100%; border: 1px solid #e0e3e8; border-radius: 4px; }
    .empty { color: #999; font-size: 13px; padding: 8px; }
    .sqlfull { max-width: 640px; }
    .sqlhead { color: #4c72b0; font-size: 11px; font-weight: 600;
                margin-bottom: 2px; }
    .sqlpre { background: #f6f8fa; border: 1px solid #e0e3e8; border-radius: 4px;
               padding: 8px; font-family: Menlo, Consolas, monospace;
               font-size: 10.5px; white-space: pre-wrap; word-break: break-all;
               max-height: 220px; overflow: auto; margin: 0; }
    .titlebar { display: flex; justify-content: space-between; align-items: baseline;
                 border-bottom: 2px solid #4c72b0; padding-bottom: 8px; }
    .titlebar h1 { border: none; padding: 0; margin: 0; }
    .titlebar .author { color: #6b7078; font-size: 13px; }
    .stack { background: #f6f8fa; border: 1px solid #e0e3e8; border-radius: 4px;
              padding: 8px; font-family: Menlo, Consolas, monospace;
              font-size: 10.5px; white-space: pre-wrap; word-break: break-all;
              max-height: 300px; overflow: auto; }
    /* AWR 风格：每条慢 SQL 一个卡片块，头部指标 + 正文可滚动 */
    .sql-block { background: #fff; border: 1px solid #e0e3e8;
                  border-left: 4px solid #4c72b0; border-radius: 6px;
                  margin: 10px 0; padding: 10px 12px; box-shadow: 0 1px 2px rgba(0,0,0,0.04); }
    .sql-block .sql-block-head { display: flex; flex-wrap: wrap; gap: 14px;
                  align-items: center; font-size: 12.5px; color: #3a4a66; }
    .sql-block .sql-rank { font-size: 15px; font-weight: 700; color: #4c72b0;
                  background: #eef3fb; border-radius: 4px; padding: 2px 8px; }
    .sql-block .stat { white-space: nowrap; }
    .sql-block .stat b { color: #1c232c; font-weight: 600; }
    .sql-block .stat .lbl { color: #8a93a0; font-size: 11px; margin-right: 3px; }
    .sql-block .sql-labels { display: flex; gap: 10px; margin: 8px 0 2px 0;
                  font-size: 11.5px; color: #6b7078; }
    .sql-block .sql-labels .lbl { font-weight: 600; color: #4c72b0; }
    .sql-block pre { margin: 0; }
    .sql-block .sqlpre { max-height: 260px; }
    .sql-block .param-filled { max-height: 200px; }
    /* 错误种类报告: 可折叠块 + 调用链 */
    details.err-kind { margin: 10px 0; border: 1px solid #e0e3e8;
                  border-left: 4px solid #c0392b; border-radius: 6px; background: #fff;
                  box-shadow: 0 1px 2px rgba(0,0,0,0.04); }
    details.err-kind > summary { padding: 8px 12px; cursor: pointer; font-size: 13px;
                  color: #2b3a55; list-style: none; }
    details.err-kind > summary::-webkit-details-marker { display: none; }
    details.err-kind > summary .cnt { display: inline-block; background: #c0392b; color: #fff;
                  border-radius: 10px; padding: 0 8px; font-size: 12px; margin-right: 8px; }
    details.err-kind > summary .chain-lbl { color: #6b7078; font-size: 12px; margin-left: 8px; }
    .kind-body { padding: 0 12px 12px 12px; }
    .err-item { border: 1px solid #eef0f3; border-radius: 4px; padding: 8px 10px; margin: 8px 0; }
    .err-meta { font-size: 12px; color: #6b7078; margin-bottom: 4px; }
    .err-item .lbl { color: #8a93a0; font-size: 11px; margin-right: 6px; }
    .chain { background: #f6f8fa; border: 1px solid #e0e3e8; border-radius: 4px; padding: 8px;
             font-family: Menlo, Consolas, monospace; font-size: 11px; white-space: pre;
             max-height: 260px; overflow: auto; margin: 4px 0; line-height: 1.5; }
    .chain .root { color: #c0392b; font-weight: 700; }
    .chain .entry { color: #2f6fdb; }
    .chip { display: inline-block; border-radius: 10px; padding: 0 8px; font-size: 11px;
            margin-left: 6px; }
    .chip-db { background: #fdecea; color: #c0392b; }
"""


class HtmlExporter:
    """Base class: renders a self-contained HTML report for one log file.

    ``file_id`` selects one indexed file; ``None`` means the whole DB scope
    (all analyzed files). Subclasses implement :meth:`sections`.
    """

    #: 报告内显示的日志类型名
    type_label: str = "日志"

    def __init__(self, engine: QueryEngine, file_id: int | None = None):
        self._engine = engine
        self._file_id = file_id
        # 数据量特别大时每类只保留 Top 10，正常数据保留 Top 50
        f = None
        if file_id is not None:
            f = next((f for f in self._engine.files() if f["id"] == file_id), None)
        self.max_rows = (
            _MAX_ROWS_HUGE
            if f is not None and (f.get("entries") or 0) >= _HUGE_ENTRIES
            else _MAX_ROWS
        )

    # ------------------------------------------------------------------

    def render(self) -> str:
        f = None
        if self._file_id is not None:
            f = next((f for f in self._engine.files() if f["id"] == self._file_id), None)
        filename = f["path"].split("/")[-1] if f else self._report_name()
        generated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        sections = self.sections()

        html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>{_esc(self.type_label)}分析报告 - {_esc(filename)}</title>
<style>
{_CSS}
</style>
</head>
<body><div class="wrap">
    <div class="titlebar">
        <h1>资源管控中心-日志分析工具V1.0</h1>
        <span class="author">作者：SunZH</span>
    </div>
    <h2 style="border:none;color:#2b3a55;font-size:15px;margin-top:8px;">{_esc(self.type_label)}分析报告</h2>
    <div class="meta">文件：{_esc(filename)} · 生成时间：{generated}</div>
    {''.join(sections)}
</div></body></html>"""
        return html

    def _report_name(self) -> str:
        """导出范围对应的报告名(默认取首个文件的部署名前缀)。"""
        try:
            from .report_bundle import scope_report_name

            return scope_report_name(self._engine, None)
        except Exception:
            return "错误分析报告"

    def sections(self) -> list[str]:
        """Return the HTML body sections. Override in subclasses."""
        return []

    # ------------------------------------------------------------------

    def _file_filter(self):
        """概览区块的过滤条件：限定到当前导出的文件。"""
        from ..storage.query_engine import Filters

        if self._file_id is None:
            return None
        return Filters(file_ids=[self._file_id])

    def _overview_section(self) -> str:
        f = self._file_filter()
        total = self._engine.count(f)
        t0, t1 = self._engine.time_range(f)
        t0s = datetime.fromtimestamp(t0 / 1000).strftime("%m-%d %H:%M") if t0 else "-"
        t1s = datetime.fromtimestamp(t1 / 1000).strftime("%m-%d %H:%M") if t1 else "-"

        cards = "".join([
            _card("总记录数", _fmt_num(total)),
            _card("时间范围", f"{t0s} ~ {t1s}"),
        ])

        chart_html = ""
        levels = self._engine.level_counts(f)
        if levels:
            chart_html = self._chart(levels)

        return f"<h2>概览</h2><div class='cards'>{cards}</div>{chart_html}"

    # ------------------------------------------------------------------

    def _chart(self, data) -> str:
        """Render (label, value) pairs into a PNG data-URI chart.

        用 matplotlib 纯 Agg 后端离屏渲染，避免在导出线程创建 QWidget。
        """
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        labels = [str(d[0]) for d in data]
        values = [d[1] for d in data]
        from ..ui.common.chart_widget import PALETTE

        fig, ax = plt.subplots(figsize=(6.6, 3.6), dpi=110)
        if len(labels) <= 6:
            # 饼图
            ax.pie(values, labels=labels, colors=PALETTE, autopct="%1.0f%%",
                   startangle=90, counterclock=False,
                   wedgeprops=dict(width=0.42, edgecolor="white", linewidth=1))
            ax.set_title("", fontsize=10)
        else:
            # 柱状图
            ax.bar(range(len(values)), values,
                   color=[PALETTE[i % len(PALETTE)] for i in range(len(values))],
                   width=0.62, edgecolor="white")
            ax.set_xticks(range(len(labels)))
            ax.set_xticklabels(labels, rotation=30, ha="right", fontsize=8)
            ax.set_title("", fontsize=10)
        fig.tight_layout()
        out = _chart_to_png(fig)
        plt.close(fig)
        return f"<img src='{out}' alt='chart'>"


# ======================================================================
# HyCommon 导出器
# ======================================================================

class HyCommonHtmlExporter(HtmlExporter):
    type_label = "HyCommon"

    def __init__(self, engine: QueryEngine, file_id: int):
        super().__init__(engine, file_id)
        from ..analysis.hycommon import HyCommonAnalyzers

        self._an = HyCommonAnalyzers(engine)
        self._an.set_scope([file_id])

    def sections(self) -> list[str]:
        return [
            self._overview_section(),
            self._sql_section(),
            self._service_section(),
            self._error_section(),
            self._large_section(),
        ]

    # ------------------------------------------------------------------

    def _overview_section(self) -> str:
        f = self._file_filter()
        total = self._engine.count(f)
        t0, t1 = self._engine.time_range(f)
        t0s = datetime.fromtimestamp(t0 / 1000).strftime("%m-%d %H:%M") if t0 else "-"
        t1s = datetime.fromtimestamp(t1 / 1000).strftime("%m-%d %H:%M") if t1 else "-"
        err = self._an.error.summary()

        cards = "".join([
            _card("总记录数", _fmt_num(total)),
            _card("时间范围", f"{t0s} ~ {t1s}"),
            _card("错误数", _fmt_num(err["total"])),
            _card("堆栈行数", _fmt_num(err["stack_lines"])),
        ])

        chart_html = ""
        levels = self._engine.level_counts(f)
        if levels:
            chart_html = self._chart(levels)

        return f"<h2>概览</h2><div class='cards'>{cards}</div>{chart_html}"

    def _sql_section(self) -> str:
        s = self._an.sql.summary()
        cards = "".join([
            _card("SQL 调用", _fmt_num(s["total_calls"])),
            _card("平均耗时", _fmt_ms(s["avg_latency"])),
            _card("最大耗时", _fmt_ms(s["max_latency"])),
            _card("P95", _fmt_ms(s["p95"])),
            _card("P99", _fmt_ms(s["p99"])),
            _card("总返回行数", _fmt_num(s["total_rows"])),
        ])

        hist = self._an.sql.latency_histogram()
        hist_html = self._chart(hist) if hist else ""

        slow = self._an.sql.slow_sql(limit=self.max_rows)
        # 前 10 条慢 SQL 展示完整 SQL 内容，其余截断
        top10 = slow[:10]
        rest = slow[10:]
        table = self._slow_sql_table(top10, full=True)
        if rest:
            rest_rows = [
                [_fmt_ms(r["max_latency"]), _fmt_num(r["calls"]),
                 r["sql"][:160]]
                for r in rest
            ]
            table += _html_table(["最大耗时", "调用次数", "SQL 语句"],
                                 rest_rows)

        details = self._an.sql.details(limit=self.max_rows)
        # 去重：按 SQL + 参数 合并
        dedup: dict[tuple, dict] = {}
        for d in details:
            key = (d.get("sql"), d.get("params"))
            if key not in dedup:
                dedup[key] = dict(d)
        det_rows = [
            [r["ts"], _fmt_ms(r["latency"]), _fmt_num(r["row_count"]),
             f'<span class="param-text">{_esc(r.get("params", "") or "")}</span>',
             r["api_url"], r["call_func"]]
            for r in dedup.values()
        ]
        det_table = _html_table(
            ["时间", "耗时", "数据量", "调用参数", "接口URL", "调用函数"],
            det_rows,
            col_classes=[
                "w-col-time", "w-col-num", "w-col-num",
                "w-col-param", "w-col-url", "w-col-func",
            ],
        )

        return (
            f"<h2>SQL 性能</h2><div class='cards'>{cards}</div>"
            f"<div class='chart'>{hist_html}</div>"
            f"<h3>慢 SQL Top</h3>{table}"
            f"<h3>SQL 调用明细</h3>{det_table}"
        )

    def _slow_sql_table(self, rows: list[dict], full: bool = True) -> str:
        """慢 SQL 排行：每条慢 SQL 一个 AWR 风格卡片块。

        卡片头部是紧凑指标（最大/平均耗时、调用次数、最大/平均行数），
        正文按「SQL 语句」→「带参数 SQL」→「最大行数参数」三段堆叠，
        每段都是限高滚动块——SQL 或参数再长也不会把页面横向/纵向拉爆。
        """
        blocks = []
        for i, r in enumerate(rows, 1):
            sql_full = r.get("sql", "")
            sql_disp = sql_full if full else sql_full[:160]

            head = (
                f'<span class="sql-rank">#{i}</span>'
                f'<span class="stat"><span class="lbl">最大耗时</span>'
                f'<b>{_fmt_ms(r["max_latency"])}</b></span>'
                f'<span class="stat"><span class="lbl">平均耗时</span>'
                f'<b>{_fmt_ms(r["avg_latency"])}</b></span>'
                f'<span class="stat"><span class="lbl">调用次数</span>'
                f'<b>{_fmt_num(r["calls"])}</b></span>'
                f'<span class="stat"><span class="lbl">最大行数</span>'
                f'<b>{_fmt_num(r["max_rows"])}</b></span>'
                f'<span class="stat"><span class="lbl">平均行数</span>'
                f'<b>{_fmt_num(r["avg_rows"])}</b></span>'
            )

            sql_lbl = (
                f"SQL 语句（完整 {len(sql_full)} 字符，可复制）"
                if full and len(sql_full) > 160
                else "SQL 语句"
            )
            sql_block = (
                f'<pre class="sqlpre">{_esc(sql_disp)}</pre>'
                if not full
                else f'<pre class="sqlpre">{_esc(sql_full)}</pre>'
            )

            # 参数回填后的完整 SQL（与界面「带参数 SQL」Tab 一致）：
            # 优先 sample（原始字面量保留），缺失时退化为归一化 sql。
            raw = (r.get("sample") or "").strip()
            src = raw if raw.count("?") else sql_full
            params = r.get("max_rows_params", "") or ""
            filled = sql_with_params(src, params)

            filled_block = ""
            if full and filled != src:
                filled_block = (
                    f'<div class="sql-labels"><span class="lbl">带参数 SQL</span></div>'
                    f'<pre class="param-filled">{_esc(filled)}</pre>'
                )

            params_block = ""
            if full and params:
                n = len(split_params(params))
                params_block = (
                    f'<div class="sql-labels"><span class="lbl">最大行数参数</span>'
                    f'（{n} 个）</div>'
                    f'<pre class="param-text">{_esc(params)}</pre>'
                )

            blocks.append(
                f'<div class="sql-block">'
                f'<div class="sql-block-head">{head}</div>'
                f'<div class="sql-labels"><span class="lbl">{sql_lbl}</span></div>'
                f'{sql_block}{filled_block}{params_block}'
                f'</div>'
            )
        return "".join(blocks)

    def _service_section(self) -> str:
        s = self._an.service.summary()
        cards = "".join([
            _card("接口总数", _fmt_num(s["total_urls"])),
            _card("总调用", _fmt_num(s["total_calls"])),
            _card("平均耗时", _fmt_ms(s["overall_avg_latency"])),
            _card("最大耗时", _fmt_ms(s["max_latency"])),
        ])

        urls = self._an.service.by_calls(limit=self.max_rows)
        url_rows = [
            [_fmt_num(r["calls"]), _fmt_ms(r["avg_latency"]),
             _fmt_ms(r["max_latency"]), r["url"]]
            for r in urls
        ]
        table = _html_table(
            ["调用次数", "平均耗时", "最大耗时", "接口 URL"],
            url_rows,
            col_classes=["w-col-num", "w-col-num", "w-col-num", "w-col-url"],
        )

        chart_html = self._chart(
            [(r["url"], r["calls"]) for r in urls]
        ) if urls else ""

        return (
            f"<h2>接口统计</h2><div class='cards'>{cards}</div>"
            f"<div class='chart'>{chart_html}</div>{table}"
        )

    def _error_section(self) -> str:
        s = self._an.error.summary()
        cards = "".join([
            _card("错误总数", _fmt_num(s["total"])),
            _card("堆栈行数", _fmt_num(s["stack_lines"])),
        ])

        by_type = self._an.error.by_type(limit=10)
        type_rows = [[_fmt_num(r["count"]), r["type"], r["sample"][:120]]
                     for r in by_type]
        type_table = _html_table(
            ["次数", "错误类型", "示例"],
            type_rows,
            col_classes=["w-col-num", "w-col-url", "w-col-sql"],
        )

        chart_html = self._chart(
            [(r["type"], r["count"]) for r in by_type]
        ) if by_type else ""

        groups = self._an.error.groups(limit=min(20, self.max_rows))
        grp_rows = [[_fmt_num(r["stack_lines"]), r["ts"],
                     r["message"][:120]] for r in groups]
        grp_table = _html_table(
            ["堆栈行数", "时间", "错误消息"],
            grp_rows,
            col_classes=["w-col-num", "w-col-time", "w-col-sql"],
        )

        return (
            f"<h2>错误分析</h2><div class='cards'>{cards}</div>"
            f"<div class='chart'>{chart_html}</div>"
            f"<h3>错误类型</h3>{type_table}"
            f"<h3>错误分组</h3>{grp_table}"
        )

    def _large_section(self) -> str:
        s = self._an.large.summary()
        cards = "".join([
            _card("大结果集数", _fmt_num(s["total"])),
            _card("最大行数", _fmt_num(s["max_rows"])),
            _card("累计行数", _fmt_num(s["total_rows"])),
        ])
        rows = self._an.large.details(limit=self.max_rows)
        tbl_rows = [[r["ts"], r["message"][:200]] for r in rows]
        table = _html_table(
            ["时间", "警告消息"],
            tbl_rows,
            col_classes=["w-col-time", "w-col-sql"],
        )
        return f"<h2>大结果集</h2><div class='cards'>{cards}</div>{table}"


# ======================================================================
# HyFramework 导出器
# ======================================================================

class HyFrameworkHtmlExporter(HtmlExporter):
    """HyFramework 浓缩错误模型导出 —— 面向开发的错误交付报告。

    错误在解析期已被过滤(只留公司包帧/Caused by/触发SQL)并归一化分类,
    报告按「错误种类」聚合, 每种可展开看具体错误块的 时间/服务/接口/
    根因/公司调用链/触发SQL/Caused by 链 —— 开发拿着即可定位改哪个文件。
    长内容(SQL/堆栈/调用链)一律限高滚动, 报告页不撑爆。
    """

    type_label = "HyFramework 错误分析"

    #: 每种错误只展开一条代表样例(最近一次), 报告保持紧凑
    _EXAMPLES_PER_KIND = 1
    #: 错误种类可折叠块最多渲染几种
    _KIND_BLOCKS = 15

    def __init__(self, engine: QueryEngine, file_id: int | None = None):
        super().__init__(engine, file_id)
        from ..analysis.hyframework import HyFrameworkAnalyzers

        self._an = HyFrameworkAnalyzers(engine)
        self._an.set_scope([file_id] if file_id is not None else None)

    def sections(self) -> list[str]:
        return [
            self._overview_section(),
            self._kinds_section(),
            self._interface_section(),
            self._sql_section(),
            self._db_section(),
            self._files_section(),
        ]

    # ------------------------------------------------------------------

    def _scope(self):
        return self._file_filter()

    def _overview_section(self) -> str:
        f = self._scope()
        s = self._an.error.summary(f)
        cards = "".join([
            _card("错误总数", _fmt_num(s["total"])),
            _card("涉及服务", _fmt_num(s["services"])),
            _card("涉及Java文件", _fmt_num(s["java_files"])),
            _card("数据库错误", _fmt_num(s["db_errors"])),
            _card("时间范围", self._time_range_text(f)),
        ])

        kinds = self._an.error.by_kind(f, limit=20)
        chart_html = self._chart(
            [(k["exc_chain"] or "（无异常链）", k["count"]) for k in kinds]
        ) if kinds else ""

        return f"<h2>概览</h2><div class='cards'>{cards}</div>" + (
            f"<div class='chart'>{chart_html}</div>" if chart_html else ""
        )

    def _time_range_text(self, f) -> str:
        flt = f if f is not None else self._an.error._scope(None)
        where, params = self._an.error._where(flt)
        with self._engine._conn() as c:
            row = c.execute(
                f"SELECT MIN(ts_epoch), MAX(ts_epoch) FROM framework_error_blocks b{where}",
                params,
            ).fetchone()
        if not row or not row[0]:
            return "-"
        from datetime import datetime

        return (
            datetime.fromtimestamp(row[0] / 1000).strftime("%m-%d %H:%M")
            + " ~ "
            + datetime.fromtimestamp(row[1] / 1000).strftime("%m-%d %H:%M")
        )

    # ------------------------------------------------------------------

    def _kinds_section(self) -> str:
        f = self._scope()
        kinds = self._an.error.by_kind(f, limit=50)
        if not kinds:
            return "<h2>错误种类</h2><p class='empty'>未发现错误</p>"

        rows = [
            [_fmt_num(k["count"]), k["exc_chain"], k["root"],
             k["entry_point"], k["sample_ts"]]
            for k in kinds
        ]
        table = _html_table(
            ["次数", "异常链", "根因（归一化）", "入口方法", "最近时间"],
            rows,
            col_classes=["w-col-num", "w-col-url", "w-col-sql", "w-col-url", "w-col-time"],
        )

        blocks = "".join(
            self._kind_block(k) for k in kinds[: self._KIND_BLOCKS]
        )
        return (
            "<h2>错误种类（按异常链 + 归一化根因聚合）</h2>"
            f"{table}"
            "<h3>按种类展开详情（点击 + 号）</h3>"
            f"{blocks}"
        )

    def _kind_block(self, k: dict) -> str:
        dets = self._an.error.details_for_kind(
            k["exc_chain"], k["root"], self._scope(), limit=self._EXAMPLES_PER_KIND
        )
        items = "".join(self._err_item(d) for d in dets)
        chain_lbl = f'<span class="chain-lbl">{_esc(k["exc_chain"])}</span>'
        return (
            f'<details class="err-kind"><summary>'
            f'<span class="cnt">×{_fmt_num(k["count"])}</span>'
            f'{_esc(k["root"][:120])}{chain_lbl}'
            f"</summary><div class='kind-body'>{items}</div></details>"
        )

    def _err_item(self, d: dict) -> str:
        det = self._an.error.block_detail(d["id"]) or d
        ts = det.get("ts") or ""
        parts = [f'<span class="lbl">时间</span>{_esc(ts)}']
        if det.get("deployment"):
            parts.append(f'<span class="lbl">部署</span>{_esc(det["deployment"])}')
        if det.get("url_norm"):
            parts.append(f'<span class="lbl">接口</span>{_esc(det["url_norm"])}')
        if det.get("entry_point"):
            parts.append(f'<span class="lbl">入口</span>{_esc(det["entry_point"])}')
        if det.get("db_err_type"):
            parts.append(f'<span class="chip chip-db">{_esc(det["db_err_type"])}</span>')
        meta = '<div class="err-meta">' + "".join(parts) + "</div>"

        head = (
            f'<div class="err-meta"><span class="lbl">错误消息</span>'
            f'{_esc(det.get("error_head") or "")}</div>'
            f'<div class="err-meta"><span class="lbl">根因</span>'
            f'{_esc(det.get("root_cause_raw") or "")}</div>'
        )
        chain = self._chain_html(det)

        sql = ""
        raw_sql = det.get("trigger_sql_raw") or ""
        if raw_sql:
            sql = (
                f'<div class="sql-labels"><span class="lbl">触发 SQL</span>'
                f'（{len(raw_sql)} 字符）</div>'
                f'<pre class="sqlpre">{_esc(raw_sql)}</pre>'
            )
        causes = ""
        caused = det.get("caused_by") or []
        if caused:
            body = "\n\n".join(f"#{i + 1} {c}" for i, c in enumerate(caused))
            causes = (
                f'<div class="sql-labels"><span class="lbl">Caused by 链</span></div>'
                f'<pre class="sqlpre">{_esc(body)}</pre>'
            )
        return f'<div class="err-item">{meta}{head}{chain}{sql}{causes}</div>'

    def _chain_html(self, det: dict) -> str:
        frames = det.get("frames") or []
        top = det.get("top_frame_count") or 0
        chain = list(reversed(frames[:top])) + frames[top:]
        if not chain:
            return ""
        lines = []
        n = len(chain)
        for i, f in enumerate(chain):
            short = (f.get("cls") or "").split(".")[-1] or "?"
            loc = f"{f.get('file')}:{f.get('line')}" if f.get("line") else f.get("file")
            txt = f"{i + 1:>2}. {short}.{f.get('method')}({loc})"
            if i == 0:
                txt = f'<span class="entry">{_esc(txt)}</span>'
            elif i == n - 1:
                txt = f'<span class="root">{_esc(txt)} ← 根因</span>'
            else:
                txt = _esc(txt)
            lines.append(txt)
        return (
            '<div class="sql-labels"><span class="lbl">公司调用链（入口→根因）</span></div>'
            f'<pre class="chain">{"\n".join(lines)}</pre>'
        )

    # ------------------------------------------------------------------

    def _interface_section(self) -> str:
        f = self._scope()
        rows = self._an.error.by_interface(f, limit=self.max_rows)
        if not rows:
            return "<h2>接口统计</h2><p class='empty'>无</p>"
        table_rows = [
            [_fmt_num(r["n"]), r["url"], r["service"] or "-", _fmt_num(r["methods"])]
            for r in rows
        ]
        chart_html = self._chart([(r["url"], r["n"]) for r in rows[:10]]) if rows else ""
        return (
            "<h2>接口统计（归一化 URL，路径参数→{id}）</h2>"
            f"<div class='chart'>{chart_html}</div>"
            + _html_table(
                ["次数", "接口", "服务", "方法数"],
                table_rows,
                col_classes=["w-col-num", "w-col-url", "w-col-url", "w-col-num"],
            )
        )

    def _sql_section(self) -> str:
        f = self._scope()
        rows = self._an.error.by_sql(f, limit=self.max_rows)
        if not rows:
            return "<h2>SQL 统计</h2><p class='empty'>无</p>"
        table_rows = [
            [_fmt_num(r["n"]), _fmt_num(r["methods"]), r["sql"][:240]]
            for r in rows
        ]
        return (
            "<h2>SQL 统计（同一条 SQL 不同参数归一组）</h2>"
            + _html_table(
                ["次数", "方法数", "SQL"],
                table_rows,
                col_classes=["w-col-num", "w-col-num", "w-col-sql"],
            )
        )

    def _db_section(self) -> str:
        f = self._scope()
        rows = self._an.error.by_db(f, limit=20)
        if not rows:
            return "<h2>数据库错误</h2><p class='empty'>无</p>"
        table_rows = [
            [_fmt_num(r["n"]), r["db_err_type"], r["db_table"] or "-",
             _fmt_num(r["methods"])]
            for r in rows
        ]
        chart_html = self._chart([(r["db_err_type"], r["n"]) for r in rows]) if rows else ""
        return (
            "<h2>数据库错误（按错误性质）</h2>"
            f"<div class='chart'>{chart_html}</div>"
            + _html_table(
                ["次数", "错误性质", "示例表", "方法数"],
                table_rows,
                col_classes=["w-col-num", "w-col-url", "w-col-url", "w-col-num"],
            )
        )

    def _files_section(self) -> str:
        f = self._scope()
        rows = self._an.error.by_java_file(f, limit=self.max_rows)
        if not rows:
            return "<h2>涉及 Java 文件</h2><p class='empty'>无</p>"
        table_rows = [
            [_fmt_num(r["n"]), r["file"], _fmt_num(r["methods"]), _fmt_num(r["occurrences"])]
            for r in rows
        ]
        return (
            "<h2>涉及 Java 文件（按出错错误块数）</h2>"
            + _html_table(
                ["错误块数", "Java 文件", "方法数", "帧出现次数"],
                table_rows,
                col_classes=["w-col-num", "w-col-url", "w-col-num", "w-col-num"],
            )
        )


def exporter_for(parser_name: str, engine: QueryEngine, file_id: int) -> HtmlExporter:
    """按日志类型返回对应的导出器实例。"""
    if parser_name == "HyFramework":
        return HyFrameworkHtmlExporter(engine, file_id)
    return HyCommonHtmlExporter(engine, file_id)
