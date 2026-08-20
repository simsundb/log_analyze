"""归一化/过滤助手 —— 浓缩 HyFramework 错误块。

解析期把一个错误块(一条 ERROR 时间戳行 + 其堆栈)压缩成一条浓缩记录时,
需要:
  * 只保留公司包(com.haiyisoft / com.csg)的堆栈帧与异常类;
  * 丢弃公司基础设施子包(过滤器链/AOP切面/持久层骨架)与动态代理;
  * 把每次出现不同的字面量(数字/引号字符串/UUID/表名)归一化,让
    「只差一个字面量」的错误归为一类,便于聚合出错误种类。
"""
from __future__ import annotations

import re

from .exc_chain import clean_noise

#: 公司业务包前缀 —— 只保留这些包下的堆栈帧/异常类
COMPANY_PREFIXES = ("com.haiyisoft.", "com.csg.")

#: 公司包内仍需丢弃的基础设施/框架子包(每个请求的堆栈里都出现,对定位
#: 业务问题无意义,还会污染按文件统计的错误次数)。
FRAME_NOISE_PREFIXES = (
    "com.haiyisoft.cloud.web.filter.",  # 过滤器链
    "com.haiyisoft.cloud.filter.",      # 过滤器链
    "com.haiyisoft.cloud.persist.",     # 持久层/AOP切面(DataSourceAspect 等)
)

#: 单帧: at com.xxx.Cls.method(File.java:123)
_FRAME_RE = re.compile(r"^\s*at\s+(?P<path>[^\s(]+)\((?P<loc>[^)]*)\)$")

#: 异常类行首: Class: message
_EXC_CLASS_RE = re.compile(r"^\s*([\w.$]+)\s*:")

# ----------------------------------------------------------------------
# 帧解析与过滤

def parse_frame(line: str) -> dict | None:
    """Parse ``at <cls>.<method>(<file>[:<line>])`` into a frame dict.

    Returns ``None`` for non-frame lines or paths without a class/method.
    ``<file>`` is whatever the log printed (usually the .java basename);
    ``<line>`` defaults to 0 when absent or non-numeric.
    """
    m = _FRAME_RE.match(line)
    if not m:
        return None
    path, loc = m.group("path"), m.group("loc")
    if "." not in path or path.endswith("."):
        return None
    cls, method = path.rsplit(".", 1)
    fname, fno = loc, 0
    if ":" in loc:
        fname, _, no = loc.rpartition(":")
        try:
            fno = int(no)
        except ValueError:
            fno = 0
    return {"cls": cls, "method": method, "file": fname, "line": fno}


def is_company_frame(cls: str) -> bool:
    """True 表示堆栈帧属于公司业务包(需保留)。"""
    return cls.startswith(COMPANY_PREFIXES)


def is_noise_frame(cls: str) -> bool:
    """True 表示是公司包内的基础设施帧/动态代理(需丢弃)。"""
    if "$$" in cls:  # Spring CGLIB 动态代理
        return True
    return cls.startswith(FRAME_NOISE_PREFIXES)


def should_keep_frame(cls: str) -> bool:
    """一帧是否该保留: 公司包 且 非基础设施。"""
    return is_company_frame(cls) and not is_noise_frame(cls)


def exc_class_full(text: str) -> str:
    """从 ``java.lang.NumberFormatException: xxx`` 取完整异常类名。"""
    m = _EXC_CLASS_RE.match(text or "")
    return m.group(1) if m else ""


def exc_class_simple(text: str) -> str:
    """取异常类的简单名(去掉包名前缀)。"""
    cls = exc_class_full(text)
    return cls.split(".")[-1] if cls else ""


# ----------------------------------------------------------------------
# 字面量归一化

_UUID_RE = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)
_LONGID_RE = re.compile(r"\b[0-9a-fA-F]{16,}\b")
_NUM_RE = re.compile(r"\b\d+(?:\.\d+)?\b")
_HOSTPORT_RE = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}:\d+\b")
#: relation / table 后跟表名(可能带双引号, GaussDB 引号标识符)
_TABLE_RE = re.compile(r"\b(relation|table)\s+\"?([A-Za-z_]\w*)\"?", re.I)


def normalize_message(msg: str, keep_table: bool = False) -> str:
    """归一化错误消息用于「错误种类」分组。

    把每次出现不同的字面量替换成占位符: 表名→<table>(默认)、引号字符串→
    "?"、数字→#、UUID→<uuid>、长hex→<id>、host:port→<host>。
    顺序很重要: 先清连接噪音/IP,再处理表名,最后数字/字符串。
    """
    msg = clean_noise(msg)
    msg = _HOSTPORT_RE.sub("<host>", msg)
    msg = _UUID_RE.sub("<uuid>", msg)
    msg = _LONGID_RE.sub("<id>", msg)
    if not keep_table:
        msg = _TABLE_RE.sub(lambda m: f"{m.group(1)} <table>", msg)
    msg = re.sub(r'"[^"]*"', '"?"', msg)
    msg = re.sub(r"'[^']*'", "'?'", msg)
    msg = _NUM_RE.sub("#", msg)
    msg = re.sub(r"\s+", " ", msg).strip()
    return msg[:400]


def normalize_sql(sql: str) -> str:
    """归一化 SQL 用于「按 SQL 聚合」: 单引号字符串字面量→? , 保留表名/列名。

    GaussDB/PostgreSQL 用双引号包「标识符」(表名/列名), 需保留以便同一条
    SQL 的不同参数值能归为一组; 单引号是字符串字面量, 归一化成 ?。
    """
    sql = re.sub(r"'[^']*'", "?", sql)
    sql = _HOSTPORT_RE.sub("<host>", sql)
    sql = _NUM_RE.sub("?", sql)
    sql = re.sub(r"\s+", " ", sql).strip()
    return sql[:500]


def normalize_url_path(url: str) -> str:
    """从接口 URL 取路径并把参数段(ID/UUID)归一化为 ``{id}``。"""
    if not url:
        return ""
    path = url
    m = re.match(r"^https?://[^/]+(/[^?#]*)", url)
    if m:
        path = m.group(1)
    path = path.split("?", 1)[0]
    segs = [s for s in path.split("/") if s]
    norm = []
    for s in segs:
        if (
            re.fullmatch(r"\d+", s)
            or _UUID_RE.fullmatch(s)
            or _LONGID_RE.fullmatch(s)
        ):
            norm.append("{id}")
        else:
            norm.append(s)
    return "/" + "/".join(norm) if norm else "/"


def service_from_url(url: str) -> str:
    """从接口 URL 取第一个路径段作为服务名(微服务名)。"""
    m = re.match(r"^https?://[^/]+/([^/?#]+)", url)
    if m:
        return m.group(1)
    if url.startswith("/"):
        parts = [p for p in url.split("/") if p]
        return parts[0] if parts else ""
    return ""


# ----------------------------------------------------------------------
# 异常链

def build_exc_chain(top_exc: str, causes: list[str]) -> str:
    """拼接异常链(简单类名, 全链去重保留首现):
    ``RestServiceException → SQLGrammarException → PSQLException → ErrorCode``。

    Caused by 各层常重复同一串异常类(如 PSQLException → ErrorCode 反复出现),
    相邻去重不够, 全链去重才能聚合出简洁的错误种类。
    """
    classes: list[str] = []
    if top_exc:
        c = exc_class_simple(top_exc)
        if c:
            classes.append(c)
    for body in causes:
        c = exc_class_simple(body)
        if c:
            classes.append(c)
    out: list[str] = []
    for c in classes:
        if c not in out:
            out.append(c)
    return " → ".join(out) if out else ""


# ----------------------------------------------------------------------
# 数据库错误分类

_DB_STRONG = (
    "gaussdb",
    "psqlexception",
    "sqlgrammar",
    "bad sql grammar",
    "jdbc",
    "executing sql",
    "postgresql",
    "sql server",
    "sqlstate",
    "driver",
)
_DB_WEAK = "error:"
_DB_WEAK_WORDS = (
    "relation",
    "permission",
    "syntax",
    "column",
    "table",
    "select ",
    "insert ",
    "update ",
    "delete ",
    "deadlock",
    "constraint",
    "denied",
    "database",
    "primary key",
    "does not exist",
)


def classify_db_error(text: str) -> tuple[str, str]:
    """按错误性质分类数据库错误, 返回 ``(db_err_type, 涉及表名)``。

    非数据库错误返回 ``("", "")``。分类由启发式规则决定, 用于
    「数据库错误按性质聚合」维度。
    """
    low = (text or "").lower()
    is_db = any(k in low for k in _DB_STRONG) or (
        _DB_WEAK in low and any(k in low for k in _DB_WEAK_WORDS)
    )
    if not is_db:
        return "", ""
    table = ""
    m = re.search(r"\b(?:relation|table)\s+\"?([A-Za-z_]\w*)\"?", low)
    if m:
        table = m.group(1)
    if any(k in low for k in ("permission", "privilege", "denied", "权限")):
        return "权限不足", table
    if any(
        k in low
        for k in (
            "does not exist",
            "not exist",
            "不存在",
            "not found",
            "未找到",
            "undefined column",
            "undefined table",
            "cannot be found",
        )
    ):
        return "对象不存在", table
    if "deadlock" in low or "死锁" in low:
        return "死锁", table
    if any(
        k in low
        for k in (
            "timeout",
            "time out",
            "timed out",
            "超时",
            "connection",
            "connect",
            "refused",
            "socket",
            "broken pipe",
            "连接",
        )
    ):
        return "连接/超时", table
    if any(k in low for k in ("syntax error", "sqlgrammar", "bad sql grammar", "语法错误", "malformed")):
        return "SQL语法错误", table
    if any(k in low for k in ("unique", "duplicate", "主键", "唯一", "primary key")):
        return "唯一约束冲突", table
    if any(k in low for k in ("data too long", "value too large", "too long", "超出", "overflow")):
        return "数据超长", table
    return "数据库其他", table