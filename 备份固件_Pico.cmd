@echo off
title OM6626B read-only backup (Pico / CMSIS-DAP)
echo ============================================================
echo   OM6626B firmware backup (read-only, no flash writes)
echo   Adapter: Raspberry Pi Pico (debugprobe, CMSIS-DAP)
echo   Wiring: GP2 -^> SWC, GP3 -^> SWD, GND -^> GND, 3V3(36) -^> VCC
echo ============================================================
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0.toolchain\backup_once.ps1" -Cfg "%~dp0tools\openocd\cmsisdap.cfg" %*
echo.
pause
