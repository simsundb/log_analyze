"""帮助手册对话框：内嵌的使用说明，可滚动浏览。

通过 QTextBrowser 渲染 HTML 手册内容，支持键盘导航、查找、打印。
"""
from __future__ import annotations

from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import (
    QDialog,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
)

HELP_HTML = """<html><body style="font-family: -apple-system, 'PingFang SC', 'Microsoft YaHei', sans-serif; color:#222;">
<h1 style="color:#2b3a55; border-bottom:2px solid #4c72b0; padding-bottom:6px;">资源管控中心 - 日志分析工具 使用手册</h1>
<p style="color:#666;">版本 V1.0 · 作者：SunZH</p>

<h2>一、功能概述</h2>
<p>本工具用于分析 HyCommon 格式的日志文件，支持多文件并行解析、多维度统计分析、以及 HTML 报告导出。可处理 GB 级大文件。</p>

<h2>二、快速开始</h2>
<ol>
  <li><b>选择日志类型</b>：左侧顶部下拉框选择日志格式（当前支持 HyCommon）。</li>
  <li><b>添加文件</b>：点击「添加文件」选择日志（支持多选，可一次选多个文件并行分析）。</li>
  <li><b>选择分析维度</b>：勾选需要分析的维度（概览 / SQL性能 / 接口统计 / 错误分析 / 大结果集，默认全选）。</li>
  <li><b>开始分析</b>：点击「开始分析」，后台并行解析并建立索引，带进度条，可中途取消。</li>
  <li><b>查看报告</b>：分析完成后，左侧文件列表<b>点击哪个文件，右侧就显示哪个文件的独立分析报告</b>。</li>
</ol>

<h2>三、界面说明</h2>
<h3>左侧面板</h3>
<ul>
  <li><b>日志类型</b>：日志格式选择。</li>
  <li><b>日志文件</b>：已添加的文件列表，多选后并行分析；点击文件切换右侧报告。</li>
  <li><b>分析维度</b>：勾选要显示的分析 Tab。</li>
  <li><b>开始分析 / 导出按钮</b>：启动分析、导出报告。</li>
</ul>
<h3>分析 Tab</h3>
<ul>
  <li><b>原始日志</b>：虚拟滚动浏览全部日志，支持关键词 / 级别 / 类型 / 时间范围筛选。</li>
  <li><b>分析概览</b>：总记录数、文件数、错误数、时间范围、级别与类型分布、请求量时序。</li>
  <li><b>SQL 性能</b>：慢 SQL Top、耗时分布直方图、P50/P90/P95/P99 百分位、逐条 SQL 明细；<b>双击慢 SQL 行</b>可查看带参数 SQL。</li>
  <li><b>接口统计</b>：按接口 URL 聚合调用次数 / 平均耗时 / 最大耗时，双击接口查看其 SQL 明细。</li>
  <li><b>错误分析</b>：错误类型分布、错误分组（含堆栈行数），双击查看完整堆栈。</li>
  <li><b>大结果集</b>：返回行数超过阈值的查询列表。</li>
</ul>

<h2>四、长内容查看</h2>
<ul>
  <li><b>悬停</b>：鼠标悬停单元格显示该格完整内容（tooltip）。</li>
  <li><b>双击</b>：双击明细表格任意行，弹出详情对话框，完整展示该行所有列（可滚动、可复制）；慢 SQL 行弹出专属对话框，多一个「带参数 SQL」Tab（参数回填后的完整 SQL）。明细对话框已做长文本防撑爆处理——文本再长也不会把窗口横向拉伸。</li>
  <li><b>拖拽列宽</b>：明细表列头可拖动调整宽度。</li>
</ul>

<h2>五、导出报告</h2>
<ul>
  <li><b>导出当前文件报告</b>：把当前文件的完整分析报告（HTML 含图表）打包为独立 .zip。</li>
  <li><b>导出所有文件报告</b>：两层压缩包——外层 .zip 内含每个文件一个独立 .zip。</li>
  <li>报告中<b>前 10 条慢 SQL 展示完整 SQL 语句</b>（可滚动、可复制），其余截断。</li>
  <li>参数 / 带参数 SQL 等长文本以<b>限高滚动块</b>展示（内部滚动条），文本再长也不会无限拉伸报告。</li>
  <li>报告条目数<b>特别多时每类只保留 Top 10</b>（≥ 20 万条），正常数据保留 Top 50，保证报告体积可控。</li>
</ul>

<h2>六、常见问题</h2>
<h3>Q1：日志文件很大（几个 GB），会不会卡死？</h3>
<p>不会。工具采用流式解析 + SQLite 索引，解析在后台并行执行，界面不阻塞。100MB 文件解析约 6~15 秒。</p>
<h3>Q2：为什么切换文件后报告变化了？</h3>
<p>这是"一文件一报告"设计——多选文件分析，但每个文件的报告独立。点击左侧文件即查看该文件的独立分析。</p>
<h3>Q3：导出报告打不开？</h3>
<p>导出的是 .zip 压缩包，需先解压，里面的 .html 用浏览器打开（Chrome / Edge / Safari 均可）。</p>
<h3>Q4：为什么有些明细内容被截断？</h3>
<p>列宽有限导致显示截断，但悬停可看 tooltip，双击可看完整内容。</p>

<h2>七、快捷键</h2>
<table border="1" cellspacing="0" cellpadding="6" style="border-collapse:collapse;">
<tr><th>操作</th><th>快捷键</th></tr>
<tr><td>打开本手册</td><td>F1</td></tr>
</table>

<p style="color:#999; margin-top:16px;">© 2026 SunZH · 资源管控中心</p>
</body></html>"""


class HelpDialog(QDialog):
    """内嵌帮助手册对话框。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("使用手册 - 日志分析工具")
        self.resize(760, 640)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)

        title = QLabel("使用手册")
        title.setStyleSheet("font-size:16px; font-weight:600; color:#2b3a55;")
        lay.addWidget(title)

        self._browser = QTextBrowser()
        self._browser.setOpenExternalLinks(True)
        self._browser.setHtml(HELP_HTML)
        self._browser.document().setDefaultStyleSheet(
            "h2{color:#2b3a55; border-left:4px solid #4c72b0; padding-left:8px; margin-top:18px;}"
        )
        lay.addWidget(self._browser, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_close = QPushButton("关闭")
        btn_close.clicked.connect(self.accept)
        btn_close.setMinimumWidth(80)
        btn_row.addWidget(btn_close)
        lay.addLayout(btn_row)
