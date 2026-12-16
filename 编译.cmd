@echo off
rem Build the OpenDisplay-OM6626B ZKONG images on Windows.
rem
rem   this batch             build all four variants
rem   this batch 21          build board21 i2c0 + i2c1
rem   this batch 21 1        build only board21 i2c1
rem   this batch 42 0        build only board42 i2c0
rem
rem The script prefers a local .venv (repo or parent workspace) and falls back
rem to "python" on PATH.  The compiler toolchain is downloaded by the separate
rem install batch; the SDK is fetched automatically by build_win.py if empty.
setlocal EnableExtensions
cd /d "%~dp0"

set "PY=python"
if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
if exist "%~dp0..\.venv\Scripts\python.exe" set "PY=%~dp0..\.venv\Scripts\python.exe"

if "%~1"=="" goto all
set "BOARD=%~1"
if not "%BOARD%"=="21" if not "%BOARD%"=="42" goto usage
if "%~2"=="" (
    call :build %BOARD% 0
    if errorlevel 1 goto failed
    call :build %BOARD% 1
    if errorlevel 1 goto failed
    goto ok
)
set "I2C=%~2"
if not "%I2C%"=="0" if not "%I2C%"=="1" goto usage
call :build %BOARD% %I2C%
if errorlevel 1 goto failed
goto ok

:all
call :build 21 0
if errorlevel 1 goto failed
call :build 21 1
if errorlevel 1 goto failed
call :build 42 0
if errorlevel 1 goto failed
call :build 42 1
if errorlevel 1 goto failed
goto ok

:build
echo.
echo ============================================================
echo   build board%~1 / i2c%~2
echo ============================================================
"%PY%" ".toolchain\build_win.py" --board %~1 --i2c %~2
exit /b %ERRORLEVEL%

:usage
echo.
echo Usage: %~nx0 [21^|42 [0^|1]]
echo   no arguments  build board21 + board42, both i2c variants
echo   21            build board21 i2c0 and i2c1
echo   21 1          build board21 i2c1 only
echo   42 0          build board42 i2c0 only
if not "%NO_PAUSE%"=="1" pause
exit /b 2

:failed
echo.
echo BUILD FAILED
if not "%NO_PAUSE%"=="1" pause
exit /b 1

:ok
echo.
echo BUILD OK
if not "%NO_PAUSE%"=="1" pause
exit /b 0
