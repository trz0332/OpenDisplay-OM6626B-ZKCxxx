@echo off
rem Download the xPack arm-none-eabi-gcc 12.3.1-1.2 Windows toolchain.
rem The compiler is ~1 GB unpacked and is not stored in Git.
setlocal
cd /d "%~dp0"
python "%~dp0.toolchain\fetch_toolchain.py"
set "RC=%ERRORLEVEL%"
echo.
if not "%NO_PAUSE%"=="1" pause
exit /b %RC%
