@echo off
rem One-click flash for ZKC21B-NE4 (2.13 inch, OM6626B).
rem Keep this file ASCII-only and CRLF: cmd.exe mis-parses non-ASCII batch files.
rem
rem   double-click            flash the default build (board21/i2c1, with NFC)
rem   this_file "dir"         flash a custom image directory
rem   this_file "" -Speed 500 slower SWD, more reliable on a flaky probe
rem
rem Power-cycle the tag when the countdown starts, and do not touch the power
rem or the probe cable until FLASH OK appears.

setlocal
set "BASE=%~dp0"
set "IMG=%~1"
if "%IMG%"=="" set "IMG=%BASE%targets\om6626\build\board21\i2c1"

echo.
echo  ============================================================
echo   ZKC21B-NE4 flash  (2.13 inch, 122x250 4-color)
echo   image: %IMG%
echo  ============================================================
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%BASE%\.toolchain\flash_21.ps1" -Bin "%IMG%" %2 %3 %4
set "RC=%ERRORLEVEL%"

echo.
if "%RC%"=="0" (
  echo  FLASH OK
) else (
  echo  FLASH FAILED ^(rc=%RC%^)
  echo   1^) GP2-^>SWC  GP3-^>SWD  GND-^>GND  ^(common ground^)
  echo   2^) power-cycle during the countdown, then leave power alone
  echo   3^) retry with slower SWD:  this_file "" -Speed 500
)
pause
exit /b %RC%
