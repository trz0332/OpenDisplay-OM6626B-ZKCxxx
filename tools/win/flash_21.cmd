@echo off
rem One-click flash for ZKC21B-NE4 (2.13 inch, OM6626B).
rem Keep this file ASCII-only and CRLF: cmd.exe mis-parses non-ASCII batch files.
rem
rem   flash it:      double-click this file
rem   custom image:  this_file "D:\path\to\image\dir"
rem
rem Default image: targets\om6626\build\board21\i2c1  (with NFC)
rem Power-cycle the tag when the countdown starts.

setlocal
set "BASE=D:\Seafile\OM6626B"
set "IMG=%~1"
if "%IMG%"=="" set "IMG=%BASE%\OpenDisplay-OM6626B\targets\om6626\build\board21\i2c1"

echo.
echo  ============================================================
echo   ZKC21B-NE4 flash  (2.13 inch, 122x250 4-color)
echo   image: %IMG%
echo  ============================================================
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%BASE%\.toolchain\flash_21.ps1" -Bin "%IMG%"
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