@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
if not exist ".venv\Scripts\python.exe" goto missing
".venv\Scripts\python.exe" -u scripts\launcher.py index %*
if errorlevel 1 goto failed
echo 索引已更新，可以启动导览。
pause
popd
exit /b 0
:missing
echo 未找到 Python 虚拟环境，请先运行「安装环境.cmd」。
:failed
echo 索引未更新完成，请检查上面的提示。下次运行将从已保存的进度继续。
pause
popd
exit /b 1
