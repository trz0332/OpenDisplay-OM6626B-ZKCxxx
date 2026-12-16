@echo off
rem Upload the local OpenDisplay-OM6626B changes to your own GitHub repository.
rem Keep this file ASCII-only: cmd.exe mis-parses non-ASCII batch files after chcp.
rem
rem Usage:
rem   UploadToGitHub.cmd                                 uses the configured origin
rem   UploadToGitHub.cmd https://github.com/you/repo.git  sets your repository
rem   UploadToGitHub.cmd -DryRun                         show the plan, change nothing
rem Set NO_PAUSE=1 to skip the final "press any key" (for scripts/automation).
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0upload_github.ps1" %*
set "RC=%ERRORLEVEL%"
echo.
if not "%NO_PAUSE%"=="1" pause
exit /b %RC%
