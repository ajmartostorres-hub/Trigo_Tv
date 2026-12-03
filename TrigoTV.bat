@echo off
REM Abre TrigoTV. La primera vez prepara Python y las librerias (solo una vez, tarda unos minutos).
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    call herramientas\instalar_dependencias.bat /desde-trigotv
    if errorlevel 1 exit /b 1
)
REM Carpeta de una version anterior (archivos sueltos): se ordena sola una vez
set "ANTIGUA="
if exist "iniciar_trigotv.bat" set "ANTIGUA=1"
if exist "kiosko_app.py" set "ANTIGUA=1"
if defined ANTIGUA (
    chcp 65001 >nul
    ".venv\Scripts\python.exe" herramientas\ordenar_carpeta.py
    if errorlevel 1 pause
)
start "" ".venv\Scripts\pythonw.exe" app\kiosko_app.py
