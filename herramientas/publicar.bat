@echo off
REM ================================================================
REM  Publicar una actualizacion de TrigoTV (doble clic)
REM   1. Crea la carpeta nueva en actualizaciones\ con el .ttu
REM   2. Sube el codigo a GitHub (git add, commit y push)
REM   3. Publica el .ttu en Releases: el servidor lo instala solo
REM  Si no ha cambiado nada del programa, solo sube el resto (manual...).
REM ================================================================
chcp 65001 >nul
cd /d "%~dp0.."
if exist ".venv\Scripts\python.exe" (set PY=.venv\Scripts\python.exe) else (set PY=py -3)
echo.
echo   PUBLICAR UNA ACTUALIZACION DE TRIGOTV
echo   -------------------------------------
echo.
set "NOTAS=%~1"
if "%NOTAS%"=="" set /p "NOTAS=Que cambia en esta version? "
if "%NOTAS%"=="" (
    echo Hay que escribir que cambia.
    pause
    exit /b 1
)
%PY% app\crear_actualizacion.py --notas "%NOTAS%" --git --github auto
echo.
pause
