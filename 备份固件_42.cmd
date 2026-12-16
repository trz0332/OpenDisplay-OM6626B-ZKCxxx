@echo off
setlocal
rem ZKC42B-NE4  1 MiB factory backup (catch SWD window + pause watchdog).
rem
rem   backup_42.cmd                  -> backup\zk42\factory-1MiB.bin
rem   backup_42.cmd "D:\x\my.bin"    -> custom output path
rem   backup_42.cmd "" "om26-stlink-swd.cfg"   -> use ST-Link
rem
rem Power-cycle the tag when the countdown starts.

set "BASE=%~dp0"
set "OUT=%~1"
set "CFG=%~2"
if "%OUT%"=="" set "OUT=%BASE%\backup\zk42\factory-1MiB.bin"
set "CFGARG="
if not "%CFG%"=="" set "CFGARG=-Cfg "%CFG%""

echo.
echo  ============================================================
echo   ZKC42B-NE4  1 MiB backup
echo   output: %OUT%
echo  ============================================================
echo.
echo  ^>^>^> Power-cycle the tag when the countdown starts ^<^<^<
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%BASE%\.toolchain\backup_42.ps1" -Out "%OUT%" %CFGARG%
set "RC=%ERRORLEVEL%"

echo.
if "%RC%"=="0" (
  echo  BACKUP OK
) else (
  echo  BACKUP FAILED ^(rc=%RC%^)
  echo   1^) GP2-^>SWC  GP3-^>SWD  GND-^>GND  ^(common ground^)
  echo   2^) tag on its own power; do not power the Pico from the tag
  echo   3^) other USB cable / rear USB port
  echo   4^) still failing: use ST-Link with -Cfg
)
pause
exit /b %RC%
