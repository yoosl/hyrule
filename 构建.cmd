@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title hyrule - 构建
if not exist ".build\deps\segno\__init__.py" if exist ".build\deps\PyInstaller\__init__.py" (
    python.exe -I -B -X utf8 -m pip install --disable-pip-version-check --no-deps --target ".build\deps" segno==1.6.6
    if errorlevel 1 goto failed
)
if not exist ".build\deps\PyInstaller\__init__.py" (
    python.exe -I -B -X utf8 -m pip install --disable-pip-version-check --target ".build\deps" -r "tools\requirements.txt"
    if errorlevel 1 goto failed
)
python.exe -S -B -X utf8 tools\build.py
if errorlevel 1 goto failed
if /i "%~1"=="--build-only" exit /b 0
if /i "%~1"=="--update-from" (
    python.exe -I -B -X utf8 tools\publish.py --update-from "%~2"
) else (
    python.exe -I -B -X utf8 tools\publish.py
)
if errorlevel 1 goto failed
echo 构建完成。
if /i not "%~1"=="--quiet" pause
exit /b 0
:failed
echo 未发布新版本，请检查上方信息。
if /i not "%~1"=="--quiet" pause
exit /b 1
