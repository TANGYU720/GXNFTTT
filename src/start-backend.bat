@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
echo 正在启动设备档案后台...
echo 本机访问：http://127.0.0.1:8787/admin.html
echo 局域网访问：把 127.0.0.1 换成本机 IP
echo 关闭本窗口即停止服务
echo.
python server.py
pause
