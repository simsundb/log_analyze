"""浓缩的 HyFramework 错误块模型。

解析期把一条 ERROR 时间戳行及其下的所有堆栈续行压缩成一条
:class:`FrameworkErrorBlock`:

  * 只保留公司包(com.haiyisoft / com.csg)的堆栈帧、全部 Caused by 链、
    错误头本身;框架帧(Spring/Tomcat/JDK/cvicse/过滤器链/AOP)全部丢弃;
  * 解析期即完成归一化(root_cause_kind / trigger_sql_norm / url_norm)
    与分类(db_err_type / db_table),分析层只需 GROUP BY;
  * indexer 检测 ``__block_marker__`` 走浓缩块写入路径(一块一条记录 +
    公司帧逐行拆到 frames 表),不再逐行入库。

`frames` 按在堆栈中出现的顺序排列(顶层异常帧在前,Caused by 的帧在后),
最后一条公司帧通常离根因最近。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class FrameworkFrame:
    """一条公司堆栈帧。"""

    cls: str = ""        # 完整类名, 如 com.haiyisoft.cloud.core.crypto.symmetric.AESUtil
    method: str = ""     # 方法名
    file: str = ""       # 日志里打印的文件名(通常为 .java 基名)
    line: int = 0        # 行号, 缺失为 0

    def display(self) -> str:
        """人可读的单帧: ``PersonSelectController.retrieve(PersonSelectController.java:43)``"""
        short = self.cls.split(".")[-1]
        loc = f"{self.file}:{self.line}" if self.line else self.file
        return f"{short}.{self.method}({loc})"


@dataclass
class FrameworkErrorBlock:
    """一条浓缩的错误块。所有字段在解析期填好,写入即查询。"""

    __block_marker__ = True  #: indexer 用它识别浓缩块对象

    line_no: int = 0                  # 错误头在原文件中的行号
    timestamp: Optional[datetime] = None
    timestamp_raw: str = ""
    ts_epoch: Optional[int] = None
    thread: str = ""
    kind: str = ""                    # req_error / res_error / json_error / error
    error_head: str = ""              # 清洗后的错误头消息(可读)
    head_raw: str = ""                # 原始时间戳行
    url_raw: str = ""                 # 接口 URL/路径(原文)
    url_norm: str = ""                # 归一化接口路径(参数段→{id})
    service: str = ""                 # 被调服务名(URL 首段, 解析期填)
    deployment: str = ""              # 部署名(日志文件名 _ 前缀, indexer 填)
    exc_chain: str = ""               # 异常链: RuntimeException → NumberFormatException
    root_cause_raw: str = ""          # 可读根因(最深层 Caused by, 已清洗)
    root_cause_kind: str = ""         # 归一化根因(用于「错误种类」分组)
    trigger_sql_raw: str = ""         # 触发 SQL(原文, 最长 2000)
    trigger_sql_norm: str = ""        # 归一化 SQL(参数→?, 用于「按SQL聚合」)
    entry_point: str = ""             # 公司帧栈顶: Class.method(File:line)
    db_err_type: str = ""             # 数据库错误性质(权限不足/表不存在/...)
    db_table: str = ""                # 数据库错误涉及的 relation/table
    caused_by: list = field(default_factory=list)   # 各层 Caused by 正文(清洗后)
    frames: list = field(default_factory=list)      # list[FrameworkFrame], 文件顺序
    frame_count: int = 0
    #: 顶层异常栈的公司帧数(帧列表里前 top_frame_count 条属于顶层异常栈,
    #: 其后属于各层 Caused by)。展示「入口→根因」链时: 顶层栈帧反序 +
    #: Caused by 帧正序, 末帧即离根因最近的帧。
    top_frame_count: int = 0

    def display_chain(self) -> list:
        """返回「入口 → 根因」顺序的公司调用链(用于详情展示)。"""
        top = self.frames[: self.top_frame_count]
        caused = self.frames[self.top_frame_count:]
        return list(reversed(top)) + list(caused)
