@echo off
setlocal
rem ZKC42B-NE4 flash (OpenDisplay port, 400x300 4-color).
rem
rem   flash_42.cmd
rem   flash_42.cmd "D:\path\to\image\dir"
rem
rem Power-cycle the tag when the countdown starts.

set "BASE=D:\Seafile\OM6626B"
set "IMG=%~1"
if "%IMG%"=="" set "IMG=%BASE%\OpenDisplay-OM6626B\targets\om6626\build\board42\i2c1"

echo.
echo  ============================================================
echo   ZKC42B-NE4 flash  (400x300 4-color, OpenDisplay port)
echo   image: %IMG%
echo  ============================================================
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%BASE%\.toolchain\flash_42.ps1" -Bin "%IMG%"
set "RC=%ERRORLEVEL%"

echo.
if "%RC%"=="0" (
  echo  FLASH OK
) else (
  echo  FLASH FAILED ^(rc=%RC%^)
  echo   1^) GP2-^>SWC  GP3-^>SWD  GND-^>GND  ^(common ground^)
  echo   2^) power-cycle the tag during the countdown
  echo   3^) other USB cable / rear USB port
)
pause
exit /b %RC%