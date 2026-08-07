@echo off
REM ============================================
REM Build script for Windows (PyInstaller)
REM Usage: run build.bat in project root
REM Output: dist\LogAnalyzer\LogAnalyzer.exe
REM ============================================
setlocal

cd /d "%~dp0"

echo [1/3] Installing build dependencies...
python -m pip install -q pyinstaller
if errorlevel 1 goto :fail

echo [2/3] Cleaning old artifacts...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

echo [3/3] Building with PyInstaller...
python -m PyInstaller --clean --noconfirm log_analyze.spec
if errorlevel 1 goto :fail

echo.
echo Build complete!
echo Output: dist\LogAnalyzer\LogAnalyzer.exe
echo Package the whole "dist\LogAnalyzer" folder to distribute.
goto :eof

:fail
echo.
echo Build FAILED. Check the error above.
exit /b 1

endlocal
