# 日志分析工具

基于 Python + PySide6 的日志分析桌面工具，专为解析 HyCommon / HyFramework 格式日志（约 5GB / 152 个文件）设计。支持多日志类型扩展、GB 级大文件流式处理、多维度分析及 HTML / Excel 报告导出。

> 当前进度：**Phase 4 已完成**（HyFramework 错误解析重设计为「浓缩错误块模型」+ 错误种类/接口/SQL/数据库/Java文件 多维度聚合 + 公司调用链 + 错误分析 HTML/Excel 报告导出）。Phase 4 索引缓存待做。

---

## 功能特性

- 📂 **多格式扩展**：插件化解析器注册，新增日志类型只需实现 Parser + Panel，主框架零改动（内置 HyCommon / HyFramework 两种）
- 🚀 **高性能处理**：多进程并行解析（多文件加速 ~1.7x）+ SQLite 索引，支持 GB 级文件；全选海量文件时按**批次队列**逐个批次解析合并，磁盘/内存有界
- 📊 **多维度分析**：概览 / SQL 性能 / 接口统计 / 错误分析 / 大结果集（每个维度含汇总卡片 + 明细表格 + 图表，支持阈值过滤）
- 🔎 **SQL 返回行数**：同一 SQL 不同参数多次执行、返回行数不同——排行按归一化 SQL 显示**单次最大/平均行数** + **最大行数对应参数**，快速定位把结果集拉爆的那组入参
- 🧩 **错误块解析**：两个时间戳之间的一段错误整体解析，解析期提取异常类型 / `Caused by:` 链 / 根因 / 触发 SQL；统计直接按根因聚合（不扫堆栈），参数警告 / 远程调用噪音解析期丢弃
- 🎯 **浓缩错误块模型（HyFramework）**：解析期先过滤（只留公司包 com.haiyisoft/com.csg 帧 + Caused by + 触发 SQL，框架噪音 ~90% 丢弃），一块一条浓缩记录；错误种类归一化（异常链 + 归一化根因），支持接口 / SQL / 数据库错误 / Java 文件 多维度聚合，每类下钻看「入口→根因」公司调用链——直接产出可发给开发的错误清单
- 📈 **可视化图表**：Matplotlib 嵌入式图表，类别超 10 自动聚合为「其他」，统一美观配色
- 💾 **报告导出**：单文件直接导出 HTML 报告；错误分析页可导出 HTML / Excel（文件名取部署名，日志文件名 `_` 前缀）；导出全部为一个压缩包内含各文件 HTML
- 🔍 **原始日志浏览**：虚拟滚动表格，100 万行仅缓存 5 个数据块，内存有界
- ⚡ **后台线程解析**：解析不阻塞 UI，支持中途取消
- 📁 **一文件一报告**：多选文件并行分析，点击左侧文件查看其独立分析报告
- 📖 **内嵌使用手册**：菜单「帮助 → 使用手册」（F1 快捷键）打开完整使用说明；「帮助 → 关于」查看版本与作者
- 🖥️ **窗口居中**：启动时窗口在屏幕可用区域居中显示，窗口过大时自动收缩到可视范围
- 🎨 **应用图标**：打包时嵌入 `app_icon.icns/.ico`，运行时 `setWindowIcon` 生效——macOS 程序坞 / Windows 任务栏显示图标而非空白
- 🔤 **编码自动识别**：多点采样检测 UTF-8 / GBK——GBK 中文（Windows 服务器常见）即使只出现在文件后部也能正确识别，避免读取乱码

---

## 安装与运行

```bash
# 使用项目自带虚拟环境（Python 3.12.10）
source venv/bin/activate

# 安装依赖
pip install -r requirements.txt

# 启动
python main.py
```

### 依赖

```
PySide6>=6.5.0
openpyxl>=3.1.0
matplotlib>=3.7.0
pyinstaller>=6.0   # 仅打包需要
```

---

## 打包与分发

用 **PyInstaller** 把整个应用（含 Python 运行时 + PySide6 + matplotlib）打包成独立可执行文件，**对方无需安装任何软件**。

### 产物与对方使用

| 平台 | 打包产物 | 对方操作 | 对方需预装 |
|------|---------|---------|-----------|
| **macOS** | `dist/log_analyze.dmg`（或 `日志分析工具.app`） | 双击打开 | **无** |
| **Windows** | `dist/日志分析工具/日志分析工具.exe` | 双击运行 | **无** |

> ⚠️ **交叉打包不支持**：macOS 包只能在 Mac 上打，Windows 包只能在 Windows 上打（或用 CI 分别构建）。

### 打包步骤

```bash
# macOS
./build.sh                       # 产物: dist/LogAnalyzer.app

# Windows（cmd 或 PowerShell）
build.bat                        # 产物: dist\LogAnalyzer\LogAnalyzer.exe

# 或手动
pyinstaller --clean --noconfirm log_analyze.spec
```

> **PySide6 6.11 已知问题**：打包后可能因 `shibokensupport` 签名检查在冻结环境崩溃（`inspect.getsource` 失败）。已在 `log_analyze.spec` 通过 runtime hook（`rthook_fix_pyside6_signature.py`）修复，无需手动处理。

### 构建输出中可忽略的警告

PyInstaller 构建过程中出现以下信息**均属正常，无需处理，不影响打包产物**：

| 输出信息 | 原因 | 是否需要处理 |
|---------|------|-------------|
| `Failed to collect submodules for 'PySide6.scripts.deploy_lib' ... ModuleNotFoundError: No module named 'project_lib'` | PySide6 自带的**部署脚本**子模块，运行时用不到；本机缺 `project_lib` 是其工具链自身依赖 | 忽略 |
| `Failed to collect submodules for 'matplotlib.tests' ... baseline image directory does not exist` | matplotlib 的**测试模块**需源码包测试数据，pip wheel 不带；应用不会用到测试数据 | 忽略 |
| `Module search paths (PYTHONPATH): [...]` | 只是 PyInstaller 打印的**调试信息**，列出 Python 搜索路径（含项目根目录），不是错误 | 忽略 |

**真正的检查点应在构建结束后**：运行 `dist\LogAnalyzer\LogAnalyzer.exe`（或 macOS 的 `.app`），确认界面能正常打开、无崩溃。若运行时才出现 `shibokensupport` / 签名相关报错，再回到 `log_analyze.spec` 排查。

### 分发注意事项

**macOS：**
- 首次打开若提示"无法验证开发者"，**右键 → 打开**（或 `xattr -cr 日志分析工具.app` 去除隔离标记）
- 如需消除 Gatekeeper 提示，需用 Apple 开发者证书签名（`codesign`），或公证（notarization）

**Windows：**
- 首次运行 SmartScreen 可能提示"未知发布者"：点 **更多信息 → 仍要运行**
- 如需消除提示，需代码签名证书（如 DigiCert）签名

### 打包体积说明
- 产物约 690MB（PySide6 + matplotlib 完整运行库），属正常范围
- 可通过 UPX 压缩部分库减小体积（spec 已启用 upx）

### 开发期快速分发（给同事调试）
如果对方有 Python 环境，也可直接发源码 + `requirements.txt`：
```bash
pip install -r requirements.txt
python main.py
```

---

## 使用说明

1. **选择日志类型**：左侧顶部下拉框（当前支持 `HyCommon` 和 `HyFramework`）
2. **添加文件**：点击「添加文件」选择，支持**多选**；「全选」按钮一键选中左侧所有文件并行分析
3. **开始分析**：点击「开始分析」，**多进程并行解析**所选文件（多文件加速约 1.7x），后台执行带进度条
4. **一文件一报告**：文件列表可多选，但**点击哪个文件，右侧就显示哪个文件的独立分析报告**
5. **选择分析维度**：左侧「分析维度」勾选需要分析的维度（默认全选，可单独勾选），切换即时生效
6. **浏览日志**：在「原始日志」Tab 中浏览，支持关键词 / 级别 / 类型 / 日期范围筛选，限定在当前文件
7. **查看分析**：切换分析 Tab 查看各维度的汇总卡片、明细表格和图表：

   **HyCommon 日志**（SQL 数据库调用为主）：
   - **分析概览**：总记录数、级别分布、消息类型分布、每小时请求量
   - **SQL 性能**：慢 SQL Top20（可设最低耗时过滤；同一 SQL 被不同参数执行多次、返回行数不同，排行显示**单次最大/平均返回行数**及**最大行数对应参数**，而非易混淆的累加和；**双击慢 SQL 行**弹出明细对话框，含「SQL 语句」/「带参数 SQL」/「汇总」三 Tab——「带参数 SQL」把具体参数回填进 `?` 占位符生成完整 SQL）、耗时分布直方图、P50/P90/P95/P99 百分位、逐条 SQL 明细（按 SQL+参数去重）
   - **接口统计**：热点接口、最慢接口（可设最小调用次数过滤）、双击接口查看其 SQL 明细
   - **错误分析**：错误类型分布、错误分组（前 20 条）、双击查看完整堆栈（错误按块解析，根因/触发 SQL 在解析期提取）
   - **大结果集**：超过阈值的大结果集查询列表（可设最低行数过滤）
   - **文件大小**：状态栏显示当前文件大小（KB/MB）与记录数，HyCommon/HyFramework 通用

   **HyFramework 日志**（框架/服务间调用为主，解析期为「浓缩错误块模型」）：
   - **分析概览**：错误总数 / 涉及部署 / 涉及 Java 文件 / 数据库错误 / 时间范围 + 错误种类分布、数据库错误分布、错误时序
   - **错误分析**（错误种类 / 接口 / SQL / 数据库 / Java文件 五维度）：错误种类页点一行 → 该类**只保留最近一条代表样例**（时间/部署/接口/根因 + 「入口→根因」公司调用链 + 触发 SQL + Caused by 链）；页面右上角「导出HTML报告 / 导出Excel报告」（文件名取部署名，方便直接发开发）
   - **导出**：错误分析页 HTML / Excel（部署名前缀命名）；「导出菜单」支持当前文件 HTML / Excel / 全部压缩包

   **通用**：
   - **长内容查看**：明细表格中悬停单元格显示完整内容（tooltip）；双击任意行弹出详情对话框——短字段紧凑网格展示、长内容（SQL/错误/堆栈）独占 Tab 占满窗口，可滚动、可复制。**慢 SQL 排行**双击为专属对话框，多一个「带参数 SQL」Tab（参数回填后的完整 SQL）。明细对话框均做了**长文本防撑爆**处理：所有标签自动换行、长文本放进可滚动文本框、窗口最大尺寸钳制到屏幕可用区，文本再长也不横向拉伸成超宽窗口
   - **报告标题**：窗口标题与导出报告均标注「资源管控中心-日志分析工具V1.0 · 作者：SunZH」
   - **慢 SQL 完整内容**：导出报告中慢 SQL 采用 **AWR 风格卡片布局**——每条慢 SQL 一个卡片：头部紧凑指标（最大/平均耗时、调用次数、最大/平均行数），正文按「SQL 语句 → 带参数 SQL → 最大行数参数」三段堆叠，每段限高可滚动；前 10 条展示完整 SQL（可复制），其余截断
8. **导出报告**：
   - **导出当前文件报告**：直接把当前文件的完整分析报告（HTML 含图表）保存为 `.html` 文件（文件名取部署名）
   - **导出当前文件 Excel**：当前文件错误分析导出多 sheet Excel（错误种类/接口/SQL/数据库/Java文件 + 错误明细 + 公司调用链）
   - **错误分析页导出**：错误种类页右上角「导出HTML报告 / 导出Excel报告」，按当前分析范围（选中文件或全部）导出，文件名取部署名
   - **导出所有文件报告**：生成一个 `.zip`，内含每个文件的 `.html` 报告
   - **长文本限高滚动**：报告里参数 / 带参数 SQL / 调用链等长文本以**限高滚动块**展示（内部滚动条），文本再长也不会无限拉伸报告
   - **大数据量自动精简**：报告条目数 ≥ 20 万时每类只保留 Top 10（正常数据保留 Top 50），保证报告体积可控、打开流畅

---

## 架构设计

### 分层结构

```
┌─────────────────────────────────────────────┐
│                  UI Layer                    │
│  MainWindow → PanelManager → AnalysisPanels  │
├─────────────────────────────────────────────┤
│               Analysis Layer                 │
│  Analyzers (per log type, per dimension)     │
├─────────────────────────────────────────────┤
│                Model Layer                   │
│  LogEntry (base) → HyCommonEntry, ...       │
├─────────────────────────────────────────────┤
│               Storage Layer                  │
│  SQLite Indexer + QueryEngine               │
├─────────────────────────────────────────────┤
│               Parser Layer                   │
│  BaseParser → HyCommonParser, ...           │
│  ParserRegistry (auto-discovery)            │
└─────────────────────────────────────────────┘
```

### 项目目录结构

```
log_analyze/
├── main.py                     # 入口
├── requirements.txt
├── applog/                     # 程序运行日志（log_analyze.log）
├── hycommon/                   # 原始日志（152 个文件，约 5GB）
└── src/
    ├── app.py                  # QApplication + 全局样式
    ├── models/
    │   ├── log_entry.py        # 基类: line_no, timestamp, level, thread...
    │   ├── hycommon_entry.py   # +sql, latency, row_count, api_url...
    │   ├── hyframework_entry.py # (旧行模型, 已由浓缩错误块替代, 保留兼容)
    │   └── framework_block.py  # 浓缩错误块模型 (FrameworkErrorBlock/FrameworkFrame)
    ├── parsers/
    │   ├── base_parser.py      # 抽象接口 (can_parse / parse_line / flush / reset)
    │   ├── parser_registry.py  # 自动发现注册
    │   ├── hycommon_parser.py  # HyCommon 解析器（错误块 + DBCall）
    │   └── hyframework_parser.py # HyFramework 解析器（浓缩错误块: 过滤/归一化/分类）
    ├── utils/
    │   ├── exc_chain.py        # 错误块/Caused by 链/根因/触发SQL 共享工具
    │   ├── normalize.py        # 归一化: 字面量/SQL/URL/异常链/DB错误分类
    │   └── timeparse.py        # 快速时间戳解析
    ├── storage/
    │   ├── indexer.py          # 并行索引到 SQLite (多进程/临时库合并/WAL/浓缩块写入)
    │   └── query_engine.py     # 全部查询封装 + Filters
    ├── ui/
    │   ├── main_window.py      # 主窗口 (菜单/布局/分析管线/导出)
    │   ├── file_panel.py       # 左侧: 类型选择 + 文件列表 + 维度 + 导出按钮
    │   ├── panel_manager.py    # 面板生命周期管理
    │   ├── analyze_worker.py   # 后台解析线程
    │   ├── common/
    │   │   ├── log_table_view.py   # 虚拟滚动表格 (分块加载)
    │   │   ├── raw_log_tab.py      # 通用原始日志 Tab
    │   │   ├── search_bar.py       # 筛选组件
    │   │   ├── chart_widget.py     # Matplotlib 图表 (类别上限/美观)
    │   │   ├── stats_cards.py      # 统计卡片
    │   │   └── progress_dialog.py  # 进度对话框
    │   └── panels/
    │       ├── base_panel.py       # 抽象面板基类
    │       ├── panel_registry.py   # 面板注册表
    │       ├── hycommon/           # HyCommon 分析面板
    │       └── hyframework/        # HyFramework 分析面板（概览 + 错误分析五维度 + 导出）
    ├── analysis/
    │   ├── hycommon/           # 分析器 (sql_perf, error_stats, service_stats, time_series, large_result)
    │   └── hyframework/        # 分析器 (framework_error 浓缩块: 种类/接口/SQL/数据库/Java文件)
    └── export/                 # HTML 报告 + Excel 导出 + 压缩包 (单文件/全部/错误汇总两级)
```

---

## 性能设计

| 策略 | 实现 |
|------|------|
| **并行解析** | `ProcessPoolExecutor` 多进程解析每个文件到独立临时库，再合并；多文件加速约 1.7x。worker 进程经 `__main__` 守卫跳过 GUI 栈导入，多文件并行不爆内存 |
| **分批队列** | 全选海量文件时不一次性解析：切块计划按 `max_tasks_per_batch`（默认 worker 数 ×4）分批，一批解析→合并→WAL checkpoint→清理临时库，再做下一批；索引全部批次结束后统一建一次。磁盘/临时库/WAL 峰值始终有界，任意多文件都只吃一批的资源 |
| **SQLite 索引** | `WAL` 模式 + `synchronous=OFF` + 每 1 万行批量提交；ts/level/kind/error_id 建索引 |
| **查询下推** | 筛选、聚合全部在 SQL 完成，Python 层不遍历 |
| **虚拟滚动** | `QTableView` + 自定义模型，每 500 行一个块按需从 DB 拉取，内存有界 |
| **错误块解析** | 两时间戳间的一段错误整体归组（块缓冲 + `flush`）；异常类型/根因/触发 SQL 在解析期提取成列，统计 GROUP BY 直查列，不重读堆栈 |
| **浓缩错误块过滤** | HyFramework 解析期只保留公司包帧/Caused by/触发 SQL，框架噪音与 WARN/INFO/DEBUG 整行丢弃（实测 15 万行 → ~1000 错误块，过滤 ~99%）；一块一条记录 + 公司帧拆表，聚合零扫堆栈 |
| **大文件切块** | 大文件按块切分并行解析，延迟建索引 + 快速时间戳解析；浓缩块模式整文件解析不切块（避免错误块跨 chunk 断帧） |
| **错误分组** | 堆栈行继承所属错误块头部的时间戳与 `error_id`，一次 JOIN 取整段堆栈 |
| **每文件独立报告** | 多文件索引到同一库，通过 `Filters.file_ids` 限定各文件报告范围 |

### 实测数据（macOS / 2×100MB 文件 / 200 万行）

- 串行解析：2,016,951 条，24.9s；**并行（2 进程）14.3s，提速 1.69x**
- 查询：全部分析查询 <100ms；深分页（offset 100 万）44ms；关键词搜索 ~211ms
- UI：100 万行虚拟表格仅缓存 5 个数据块

### 图表设计

- 类别超 **10 个**自动聚合为「其他」，避免拥挤
- 长标签自动截断（最多 14 字符），饼图用侧边图例代替重叠文字
- 统一的色盲友好配色 + 轻量网格线，空数据安全兜底

---

## 扩展机制：新增日志类型（3 步）

```python
# 1. 定义 Entry（src/models/）
@dataclass
class NewLogEntry(LogEntry):
    extra_field: str = ""

    def extend_row(self) -> dict:  # 可选：结构化字段进扩展表
        return {...}

# 2. 实现 Parser（src/parsers/），自动注册
@ParserRegistry.register
class NewLogParser(BaseParser):
    display_name = "NewLog"
    file_patterns = ("*.log",)
    extend_table = "newlog"
    extend_columns = (("extra_field", "TEXT"),)

    def can_parse(self, first_line: str) -> bool: ...
    def parse_line(self, line: str, line_no: int) -> Optional[NewLogEntry]: ...

# 3. 实现 Panel（src/ui/panels/newlog/），注册到面板注册表
@register_panel("NewLog")
class NewLogPanel(BasePanel):
    def build_ui(self): ...   # 组装原始日志 Tab + 分析 Tab
```

主界面下拉框自动出现新类型，无需改动框架代码。

---

## HyCommon 日志格式参考

```
2026-08-06 11:32:04.944 [http-nio-8280-exec-1] WARN  hy.common - <消息体>
```

消息体三种模式：

1. **`#M:DBCall#`**（结构化 SQL 调用，约 90%）
   `sql:... 耗时:.., 参数:.., 数据量:.., 调用函数:.., 接口traceId:.., 接口URL:.. #M:END#`

2. **大结果集警告**
   `查询语句：... 返回的记录数过大,超过<N>！ 查询参数为：... 查询共耗时：<n>毫秒`

3. **ERROR + Java 堆栈**（多行，按**错误块**解析：时间戳行 + 后续无时间戳续行整段归为一个错误，捕获 `Caused by:` 链 / 根因 / 触发 SQL，`at ...` 帧仅留明细查看）

---

## HyFramework 日志格式参考

```
2026-08-06 11:12:55.428 [http-nio-8280-exec-3] WARN  hy.framework - <消息体>
```

消息体分类（错误统一按**错误块**解析：时间戳行 + 后续无时间戳续行整段归为一个错误，解析期提取异常类型 / `Caused by:` 链 / 根因 / 触发 SQL）：

1. **请求出错**（ERROR）
   `请求[/mk-ams-sv/wtcl/ywcl/queryRelaWo]出错，errCode=-1，errMsg=Cannot invoke ...`

2. **资源请求出错**（ERROR）
   `资源请求【http://...】出错，错误详情：DropController.getDropFromDB`

3. **结构化 JSON 错误**（ERROR，单行 JSON）
   含 `serviceUrl` / `errMsg` / `errStack` / `chainId` / `requestParam` 等字段，后跟完整堆栈

4. **普通 ERROR + Java 堆栈**（多行）
   `... ERROR hy.framework - <异常摘要>` 后跟 `Caused by:` 链与 `at ...` 堆栈帧

5. **已丢弃的框架噪音**（解析期跳过，不再建索引）
   - 应用参数未配置警告（高频）：`没有配置指定的应用参数：showServerName，将使用默认的配置`
   - 远程服务调用（DEBUG）：`调用远程服务:,服务应用:gbc-cssc-appealprocess-service,服务耗时:12698ms`

---

## 实施阶段

- [x] **Phase 1: 基础框架**
  - [x] 项目骨架 + requirements.txt
  - [x] BaseParser + ParserRegistry + HyCommonParser
  - [x] SQLite 流式索引层 + QueryEngine
  - [x] 主窗口框架 + 文件加载 + 后台解析线程
  - [x] 原始日志查看 Tab（虚拟滚动 + 搜索筛选）
  - [x] 小 / 中 / 大文件性能验证
- [x] **Phase 2: HyCommon 分析面板**
  - [x] 分析器层（sql_perf / error_stats / service_stats / time_series / large_result）
  - [x] 分析概览 Tab（级别分布、类型分布、时序曲线）
  - [x] SQL 性能 Tab（慢 SQL TopN、耗时直方图、百分位）
  - [x] 接口统计 Tab（URL 聚合、热点接口、单接口明细）
  - [x] 错误分析 Tab（错误分类、分组、完整堆栈查看）
  - [x] 大结果集 Tab
- [x] **Phase 2.5: 并行分析 + 一文件一报告**
  - [x] 多进程并行解析（多文件加速 ~1.7x）
  - [x] 每文件独立分析报告（点击文件切换）
  - [x] 分析维度可勾选（默认全选）
  - [x] 图表优化（类别上限 10、长标签截断、统一配色）
- [x] **Phase 3: 导出**
  - [x] HTML 报告导出（内嵌图表）
  - [x] 单文件报告独立压缩包
  - [x] 导出全部：两层压缩包（外层含每文件独立压缩包）
- [x] **Phase 3.5: 错误块解析 + 解析性能优化**
  - [x] 错误块模型：两时间戳间为一段错误（块缓冲 + `flush`，避免重复建行）
  - [x] 解析期提取 异常类型 / `Caused by:` 链 / 根因 / 触发 SQL 列（统计不扫堆栈）
  - [x] 框架噪音丢弃：参数警告 / 远程调用 不再建索引（约 85 万行）
  - [x] 错误明细按根因去重；移除配置警告 Tab；服务调用 Tab 因噪音丢弃恒空
  - [x] 大文件切块并行 + 延迟建索引 + 快速时间戳解析
  - [x] 海量文件分批队列解析（切块计划分批解析→合并→checkpoint→清理，索引最后统一建）
  - [x] 窗口展示量上限（原始日志默认 ERROR-only，其余窗口最多 100 条）
  - [x] 修复多文件并行 OOM：GUI 栈仅在主进程导入（`main.py` `__main__` 守卫），worker 进程只加载轻量解析/索引模块
- [x] **Phase 3.6: 明细增强 + 打包美化**
  - [x] 慢 SQL 双击专属明细对话框：新增「带参数 SQL」Tab（把日志记录的具体参数逐个回填进 `?` 占位符生成完整 SQL）
  - [x] 明细对话框长文本防撑爆：所有标签自动换行 + 长文本放可滚动文本框 + 窗口最大尺寸钳制屏幕，文本再长不横向拉伸
  - [x] 慢 SQL 排行节标题标注「双击查看明细/带参数 SQL」提示
  - [x] HTML 报告长文本限高滚动 + **AWR 风格卡片布局**（每条慢 SQL 一卡片：头部指标 + SQL/带参数 SQL/参数三段滚动块，修复原样式表花括号转义导致整页无样式的 bug）
  - [x] HTML 报告大数据量自动精简（条目数 ≥ 20 万每类仅 Top 10，正常 Top 50）
  - [x] 应用图标（macOS .icns / Windows .ico 打包 + 运行时 setWindowIcon，程序坞/任务栏显示图标）
- [ ] **Phase 4: 完善**
  - [ ] Excel 导出（多 sheet）
  - [ ] 索引缓存（同一文件二次打开秒加载）

---

## 验证方式

- 小文件（564B）验证解析正确性
- 中等文件（3.5MB）验证分析功能
- 大文件（~104MB）验证流式加载和内存占用
- 多文件测试跨文件聚合分析
- 导出 HTML / Excel 验证格式正确

---

## 说明

- 索引文件默认生成在系统临时目录（`logidx_*.db`），应用退出时清理
- `hycommon/` 目录为原始日志样本，不属于源码
