@echo off
setlocal
chcp 65001 >nul
set "NMC_DEMO=1"
call "%~dp0启动导览.cmd" %*
exit /b %errorlevel%
