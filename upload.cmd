@echo off
rem One-click upload to https://github.com/trz0332/OpenDisplay-OM6626B-ZKCxxx
rem Keep this file ASCII-only and CRLF: cmd.exe mis-parses non-ASCII batch files.
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0upload_repo.ps1" %*
set "RC=%ERRORLEVEL%"
echo.
if not "%NO_PAUSE%"=="1" pause
exit /b %RC%