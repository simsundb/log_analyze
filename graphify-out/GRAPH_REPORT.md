# Graph Report - log_analyze  (2026-08-20)

## Corpus Check
- 75 files · ~32,692 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 853 nodes · 1753 edges · 53 communities (48 shown, 5 thin omitted)
- Extraction: 98% EXTRACTED · 2% INFERRED · 0% AMBIGUOUS · INFERRED: 40 edges (avg confidence: 0.52)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `06ccad62`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- indexer.py
- html_exporter.py
- RawLogTab
- hyframework_parser.py
- Filters
- BasePanel
- FilePanel
- sql_slow_detail_dialog.py
- query_engine.py
- HyCommonAnalyzers
- 日志分析工具
- FrameworkErrorAnalyzer
- StatsCards
- BaseParser
- HyFrameworkParser
- MainWindow
- sql_perf.py
- ServiceCallAnalyzer
- report_bundle.py
- HyFrameworkAnalyzers
- HyCommonParser
- LogEntry
- ChartWidget
- app.py
- main_window.py
- ErrorStatsAnalyzer
- DetailTableView
- _DetailDialog
- 二、功能需求
- TimeSeriesAnalyzer
- ServiceStatsAnalyzer
- FilterBar
- FrameworkErrorTab
- datetime
- sql_perf_tab.py
- ErrorBlock
- export_error_excel
- overview_tab.py
- LargeResultAnalyzer
- export_single
- HelpDialog
- panels/hycommon/__init__.py
- StatCard
- rthook_fix_pyside6_signature.py
- build.sh
- CLAUDE.md

## God Nodes (most connected - your core abstractions)
1. `Filters` - 89 edges
2. `QueryEngine` - 63 edges
3. `MainWindow` - 28 edges
4. `FrameworkErrorAnalyzer` - 25 edges
5. `DetailTableView` - 25 edges
6. `HyCommonAnalyzers` - 24 edges
7. `FilePanel` - 23 edges
8. `ChartWidget` - 22 edges
9. `StatsCards` - 22 edges
10. `BaseParser` - 21 edges

## Surprising Connections (you probably didn't know these)
- `main()` --calls--> `FrameworkErrorAnalyzer`  [EXTRACTED]
  _regression_verify.py → src/analysis/hyframework/framework_error.py
- `main()` --calls--> `QueryEngine`  [EXTRACTED]
  _regression_verify.py → src/storage/query_engine.py
- `main()` --calls--> `Indexer`  [EXTRACTED]
  _regression_verify.py → src/storage/indexer.py
- `HyCommonAnalyzers` --uses--> `ErrorStatsAnalyzer`  [INFERRED]
  src/analysis/hycommon/__init__.py → src/analysis/hycommon/error_stats.py
- `HyCommonAnalyzers` --uses--> `LargeResultAnalyzer`  [INFERRED]
  src/analysis/hycommon/__init__.py → src/analysis/hycommon/large_result.py

## Import Cycles
- None detected.

## Communities (53 total, 5 thin omitted)

### Community 0 - "indexer.py"
Cohesion: 0.06
Nodes (33): Cursor, check(), main(), 回归验证: HyFramework 浓缩错误块模型 + 各维度聚合。 用合成 hyframework 日志(覆盖 res_error / req_error…, _deployment_of(), _detect_encoding(), _FileWorker, Indexer (+25 more)

### Community 1 - "html_exporter.py"
Cohesion: 0.10
Nodes (23): 把空格分隔的参数列表切成单个参数；日期时间（含内部空格）作为一个整体。 如 ``"0306% 2026-08-06 00:00:00.0 1"`` →…, split_params(), _card(), _chart_to_png(), _esc(), exporter_for(), _fmt_ms(), _fmt_num() (+15 more)

### Community 2 - "RawLogTab"
Cohesion: 0.07
Nodes (15): QAbstractTableModel, QModelIndex, LogTableModel, LogTableView, Any, QTableView, QTableView pre-configured for virtualized log browsing., ``columns`` is a list of (key, title) where key is a column name from… (+7 more)

### Community 3 - "hyframework_parser.py"
Cohesion: 0.10
Nodes (32): _extract_sql(), HyFramework (hy.framework) 日志解析 —— 浓缩错误块模型。 解析期直接做「先过滤、后压缩」: * 只保留 ERROR…, 从错误块整段文本中提取触发 SQL(取匹配到的最长一条)。 按行扫描 ``executing SQL [...]`` / ``SQL [...]``(截到首个…, clean_noise(), Shared helpers for the block-based Java error parsing. HyCommon and HyFramework…, Strip GaussDB driver / connection noise from an exception message., Turn the deepest Caused-by body into a short, greppable root cause. Handles the…, root_cause_from_body() (+24 more)

### Community 4 - "Filters"
Cohesion: 0.16
Nodes (13): Filters, Any, Connection, QueryEngine, List all indexed files with their id, path, size and entry count., Common filters shared by the raw-log viewer and analyzers., Recent DBCall rows with latency >= min_latency, newest first., (percentile, latency) pairs for 50/90/95/99. Uses ``COUNT`` + ``ORDER BY ...… (+5 more)

### Community 5 - "BasePanel"
Cohesion: 0.09
Nodes (17): QStackedWidget, PanelManager, Manages the current analysis panel and swaps it on log-type change., Holds all panels in a stack, one per (parser_name, engine). When no panel…, Route a file selection change to the current panel., BasePanel, QWidget, Abstract analysis panel. Subclass per log type. (+9 more)

### Community 6 - "FilePanel"
Cohesion: 0.09
Nodes (12): FilePanel, QLabel, QWidget, Left sidebar: log-type selector, file list, dimension selection, analyze button., dims: list of (key, label, default_checked)., Return keys of all checked dimensions (all = empty list)., Files selected for analysis (or all loaded if none selected)., file_id of the currently focused file, -1 if none. (+4 more)

### Community 7 - "sql_slow_detail_dialog.py"
Cohesion: 0.14
Nodes (23): QScrollArea, _quote_param(), 数字原样返回，其余包单引号（转义内部单引号），便于阅读还原后的 SQL。, 把 SQL 中的 ? 占位符逐个替换为具体参数，返回带参数 SQL。 尽力而为：参数个数与占位符不一致时（日志参数被截断、或参数里仍含未识别…, sql_with_params(), _field_name(), _hint(), _mono_text() (+15 more)

### Community 8 - "query_engine.py"
Cohesion: 0.10
Nodes (15): _error_type(), 错误分析器：错误类型分类、错误时间线、异常堆栈查看。 汇总：错误总数、按错误头部分类统计、错误随时间分布。 明细：每条错误记录（含完整堆栈行数）。, 从错误消息中提取可读的类型标签。 优先匹配： * "实体类别:com.xxx.ClassName" → 取 ClassName * 含…, HyCommon 分析器门面：统一暴露所有分析维度。 UI 面板通过这一个类访问全部分析能力，方便未来在菜单/导出中复用。, 大结果集分析器：返回行数超过阈值的查询识别。 汇总：大结果集总数、最大返回行数、涉及 SQL 数量。 明细：每条大结果集记录（SQL/行数/耗时/时间）。, 接口/服务分析器：按接口 URL 聚合调用次数、耗时，识别热点接口。 汇总：接口总数、总调用数、平均耗时 Top 接口。…, 时序分析器：请求量随时间分布（按小时/分钟），识别峰值时段。 汇总：覆盖时间范围、总请求数、峰值时段。 明细：每个时间桶的请求数。, HyFramework 错误分析器 —— 浓缩错误块模型。 解析期已把错误「过滤 + 归一化 + 分类」成… (+7 more)

### Community 9 - "HyCommonAnalyzers"
Cohesion: 0.12
Nodes (12): HyCommonAnalyzers, 聚合所有 HyCommon 分析器。每个分析器提供 summary() + details()。, Restrict all analyzers to specific files (None = all files)., 刷新所有缓存（当前无缓存，占位便于后续优化）。, ErrorTab, QWidget, HyCommonPanel, HyCommon 分析面板：组合原始日志 + 5 个分析 Tab。 通过 @register_panel 注册到面板注册表，PanelManager… (+4 more)

### Community 10 - "日志分析工具"
Cohesion: 0.08
Nodes (24): HyCommon 日志格式参考, HyFramework 日志格式参考, 产物与对方使用, 使用说明, 依赖, 分发注意事项, 分层结构, 功能特性 (+16 more)

### Community 11 - "FrameworkErrorAnalyzer"
Cohesion: 0.20
Nodes (6): FrameworkErrorAnalyzer, Any, 按 (异常链, 归一化根因) 聚合错误种类, 每类带一条代表样本。, 按公司 Java 文件聚合: 出错的错误块数 + 涉及方法数。, 单块完整详情: 头字段 + 公司调用链 + 各层 Caused by。, WHERE 子句(带 ``b.`` 前缀), 作用于 framework_error_blocks。

### Community 12 - "StatsCards"
Cohesion: 0.16
Nodes (13): 通用分析明细表格：列定义 + 数据，供各分析 Tab 复用。 与原始日志表格不同，这是「完整结果」表格——分析结果的明细行数有限 （几百到几千），一次加载进…, 美化的小节标题（带图标前缀，用于各分析 Tab 的分段标题）。, section_label(), 通用过滤栏：数值阈值过滤（如最低耗时 / 最小调用次数 / 最低行数）。 用于分析 Tab 顶部的条件过滤，通过 :attr:`changed`…, QWidget, Reusable stat-card strip showing key numbers at the top of a tab., StatsCards, 错误分析 Tab。 「汇总」：统计卡片（错误总数/堆栈行数）。 「明细」：错误类型分布饼图、错误分组列表（每条错误 + 堆栈行数）、 双击错误分组 →… (+5 more)

### Community 13 - "BaseParser"
Cohesion: 0.14
Nodes (11): ABC, BaseParser, Abstract parser interface and detection helpers., Streaming line parser for one log format. A parser is stateful per file: the…, Return True if this parser recognises ``sample_line`` (first non-empty line of…, Called before each new file. Clear any per-file state., Parser for the HyCommon log format. Format (tab-separated-ish prefix, 4 fields…, Parser package. Importing the built-in parser modules here makes them visible… (+3 more)

### Community 14 - "HyFrameworkParser"
Cohesion: 0.12
Nodes (11): FrameworkErrorBlock, 一条浓缩的错误块。所有字段在解析期填好,写入即查询。, 返回「入口 → 根因」顺序的公司调用链(用于详情展示)。, _as_str(), _BlockAccum, _Head, HyFrameworkParser, Match (+3 more)

### Community 15 - "MainWindow"
Cohesion: 0.15
Nodes (6): QMainWindow, MainWindow, 当前引擎对应的日志类型名（从 files 表 parser_name 推断）。, Rebuild the panel with the selected dimensions, keeping scope., Hide analysis tabs not selected in the left panel., 将窗口初始位置移到当前屏幕可用区域（不含任务栏）的中心。 若窗口大于可用区域，则先等比收缩到区域内，避免部分窗口在屏幕外。

### Community 16 - "sql_perf.py"
Cohesion: 0.17
Nodes (10): _join_where(), normalize_sql(), Any, SQL 性能分析器：慢 SQL 排行、耗时分布、接口/函数聚合。 每个查询都返回「汇总」(summary) + 「明细」(details) 两部分， 供界面…, Restrict subsequent queries to specific files (None = all)., 总体指标：SQL 调用数、平均/最大耗时、总返回行数、百分位。, 慢 SQL 排行：按归一化 SQL 聚合，统计次数/平均/最大耗时。 （归一化在 Python 层按 `d.sql` 做，因为 SQLite 内做正则成本高；…, 明细：最近 N 条 SQL 调用（含 SQL/耗时/行数/函数/URL/traceId）。 (+2 more)

### Community 17 - "ServiceCallAnalyzer"
Cohesion: 0.18
Nodes (6): ParamWarnAnalyzer, Any, Any, 按服务应用聚合调用次数/平均耗时/最大耗时。, 慢调用：耗时超过 min_ms 的远程调用明细。, ServiceCallAnalyzer

### Community 18 - "report_bundle.py"
Cohesion: 0.15
Nodes (15): 导出模块：HTML 报告 + Excel 汇总 + 压缩包打包。, deployment_prefix(), export_all(), export_scope_excel(), export_scope_html(), 报告导出：单文件 HTML、全部文件压缩包、错误分析汇总(HTML/Excel)。 文件命名约定: 日志文件名 = ``<部署名>_<原始日志名>``,…, 导出错误分析汇总 Excel(openpyxl), 面向开发交付。, 部署名 = 日志文件名第一个 ``_`` 之前的部分(用户约定: 部署名_原始日志名)。 (+7 more)

### Community 19 - "HyFrameworkAnalyzers"
Cohesion: 0.18
Nodes (8): HyFrameworkAnalyzers, FrameworkOverviewTab, QWidget, HyFramework 分析概览 Tab —— 浓缩错误块模型。 「汇总」: 统计卡片(错误总数/涉及服务/涉及Java文件/数据库错误/时间范围)。…, HyFrameworkPanel, HyFramework 分析面板：组合原始日志 + 各分析 Tab。 通过 @register_panel 注册到面板注册表，PanelManager…, Class decorator registering a panel for a parser display name., register_panel()

### Community 20 - "HyCommonParser"
Cohesion: 0.17
Nodes (7): HyCommonEntry, One parsed HyCommon log line. For ``#M:DBCall#`` lines the structured fields…, Row payload for the ``hycommon`` extension table. Only structured kinds (dbcall…, HyCommonParser, _int_or(), Match, register

### Community 21 - "LogEntry"
Cohesion: 0.14
Nodes (10): HyCommon-specific log entry with structured SQL call fields., HyFrameworkEntry, HyFramework-specific log entry. 与 HyCommon 不同，hy.framework 日志聚焦「框架层」调用：远程服务调用、…, 一条解析后的 hy.framework 日志行。 ``kind`` 表示消息类别： * "param_warn" — 应用参数未配置警告 *…, Row payload for the ``hyframework`` extension table. 结构化类型（remote_call /…, LogEntry, Base log entry model shared by all log types., A single parsed log line. All log types derive from this. Fields are stored raw… (+2 more)

### Community 22 - "ChartWidget"
Cohesion: 0.18
Nodes (11): cap_categories(), ChartWidget, QWidget, Matplotlib chart widget embedded in a Qt layout. Design goals: * Category caps…, Donut pie with a category cap and a side legend for long labels., Compact data table inside the figure (for self-contained exports)., Return (labels, values, colors) with excess folded into 其他. Keeps the top…, A QWidget wrapping one matplotlib figure with a fixed aspect. (+3 more)

### Community 23 - "app.py"
Cohesion: 0.17
Nodes (13): Logger, LogRecord, main(), QApplication bootstrap and global stylesheet., 定位资源文件：打包后(PyInstaller)在 ``sys._MEIPASS`` 下，开发期在项目根。, _resource_path(), _fmt_record(), install_excepthook() (+5 more)

### Community 24 - "main_window.py"
Cohesion: 0.14
Nodes (6): QThread, AnalyzeWorker, ProgressDialog, QDialog, Modal progress dialog used while indexing large files., Main application window: layout, menus, and the analyze pipeline.

### Community 25 - "ErrorStatsAnalyzer"
Cohesion: 0.20
Nodes (6): ErrorStatsAnalyzer, Any, 错误明细：最近 N 条 ERROR 记录（含错误消息）。, 取一条错误的完整堆栈（头部 + 所有堆栈行）。, 错误分组：每条 ERROR 作为一个组，含堆栈行数。 error_groups 内部已过滤 e.kind='error'，因此这里不能传 kinds，…, 错误按头部消息分类统计（去掉包名前缀，提取异常类型）。

### Community 26 - "DetailTableView"
Cohesion: 0.16
Nodes (7): DetailTableView, Any, QTableView, 把视图行号（可能经排序代理）映射为源模型行号。, 结果表格。构造时传入列定义与数据，支持点击列名排序。, ParamWarnTab, QWidget

### Community 27 - "_DetailDialog"
Cohesion: 0.16
Nodes (9): QPlainTextEdit, QSortFilterProxyModel, _DetailDialog, QDialog, QLabel, 显示一行所有列完整内容的对话框。 布局：短字段用紧凑网格（字段名小标签 + 值），长内容（SQL/错误/堆栈）…, 排序代理：数值列按数值排，文本列按字符串排。, columns: (key, title, width)。key 为数据 dict 的字段名。 (+1 more)

### Community 28 - "二、功能需求"
Cohesion: 0.14
Nodes (13): 2.1 文件管理, 2.2 日志浏览, 2.3 分析面板, 2.4 图表, 2.5 导出, 2.6 打包分发, 一、核心需求, 三、非功能需求 (+5 more)

### Community 29 - "TimeSeriesAnalyzer"
Cohesion: 0.26
Nodes (5): Any, 请求量时序（按小时/分钟）。所有 kind 计入（含堆栈行除外）。, SQL 调用时序（每桶调用数 + 平均耗时）。, 构造 WHERE。``extra`` 为必选附加条件；``prefix`` 用于 entries 表列名前缀。, TimeSeriesAnalyzer

### Community 30 - "ServiceStatsAnalyzer"
Cohesion: 0.35
Nodes (3): Any, 单接口明细：属于该 URL 的所有 SQL 调用。, ServiceStatsAnalyzer

### Community 31 - "FilterBar"
Cohesion: 0.20
Nodes (5): FilterBar, QWidget, 带启用开关的数值阈值过滤栏。 启用后返回设定的阈值，未启用返回 None。, QWidget, ServiceCallTab

### Community 32 - "FrameworkErrorTab"
Cohesion: 0.29
Nodes (3): FrameworkErrorTab, QWidget, 点聚合维度的一行 → 切回「错误种类」页并加载对应错误块。

### Community 33 - "datetime"
Cohesion: 0.22
Nodes (7): datetime, FrameworkFrame, 浓缩的 HyFramework 错误块模型。 解析期把一条 ERROR 时间戳行及其下的所有堆栈续行压缩成一条…, 人可读的单帧: ``PersonSelectController.retrieve(PersonSelectController.java:43)``, parse_ts(), Fast parsing of the fixed-width log timestamp. Format (guaranteed by the parser…, Parse ``ts_raw`` into ``(datetime, epoch_millis)``. ``epoch_millis`` uses…

### Community 34 - "sql_perf_tab.py"
Cohesion: 0.27
Nodes (7): _open_slow_detail(), _param_count(), QWidget, SQL 性能分析 Tab。 「汇总」：统计卡片（调用数/平均/最大耗时/P50/P90/P95/P99）。 「明细」：慢 SQL Top…, 双击慢 SQL 排行行 → 弹出含「带参数 SQL」Tab 的明细对话框。, 统计调用参数的数量（空格分隔）。空参数返回 0。, SqlPerfTab

### Community 35 - "ErrorBlock"
Cohesion: 0.24
Nodes (6): ErrorBlock, extract_sql(), Close the block, attach chain fields to the head, return all rows., Extract the trigger SQL from a list of Caused-by bodies. Two formats are…, State for one open error block (headline + buffered continuation lines).…, Feed one continuation line (no timestamp prefix) into the block.

### Community 36 - "export_error_excel"
Cohesion: 0.32
Nodes (7): export_error_excel(), Any, HyFramework 错误分析 Excel 导出(openpyxl)。 面向开发的交付物: 每个聚合维度一个 sheet(错误种类 / 接口 / SQL /…, 写一个 sheet: 表头样式 + 数据 + 数值列 SUM 合计 + 冻结/筛选。, 把 HyFramework 错误分析结果导出为多 sheet Excel。返回路径。, _sheet(), Workbook

### Community 37 - "overview_tab.py"
Cohesion: 0.36
Nodes (4): _fmt_ms(), OverviewTab, QWidget, 分析概览 Tab：总体统计 + 级别分布 + 请求量时序。 「汇总」：顶部统计卡片（总记录数/文件数/时间范围/错误数）。…

### Community 39 - "export_single"
Cohesion: 0.29
Nodes (4): export_single(), Export one file's report as a standalone HTML file. Returns path., 导出当前选中文件的报告为独立 HTML 文件(文件名取部署名前缀)。, Run an export in a worker thread with a progress dialog.

### Community 40 - "HelpDialog"
Cohesion: 0.33
Nodes (3): HelpDialog, QDialog, 帮助手册对话框：内嵌的使用说明，可滚动浏览。 通过 QTextBrowser 渲染 HTML 手册内容，支持键盘导航、查找、打印。

### Community 41 - "panels/hycommon/__init__.py"
Cohesion: 0.33
Nodes (3): HyCommon analysis panel package. Importing the panel module here makes it…, HyFramework panel package (registers via @register_panel)., Panels package. Importing the built-in panel packages makes them statically…

## Knowledge Gaps
- **32 isolated node(s):** `build.sh script`, `graphify`, `功能特性`, `依赖`, `产物与对方使用` (+27 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **5 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Filters` connect `Filters` to `html_exporter.py`, `RawLogTab`, `overview_tab.py`, `LargeResultAnalyzer`, `query_engine.py`, `FrameworkErrorAnalyzer`, `sql_perf.py`, `ServiceCallAnalyzer`, `ErrorStatsAnalyzer`, `TimeSeriesAnalyzer`, `ServiceStatsAnalyzer`?**
  _High betweenness centrality (0.175) - this node is a cross-community bridge._
- **Why does `QueryEngine` connect `Filters` to `indexer.py`, `html_exporter.py`, `RawLogTab`, `BasePanel`, `LargeResultAnalyzer`, `export_single`, `query_engine.py`, `MainWindow`, `sql_perf.py`, `ServiceCallAnalyzer`, `report_bundle.py`, `main_window.py`, `ErrorStatsAnalyzer`, `TimeSeriesAnalyzer`, `ServiceStatsAnalyzer`?**
  _High betweenness centrality (0.159) - this node is a cross-community bridge._
- **Why does `HyFrameworkAnalyzers` connect `HyFrameworkAnalyzers` to `FrameworkErrorTab`, `html_exporter.py`, `export_error_excel`, `query_engine.py`, `FrameworkErrorAnalyzer`, `StatsCards`, `ServiceCallAnalyzer`, `DetailTableView`, `FilterBar`?**
  _High betweenness centrality (0.060) - this node is a cross-community bridge._
- **Are the 3 inferred relationships involving `MainWindow` (e.g. with `AnalyzeWorker` and `FilePanel`) actually correct?**
  _`MainWindow` has 3 INFERRED edges - model-reasoned connections that need verification._
- **What connects `build.sh script`, `graphify`, `功能特性` to the rest of the system?**
  _32 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `indexer.py` be split into smaller, more focused modules?**
  _Cohesion score 0.0649895178197065 - nodes in this community are weakly interconnected._
- **Should `html_exporter.py` be split into smaller, more focused modules?**
  _Cohesion score 0.10256410256410256 - nodes in this community are weakly interconnected._