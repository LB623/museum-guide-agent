@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
if not exist ".venv\Scripts\python.exe" goto missing
".venv\Scripts\python.exe" -u scripts\launcher.py start %*
if errorlevel 1 goto failed
popd
exit /b 0
:missing
echo 未找到 Python 虚拟环境，请先运行「安装环境.cmd」。
:failed
echo 导览启动失败，请检查上面的提示。
if "%~1"=="" pause
popd
exit /b 1
