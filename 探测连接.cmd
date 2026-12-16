@echo off
title OM6626B SWD probe (Pico / CMSIS-DAP)
echo ============================================================
echo   OM6626B SWD probe  (read-only: init + halt + read CPUID)
echo   Default adapter: Raspberry Pi Pico (debugprobe, CMSIS-DAP)
echo   Wiring: GP2 -^> SWC, GP3 -^> SWD, GND -^> GND
echo   ST-Link instead: this .cmd -Cfg "%CD%\om26-stlink-swd.cfg"
echo ============================================================
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0.toolchain\probe_connect.ps1" %*
echo.
pause
