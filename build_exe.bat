@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ========================================
echo   番茄钟 - 打包为独立 EXE
echo ========================================
echo.

REM Check Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [错误] 未找到 Python，请先安装 Python 3
    pause
    exit /b 1
)

REM Install PyInstaller if needed
python -m pip show pyinstaller >nul 2>&1
if %errorlevel% neq 0 (
    echo [1/2] 安装 PyInstaller...
    python -m pip install pyinstaller
    echo.
)

echo [2/2] 打包中...
python -m PyInstaller --onefile --windowed --name "番茄钟" --clean pomodoro.py

if %errorlevel% neq 0 (
    echo.
    echo [错误] 打包失败
    pause
    exit /b 1
)

echo.
echo ========================================
echo   打包完成！
echo   EXE 位置: dist\番茄钟.exe
echo ========================================
pause
