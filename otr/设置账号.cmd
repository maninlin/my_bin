@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
python "%~dp0set_account.py" %*
exit /b %ERRORLEVEL%
