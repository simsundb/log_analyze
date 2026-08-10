"""QApplication bootstrap and global stylesheet."""
from __future__ import annotations

import os
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from .ui.main_window import MainWindow
from .utils import app_log


def _resource_path(rel: str) -> str:
    """定位资源文件：打包后(PyInstaller)在 ``sys._MEIPASS`` 下，开发期在项目根。"""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, rel)
    return os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", rel
    )


def main() -> int:
    logger = app_log.setup_logging()
    app_log.install_excepthook(logger)
    logger.info("=== 日志分析工具启动 ===")

    app = QApplication(sys.argv)
    app.setApplicationName("资源管控中心-日志分析工具V1.0")
    app.setOrganizationName("hy")

    # 运行时设置应用图标：让程序坞/任务栏显示图标而非空白。
    # 打包时 log_analyze.spec 已把 assets/app_icon.png 打进包里(_MEIPASS/assets)，
    # 开发期从项目根 assets/ 读取。macOS 上这会同时更新 Dock 图标。
    icon_path = _resource_path("assets/app_icon.png")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))
        win_icon = QIcon(icon_path)
    else:
        logger.warning("应用图标缺失: %s", icon_path)
        win_icon = None

    app.setStyleSheet(
        """
        QMainWindow { background: #f4f5f7; }
        QListWidget { background: #ffffff; border: 1px solid #d0d3d9; }
        QTableView { background: #ffffff; border: 1px solid #d0d3d9; }
        QTableView::item:selected {
            background: #dbe7f6;
            color: #14355f;
        }
        QComboBox, QLineEdit, QDateEdit, QPushButton {
            padding: 3px 8px;
        }
        QPushButton {
            background: #f2f3f5;
            border: 1px solid #c8ccd3;
            border-radius: 3px;
        }
        QPushButton:hover { background: #e6e9ee; }
        QPushButton:disabled { color: #a0a3a9; }
        QPushButton#primary {
            background: #2f6fdb;
            color: white;
            border: none;
        }
        QPushButton#primary:hover { background: #275fc0; }
        #statCard {
            background: #ffffff;
            border: 1px solid #d0d3d9;
            border-radius: 4px;
        }
        #statCardTitle { color: #6b7078; font-size: 12px; }
        #statCardValue { font-size: 20px; font-weight: 600; color: #1c232c; }
        """
    )

    win = MainWindow()
    # 让主窗口也带上图标（部分平台/场景下仅 app.setWindowIcon 不够）
    if win_icon is not None:
        win.setWindowIcon(win_icon)
    win.show()
    return app.exec()
