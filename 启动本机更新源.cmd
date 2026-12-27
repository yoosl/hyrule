@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title hyrule - 本机更新测试
echo 本机更新源仅用于测试，关闭本窗口即可停止服务。
echo 在「设置 - 关于与更新」中填写 http://127.0.0.1:18261
python.exe -I -B -X utf8 tools\update_feed.py --port 18261
if errorlevel 1 pause
