#!/usr/bin/env python3
"""Entry point for the log analysis tool.

Usage:
    python main.py
"""
import multiprocessing
import os
import sys

# Required for PyInstaller-frozen apps on Windows/macOS: lets spawned
# (multiprocessing) workers boot correctly without re-running the GUI.
multiprocessing.freeze_support()

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# src.app（含 PySide6/matplotlib/numpy 全套 GUI 栈）只在主进程导入。
# Windows 的 multiprocessing 用 spawn 启动 worker，会重新执行本文件；若把
# 重导入放在模块顶层，每个 worker 进程都会背上一整套 GUI 栈（数百 MB），
# 「全选分析」多 worker 并发时直接把系统页文件耗尽（页面文件太小，无法完成操作）。
# 放在 __main__ 守卫内后，worker 子进程（__name__ == "__mp_main__"）只 import
# 轻量的解析/索引模块，内存开销大幅下降。
if __name__ == "__main__":
    # 先初始化应用日志，程序运行期的一切输出都会写入当前目录 log_analyze.log
    from src.utils import app_log

    app_log.setup_logging()

    from src.app import main

    raise SystemExit(main())
