@echo off
title OM6626B read-only backup (ST-Link)
echo ============================================================
echo   OM6626B firmware backup (read-only, no flash writes)
echo   Wiring: CLK -^> SWC, SWD -^> SWD, GND -^> GND, VCC -^> VCC
echo   BOOT pad must be tied to GND BEFORE power-up (for ISP mode)
echo ============================================================
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0.toolchain\backup_once.ps1" %*
echo.
pause
