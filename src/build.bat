@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
python build.py
if errorlevel 1 (echo. & echo 生成失败：请确认已安装 Python 并执行 pip install qrcode)
echo.
pause
