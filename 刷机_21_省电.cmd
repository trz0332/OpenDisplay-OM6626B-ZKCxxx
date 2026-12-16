@echo off
rem Flash the DUTY-CYCLE power experiment (sleep 60 s, advertise 8 s).
rem Keep this file ASCII-only and CRLF.
rem
rem Default image: targets\om6626\build\board21\i2c1-pm3-duty
rem Use it only AFTER the stable image is confirmed working; recovery = flash_21.cmd.

setlocal
set "BASE=%~dp0"
set "IMG=%~1"
if "%IMG%"=="" set "IMG=%BASE%targets\om6626\build\board21\i2c1-pm3-duty"

echo.
echo  ============================================================
echo   ZKC21B-NE4  DUTY-CYCLE power experiment
echo   image: %IMG%
echo  ============================================================
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%BASE%\.toolchain\flash_21.ps1" -Bin "%IMG%" -Speed 500 %2 %3
set "RC=%ERRORLEVEL%"

echo.
if "%RC%"=="0" (
  echo  FLASH OK - duty cycle build
) else (
  echo  FLASH FAILED ^(rc=%RC%^)
  echo   power-cycle the tag, then run this again within 3 minutes
)
pause
exit /b %RC%
