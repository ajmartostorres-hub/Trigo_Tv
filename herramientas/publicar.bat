@echo off
REM ================================================================
REM  Publicar una actualizacion de TrigoTV (doble clic)
REM  Abre la ventana "Publicar TrigoTV": comprueba Git, GitHub y la firma,
REM  ensena que cambia y, al pulsar Publicar:
REM   1. Crea la carpeta nueva en actualizaciones\ con el .ttu firmado
REM   2. Sube el codigo a GitHub (git add, commit y push)
REM   3. Publica el .ttu en Releases: los servidores lo instalan solos
REM  Sin ventana (como antes):  publicar.bat "que cambia"   o   publicar.bat /consola
REM ================================================================
chcp 65001 >nul
cd /d "%~dp0.."
if exist ".venv\Scripts\python.exe" (set PY=.venv\Scripts\python.exe) else (set PY=py -3)
if exist ".venv\Scripts\pythonw.exe" (set PYW=.venv\Scripts\pythonw.exe) else (set PYW=pyw -3)
if "%~1"=="" (
    start "" %PYW% herramientas\publicar_app.py
    exit /b 0
)
echo.
echo   PUBLICAR UNA ACTUALIZACION DE TRIGOTV
echo   -------------------------------------
echo.
set "NOTAS=%~1"
if /i "%NOTAS%"=="/consola" set "NOTAS="
if "%NOTAS%"=="" set /p "NOTAS=Que cambia en esta version? "
if "%NOTAS%"=="" (
    echo Hay que escribir que cambia.
    pause
    exit /b 1
)
%PY% app\crear_actualizacion.py --notas "%NOTAS%" --git --github auto
echo.
pause
