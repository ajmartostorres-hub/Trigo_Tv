@echo off
REM Crea una actualizacion en una carpeta nueva: actualizaciones\<fecha> - <que cambia>\ (con el .ttu y CAMBIOS.txt).
REM Doble clic: pregunta que cambia. Tambien: crear_actualizacion.bat "que cambia" [usuario/repositorio de GitHub]
chcp 65001 >nul
cd /d "%~dp0.."
if exist ".venv\Scripts\python.exe" (set PY=.venv\Scripts\python.exe) else (set PY=py -3)
set "NOTAS=%~1"
if "%NOTAS%"=="" set /p "NOTAS=Que cambia en esta version? "
if "%~2"=="" (%PY% app\crear_actualizacion.py --notas "%NOTAS%") else (%PY% app\crear_actualizacion.py --notas "%NOTAS%" --github "%~2")
pause
