@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" goto missing
if "%~1"=="" goto interactive
"%PY%" scripts\restore_images.py --from-dir "%~1"
goto result
:interactive
"%PY%" scripts\restore_images.py --interactive
:result
if errorlevel 1 goto failed
pause
popd
exit /b 0
:missing
echo 请先运行「安装环境.cmd」，再恢复馆藏图片。
goto end
:failed
echo 请检查上面的提示。已校验通过的图片会保留，重新运行即可继续。
:end
pause
popd
exit /b 1
