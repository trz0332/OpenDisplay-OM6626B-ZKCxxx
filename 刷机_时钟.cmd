@echo off
chcp 65001 >nul
echo.
echo  ============================================================
echo   ZKC21B  - 
echo   : _.cmd []
echo   : ZKC21B_Clock\targets\om6626\build\board21\i2c0
echo  ============================================================
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0.toolchain\flash_clock.ps1" %*
echo.
pause
