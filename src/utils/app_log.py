"""应用日志系统：程序运行日志写入当前目录。

提供统一 logger，记录程序运行状态、警告与错误；未捕获的异常也会写入
日志文件，便于排查（程序报错不再无处可查）。
"""
from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler

#: 日志文件名（写入当前工作目录）
_LOG_FILE = "log_analyze.log"
#: 单个日志文件大小上限（2MB）
_MAX_BYTES = 2 * 1024 * 1024
#: 最多保留的历史日志文件数（log_analyze.log.1, .2, ...）
_BACKUP_COUNT = 3

_root_logger: logging.Logger | None = None


def _fmt_record(record: logging.LogRecord) -> str:
    """包含调用位置的自定义格式，便于定位出错代码。"""
    loc = ""
    if record.filename:
        loc = f" [{record.filename}:{record.lineno}]"
    return f"{record.asctime} [{record.levelname}]{loc} {record.getMessage()}"


def setup_logging() -> logging.Logger:
    """初始化根 logger 并写入当前目录的日志文件。可重复调用，幂等。"""
    global _root_logger
    if _root_logger is not None:
        return _root_logger

    logger = logging.getLogger("log_analyze")
    logger.setLevel(logging.INFO)

    # 只配置一次 handler，避免重复
    if not logger.handlers:
        try:
            handler = RotatingFileHandler(
                _LOG_FILE,
                maxBytes=_MAX_BYTES,
                backupCount=_BACKUP_COUNT,
                encoding="utf-8",
            )
        except OSError:
            # 当前目录不可写时降级到用户临时目录，保证日志不丢
            import tempfile

            handler = RotatingFileHandler(
                os.path.join(tempfile.gettempdir(), _LOG_FILE),
                maxBytes=_MAX_BYTES,
                backupCount=_BACKUP_COUNT,
                encoding="utf-8",
            )
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(handler)

    _root_logger = logger
    return logger


def install_excepthook(logger: logging.Logger | None = None) -> None:
    """把未捕获的 Python 异常写入日志，避免静默崩溃无记录。"""
    logger = logger or _root_logger
    if logger is None:
        return

    def _hook(exc_type, exc_value, exc_tb):
        # 用户按 Ctrl+C 退出等 KeyboardInterrupt 不记录为错误
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        logger.critical(
            "未捕获异常", exc_info=(exc_type, exc_value, exc_tb)
        )
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = _hook
