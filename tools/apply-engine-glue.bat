@echo off
rem Zendrhax Link (Japanese) stream-companion glue: copy engine files to the installed app.
rem Double-click this file. It runs the .ps1 next to it with ExecutionPolicy Bypass,
rem because direct .ps1 execution is blocked on this PC.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0apply-engine-glue.ps1" %*
echo.
pause
