@echo off
setlocal
cd /d "%~dp0"
if not exist "%~dp0Installa_TV.ps1" (
  echo Estrarre tutto il contenuto dello ZIP prima di avviare.
  pause
  exit /b 1
)
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0Installa_TV.ps1"
set "result=%errorlevel%"
echo.
echo La procedura e terminata. Leggere il messaggio sopra prima di chiudere.
pause
exit /b %result%
