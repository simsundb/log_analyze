"""QApplication bootstrap and global stylesheet."""
from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from .ui.main_window import MainWindow
from .utils import app_log


def main() -> int:
    logger = app_log.setup_logging()
    app_log.install_excepthook(logger)
    logger.info("=== 日志分析工具启动 ===")

    app = QApplication(sys.argv)
    app.setApplicationName("资源管控中心-日志分析工具V1.0")
    app.setOrganizationName("hy")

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
    win.show()
    return app.exec()
