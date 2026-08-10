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
from ..analysis.hycommon.sql_perf import sql_with_params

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
    body {{ font-family: -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif;
           margin: 0; padding: 24px; background: #f4f5f7; color: #222; }}
    .wrap {{ max-width: 1100px; margin: 0 auto; }}
    h1 {{ font-size: 22px; border-bottom: 2px solid #4c72b0; padding-bottom: 8px; }}
    h2 {{ font-size: 17px; color: #2b3a55; margin-top: 28px;
          border-left: 4px solid #4c72b0; padding-left: 8px; }}
    h3 {{ font-size: 14px; color: #3a4a66; margin-top: 18px; }}
    .meta {{ color: #666; font-size: 13px; margin-bottom: 8px; }}
    .cards {{ display: flex; flex-wrap: wrap; gap: 10px; margin: 12px 0; }}
    .card {{ background: #fff; border: 1px solid #e0e3e8; border-radius: 6px;
             padding: 10px 16px; min-width: 120px; }}
    .card-title {{ color: #6b7078; font-size: 12px; }}
    .card-value {{ font-size: 18px; font-weight: 600; color: #1c232c; margin-top: 4px; }}
    table {{ width: 100%; border-collapse: collapse; background: #fff;
             font-size: 12.5px; margin-top: 6px; }}
    colgroup col {{ width: auto; }}
    th {{ background: #4c72b0; color: #fff; padding: 6px 8px; text-align: left;
          position: sticky; top: 0; }}
    td {{ padding: 5px 8px; border-bottom: 1px solid #eef0f3;
          vertical-align: top; word-break: break-all; }}
    tr:nth-child(even) td {{ background: #f8fafc; }}
    /* 参数列：等宽字体 + 允许换行，避免挤占 SQL 列 */
    .w-col-param {{ width: 22%; min-width: 140px; }}
    .w-col-sql {{ width: 40%; }}
    .w-col-url {{ width: 30%; }}
    .w-col-func {{ width: 26%; }}
    .w-col-time {{ width: 14%; }}
    .w-col-num {{ width: 8%; }}
    td.w-col-param, td.w-col-url, td.w-col-func, td.w-col-sql {{
        font-size: 11.5px; }}
    .param-text {{ font-family: Menlo, Consolas, monospace; font-size: 11px;
                   word-break: break-all;
                   display: block; max-height: 130px; overflow: auto;
                   white-space: pre-wrap; }}
    .param-filled {{ font-family: Menlo, Consolas, monospace; font-size: 10.5px;
                     word-break: break-all; display: block;
                     max-height: 180px; overflow: auto;
                     white-space: pre-wrap; margin: 4px 0 2px 0; }}
    .note {{ color: #999; font-size: 12px; margin: 4px 0; }}
    .chart {{ margin: 8px 0; }}
    .chart img {{ max-width: 100%; border: 1px solid #e0e3e8; border-radius: 4px; }}
    .empty {{ color: #999; font-size: 13px; padding: 8px; }}
    .sqlfull {{ max-width: 640px; }}
    .sqlhead {{ color: #4c72b0; font-size: 11px; font-weight: 600;
                margin-bottom: 2px; }}
    .sqlpre {{ background: #f6f8fa; border: 1px solid #e0e3e8; border-radius: 4px;
               padding: 8px; font-family: Menlo, Consolas, monospace;
               font-size: 10.5px; white-space: pre-wrap; word-break: break-all;
               max-height: 220px; overflow: auto; margin: 0; }}
    .titlebar {{ display: flex; justify-content: space-between; align-items: baseline;
                 border-bottom: 2px solid #4c72b0; padding-bottom: 8px; }}
    .titlebar h1 {{ border: none; padding: 0; margin: 0; }}
    .titlebar .author {{ color: #6b7078; font-size: 13px; }}
    .stack {{ background: #f6f8fa; border: 1px solid #e0e3e8; border-radius: 4px;
              padding: 8px; font-family: Menlo, Consolas, monospace;
              font-size: 10.5px; white-space: pre-wrap; word-break: break-all;
              max-height: 300px; overflow: auto; }}
"""


class HtmlExporter:
    """Base class: renders a self-contained HTML report for one log file.

    Subclasses implement :meth:`sections` returning the report body sections.
    """

    #: 报告内显示的日志类型名
    type_label: str = "日志"

    def __init__(self, engine: QueryEngine, file_id: int):
        self._engine = engine
        self._file_id = file_id
        # 数据量特别大时每类只保留 Top 10，正常数据保留 Top 50
        f = next((f for f in self._engine.files() if f["id"] == file_id), None)
        self.max_rows = (
            _MAX_ROWS_HUGE
            if f is not None and (f.get("entries") or 0) >= _HUGE_ENTRIES
            else _MAX_ROWS
        )

    # ------------------------------------------------------------------

    def render(self) -> str:
        f = next((f for f in self._engine.files() if f["id"] == self._file_id), None)
        filename = f["path"].split("/")[-1] if f else "unknown"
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

    def sections(self) -> list[str]:
        """Return the HTML body sections. Override in subclasses."""
        return []

    # ------------------------------------------------------------------

    def _file_filter(self):
        """概览区块的过滤条件：限定到当前导出的文件。"""
        from ..storage.query_engine import Filters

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
        """慢 SQL 表格。前 10 条用可展开的完整 SQL 块，其余截断。"""
        head = ("<th>最大耗时</th><th>平均耗时</th><th>调用次数</th>"
                "<th>最大行数</th><th>平均行数</th>"
                "<th>最大行数参数</th><th>SQL 语句</th>")
        colgroup = ("<colgroup>"
                    "<col class='w-col-num'><col class='w-col-num'>"
                    "<col class='w-col-num'><col class='w-col-num'>"
                    "<col class='w-col-num'><col class='w-col-param'>"
                    "<col class='w-col-sql'></colgroup>")
        body = ""
        for i, r in enumerate(rows, 1):
            sql_full = r.get("sql", "")
            sql_disp = sql_full if full else sql_full[:160]
            if full and len(sql_full) > 160:
                sql_cell = (
                    f'<div class="sqlfull"><div class="sqlhead">#{i} '
                    f'(完整 {len(sql_full)} 字符，可复制)</div>'
                    f'<pre class="sqlpre">{_esc(sql_full)}</pre></div>'
                )
            else:
                sql_cell = f'<div class="sqlfull"><pre class="sqlpre">{_esc(sql_disp)}</pre></div>'
            # 参数回填后的完整 SQL（与界面「带参数 SQL」Tab 一致）：
            # 优先 sample（原始字面量保留），缺失时退化为归一化 sql。
            raw = (r.get("sample") or "").strip()
            src = raw if raw.count("?") else sql_full
            params = r.get("max_rows_params", "") or ""
            filled = sql_with_params(src, params)
            filled_cell = (
                f'<div class="sqlfull"><div class="sqlhead">带参数 SQL</div>'
                f'<pre class="param-filled">{_esc(filled)}</pre></div>'
            ) if filled != src else ""
            # 参数串单独成块，等宽字体 + 限高滚动，避免超长参数把行撑爆
            params_html = (
                f'<span class="param-text">{_esc(params)}</span>'
                if params else '<span class="empty">-</span>'
            )
            body += (
                f"<tr><td>{_fmt_ms(r['max_latency'])}</td>"
                f"<td>{_fmt_ms(r['avg_latency'])}</td>"
                f"<td>{_fmt_num(r['calls'])}</td>"
                f"<td>{_fmt_num(r['max_rows'])}</td>"
                f"<td>{_fmt_num(r['avg_rows'])}</td>"
                f"<td>{params_html}</td>"
                f"<td>{sql_cell}{filled_cell}</td></tr>"
            )
        return f"<table>{colgroup}<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"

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
    type_label = "HyFramework"

    def __init__(self, engine: QueryEngine, file_id: int):
        super().__init__(engine, file_id)
        from ..analysis.hyframework import HyFrameworkAnalyzers

        self._an = HyFrameworkAnalyzers(engine)
        self._an.set_scope([file_id])

    def sections(self) -> list[str]:
        return [
            self._overview_section(),
            self._service_section(),
            self._error_section(),
        ]

    # ------------------------------------------------------------------

    def _overview_section(self) -> str:
        f = self._file_filter()
        total = self._engine.count(f)
        t0, t1 = self._engine.time_range(f)
        t0s = datetime.fromtimestamp(t0 / 1000).strftime("%m-%d %H:%M") if t0 else "-"
        t1s = datetime.fromtimestamp(t1 / 1000).strftime("%m-%d %H:%M") if t1 else "-"
        svc = self._an.service.summary()
        err = self._an.error.summary()
        param = self._an.param.summary()

        cards = "".join([
            _card("总记录数", _fmt_num(total)),
            _card("服务调用", _fmt_num(svc["total_calls"])),
            _card("错误数", _fmt_num(err["total"])),
            _card("配置警告", _fmt_num(param["total"])),
            _card("时间范围", f"{t0s} ~ {t1s}"),
        ])

        chart_html = ""
        levels = self._engine.level_counts(f)
        if levels:
            chart_html = self._chart(levels)

        return f"<h2>概览</h2><div class='cards'>{cards}</div>{chart_html}"

    def _service_section(self) -> str:
        s = self._an.service.summary()
        cards = "".join([
            _card("服务应用数", _fmt_num(s["total_apps"])),
            _card("总调用", _fmt_num(s["total_calls"])),
            _card("平均耗时", _fmt_ms(s["avg_latency"])),
            _card("最大耗时", _fmt_ms(s["max_latency"])),
        ])

        by_app = self._an.service.by_app(limit=self.max_rows)
        app_rows = [
            [_fmt_num(r["calls"]), _fmt_ms(r["avg_latency"]),
             _fmt_ms(r["max_latency"]), r["app"]]
            for r in by_app
        ]
        table = _html_table(
            ["调用次数", "平均耗时", "最大耗时", "服务应用"],
            app_rows,
            col_classes=["w-col-num", "w-col-num", "w-col-num", "w-col-url"],
        )

        chart_html = self._chart(
            [(r["app"], r["calls"]) for r in by_app]
        ) if by_app else ""

        slow = self._an.service.slow_calls(min_ms=1000, limit=self.max_rows)
        slow_rows = [[r["ts"], _fmt_ms(r["call_latency"]), r["service_app"]]
                     for r in slow]
        slow_table = _html_table(
            ["时间", "耗时", "服务应用"],
            slow_rows,
            col_classes=["w-col-time", "w-col-num", "w-col-url"],
        )

        return (
            f"<h2>服务调用</h2><div class='cards'>{cards}</div>"
            f"<div class='chart'>{chart_html}</div>{table}"
            f"<h3>慢调用（&gt;1s）</h3>{slow_table}"
        )

    def _error_section(self) -> str:
        s = self._an.error.summary()
        by_kind = {k: v for k, v in s["by_kind"]}
        cards = "".join([
            _card("错误总数", _fmt_num(s["total"])),
            _card("请求错误", _fmt_num(by_kind.get("req_error", 0))),
            _card("资源错误", _fmt_num(by_kind.get("res_error", 0))),
            _card("普通错误", _fmt_num(by_kind.get("error", 0))),
        ])

        chart_html = self._chart(s["by_kind"]) if s["by_kind"] else ""

        # 根因聚合（重点）
        roots = self._an.error.by_root_cause(limit=min(20, self.max_rows))
        root_rows = [[_fmt_num(r["count"]), r["root"], r.get("sql", "")] for r in roots]
        root_table = _html_table(
            ["次数", "根因", "触发SQL"],
            root_rows,
            col_classes=["w-col-num", "w-col-sql", "w-col-sql"],
        )

        urls = self._an.error.by_url(limit=min(20, self.max_rows))
        url_rows = [[_fmt_num(r["n"]), r["url"]] for r in urls]
        url_table = _html_table(
            ["次数", "URL"],
            url_rows,
            col_classes=["w-col-num", "w-col-url"],
        )

        details = self._an.error.details(limit=self.max_rows)
        det_rows = []
        for r in details:
            url = r.get("req_url") or r.get("res_url") or r.get("json_service_url") or ""
            msg = r.get("err_msg") or r.get("res_detail") or r.get("error_head") or ""
            det_rows.append([r["ts"], r["kind"], url, msg])
        det_table = _html_table(
            ["时间", "类型", "URL", "错误消息"],
            det_rows,
            col_classes=["w-col-time", "w-col-num", "w-col-url", "w-col-sql"],
        )

        return (
            f"<h2>错误分析</h2><div class='cards'>{cards}</div>"
            f"<div class='chart'>{chart_html}</div>"
            f"<h3>错误按根因聚合（Caused by 最深层）</h3>{root_table}"
            f"<h3>错误按 URL</h3>{url_table}"
            f"<h3>错误明细</h3>{det_table}"
        )

    def _param_section(self) -> str:
        s = self._an.param.summary()
        cards = "".join([
            _card("警告总数", _fmt_num(s["total"])),
            _card("涉及参数", _fmt_num(s["distinct_params"])),
        ])

        by_param = self._an.param.by_param(limit=self.max_rows)
        param_rows = [[_fmt_num(r["n"]), r["param"]] for r in by_param]
        param_table = _html_table(
            ["次数", "参数名"],
            param_rows,
            col_classes=["w-col-num", "w-col-url"],
        )

        chart_html = self._chart(
            [(r["param"], r["n"]) for r in by_param]
        ) if by_param else ""

        return (
            f"<h2>配置警告</h2><div class='cards'>{cards}</div>"
            f"<div class='chart'>{chart_html}</div>{param_table}"
        )


def exporter_for(parser_name: str, engine: QueryEngine, file_id: int) -> HtmlExporter:
    """按日志类型返回对应的导出器实例。"""
    if parser_name == "HyFramework":
        return HyFrameworkHtmlExporter(engine, file_id)
    return HyCommonHtmlExporter(engine, file_id)
