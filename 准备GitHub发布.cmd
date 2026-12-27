@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title hyrule - Prepare GitHub Releases offline
echo 仅在本机生成并校验附件，不联网、不上传、不推送提交。
python.exe -I -B -X utf8 tools\github_release.py --build-if-new
set "result=%errorlevel%"
if not "%result%"=="0" echo 准备失败，请检查上方提示。已有发布目录不会被覆盖。
if /i not "%~1"=="--quiet" pause
exit /b %result%
