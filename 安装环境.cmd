@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "PY=.venv\Scripts\python.exe"
echo [1/3] 检查 Python 和 Node.js 环境…
node -e "const [a,b]=process.versions.node.split('.').map(Number);process.exit(a===20 && b>=19 || a===22 && b>=12 || a>22 ? 0 : 1)" >nul 2>&1
if errorlevel 1 goto node_missing
where.exe npm.cmd >nul 2>&1
if errorlevel 1 goto node_missing
if exist "%PY%" goto verify
python -c "import sys;sys.exit(sys.version_info < (3,12))" >nul 2>&1
if errorlevel 1 goto py_launcher
python -m venv .venv
if errorlevel 1 goto python_missing
goto verify
:py_launcher
py -3 -c "import sys;sys.exit(sys.version_info < (3,12))" >nul 2>&1
if errorlevel 1 goto python_missing
py -3 -m venv .venv
if errorlevel 1 goto python_missing
:verify
"%PY%" -c "import sys;sys.exit(sys.version_info < (3,12))"
if errorlevel 1 goto python_missing
echo [2/3] 安装后端依赖…
"%PY%" -m pip install -r requirements.txt
if errorlevel 1 goto pip_failed
echo [3/3] 安装前端依赖并构建网页…
pushd frontend || goto frontend_failed
call npm.cmd ci --include=dev --no-audit --no-fund
if errorlevel 1 goto build_failed
call npm.cmd run build
if errorlevel 1 goto build_failed
popd
echo 安装完成。若图库尚未备齐，请先运行「恢复馆藏图片.cmd」，从本地备份或在获得许可后从官网恢复。
echo 双击「启动导览.cmd」使用国博全库，首次启动自动建立本地识别索引。
echo 双击「启动精简导览.cmd」使用前 8 件。两种模式均支持离线识别和资料问答。
echo 如需用 Qwen 计算图像向量，在设置中保存百炼密钥并点击「计算图像向量」，可能产生 API 费用。
echo 如需同时更新文本向量，请停服后运行 .\更新索引.cmd，精简版用 .\更新索引.cmd --demo。
pause
popd
exit /b 0
:node_missing
echo 请安装包含 npm 的 Node.js 22.12 或更高版本，也可使用 20.19 以上的 20.x 版本。
goto failed
:python_missing
echo 请安装 Python 3.12 或更高版本并加入 PATH。如已从其他电脑复制 .venv，请先将该目录改名后重新安装。
goto failed
:pip_failed
echo Python 依赖安装失败，请检查网络、Python 版本及 requirements.txt。
goto failed
:build_failed
popd
:frontend_failed
echo 前端构建失败，请检查网络、Node.js 版本及 frontend 目录，详见上方日志。
:failed
pause
popd
exit /b 1
