@echo off
setlocal
rem One-click flash for the ZKC21B tag. Any image dir can be passed:
rem   flash_clock.cmd "targets\om6626\build\board21\i2c1"
rem The real work is in .toolchain\flash_clock.ps1: it waits for OM26_READY
rem (the firmware now deep-sleeps, so a fixed sleep is not enough) and retries.
set "BASE=%~dp0"
set "IMG=%~1"
if "%IMG%"=="" set "IMG=%BASE%targets\om6626\build\board21\i2c0"

echo.
echo  ============================================================
echo   ZKC21B - one click flash
echo   image: %IMG%
echo  ============================================================
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%BASE%\.toolchain\flash_clock.ps1" -ImageDir "%IMG%"
set "RC=%ERRORLEVEL%"

echo.
if "%RC%"=="0" (
  echo  ============================================================
  echo   FLASH OK
  echo  ============================================================
) else (
  echo  ============================================================
  echo   FLASH FAILED
  echo   1^) Pico wired: GP2-^>SWC, GP3-^>SWD, GND-^>GND
  echo   2^) board powered, BOOT not grounded
  echo   3^) still failing: hold BOOT to GND, power-cycle, run again
  echo  ============================================================
)
pause
exit /b %RC%
