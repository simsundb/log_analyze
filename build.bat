@echo off
REM 构建脚本（Windows）：用 PyInstaller 打包日志分析工具
REM 用法: 在项目根目录运行 build.bat
REM 产物: dist\日志分析工具\日志分析工具.exe
setlocal

cd /d "%~dp0"

echo ==^> 安装构建依赖
python -m pip install -q pyinstaller

echo ==^> 清理旧产物
rmdir /s /q build 2>nul
rmdir /s /q dist 2>nul

echo ==^> PyInstaller 打包
python -m PyInstaller --clean --noconfirm log_analyze.spec

echo.
echo ==^> 完成
echo Windows 产物: dist\日志分析工具\日志分析工具.exe
echo 分发前建议: 右键 exe -^> 属性 可添加图标/版本信息；或压缩成 zip 发给对方。
endlocal
