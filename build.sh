#!/usr/bin/env bash
# 构建脚本：用 PyInstaller 打包日志分析工具
#
# macOS:   ./build.sh
# Windows: 在 cmd/powershell 里用 build.bat（见下方）或手动执行
#          pyinstaller --clean --noconfirm log_analyze.spec
#
# 产物:
#   macOS  -> dist/LogAnalyzer.app
#   Windows-> dist/LogAnalyzer/LogAnalyzer.exe
#
# 注意: 交叉打包不受支持——macOS 包只能在 macOS 上打，Windows 包只能在 Windows 上打。
set -e

cd "$(dirname "$0")"

echo "==> 安装构建依赖"
PYTHON="python3"
if [ -x "venv/bin/python" ]; then
    PYTHON="venv/bin/python"
fi
"$PYTHON" -m pip install -q pyinstaller

echo "==> 清理旧产物"
rm -rf build dist

echo "==> PyInstaller 打包"
"$PYTHON" -m PyInstaller --clean --noconfirm log_analyze.spec

echo ""
echo "==> 完成"
if [ -d "dist/LogAnalyzer.app" ]; then
    echo "macOS 产物: dist/LogAnalyzer.app"
    echo "分发前建议: xattr -cr dist/LogAnalyzer.app   (去除隔离标记, 对方双击即可打开)"
    # 可选: 生成 dmg 安装镜像
    if command -v hdiutil >/dev/null 2>&1; then
        echo ""
        echo "==> 生成 DMG 安装镜像"
        rm -f "dist/log_analyze.dmg"
        hdiutil create -volname "log_analyze" -srcfolder "dist/LogAnalyzer.app" \
            -ov -format UDZO "dist/log_analyze.dmg" >/dev/null
        echo "DMG 产物: dist/log_analyze.dmg"
    fi
elif [ -d "dist/LogAnalyzer" ]; then
    echo "Windows 产物: dist/LogAnalyzer/"
fi
