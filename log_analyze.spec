# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the log analysis tool.

Build:
    pyinstaller --clean log_analyze.spec

Output:
    macOS : dist/日志分析工具.app
    Windows: dist/日志分析工具/日志分析工具.exe
"""
import sys

# ---------------- build config ----------------
# 可执行文件名用 ASCII，避免 Windows 中文路径/GBK 编码问题；界面标题仍是中文
APP_NAME = "LogAnalyzer"
ENTRY = "main.py"

# collect PySide6 & matplotlib data/bins/deps (Qt plugins, fonts, etc.)
from PyInstaller.utils.hooks import collect_all

pyside_datas, pyside_bins, pyside_hidden = collect_all("PySide6")
mpl_datas, mpl_bins, mpl_hidden = collect_all("matplotlib")
datas = pyside_datas + mpl_datas + [("assets/app_icon.png", "assets")]
binaries = pyside_bins + mpl_bins
hiddenimports = pyside_hidden + mpl_hidden + [
    # ensure our dynamic-registry packages are included
    "src.parsers.hycommon_parser",
    "src.ui.panels.hycommon.hycommon_panel",
]

block_cipher = None

a = Analysis(
    [ENTRY],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    # runtime hook 修复 PySide6 6.11 冻结环境下 shibokensupport 签名检查崩溃
    runtime_hooks=["rthook_fix_pyside6_signature.py"],
    # matplotlib.backends.qt_editor 是 matplotlib 的 Qt 交互式图形编辑器，
    # 本工具用不到；排除它可减少触发 shibokensupport 签名检查的模块。
    excludes=["matplotlib.backends.qt_editor", "matplotlib.backends._backend_tk", "tkinter"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,          # GUI app, no console window
    icon="assets/app_icon.ico",  # Windows exe 图标
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name=APP_NAME,
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name=APP_NAME + ".app",
        icon="assets/app_icon.icns",
        bundle_identifier="com.hy.loganalyze",
        info_plist={
            "NSHighResolutionCapable": True,
            "CFBundleShortVersionString": "1.0.0",
        },
    )
