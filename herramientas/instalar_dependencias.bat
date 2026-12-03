@echo off
REM ==================================================================
REM  TrigoTV - Instala todo lo necesario para ejecutarlo en Windows
REM  (sin compilar). Despues se abre con TrigoTV.bat (que lo llama solo la primera vez)
REM
REM  Hace esto:
REM   1. Busca Python 3.10 o superior (si no esta, intenta instalarlo)
REM   2. Crea un entorno propio en la carpeta .venv
REM   3. Instala las librerias de herramientas\requisitos.txt
REM   4. Comprueba que hay un navegador para la descarga de Raices
REM ==================================================================
setlocal EnableExtensions
cd /d "%~dp0.."
set "DESDE_TRIGOTV="
if /i "%~1"=="/desde-trigotv" set "DESDE_TRIGOTV=1"
title TrigoTV - Instalar dependencias

echo.
echo  ===============================================
echo   TrigoTV - Instalacion de dependencias
echo  ===============================================

REM ------------------------------------------------------------ 1. Python
echo.
echo [1/4] Buscando Python...
call :buscar_python
if defined PY goto :python_ok

echo   No se ha encontrado Python.
where winget >nul 2>&1
if errorlevel 1 goto :sin_python
echo   Instalando Python 3.12 con winget (puede tardar unos minutos)...
winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
if errorlevel 1 goto :sin_python
REM winget no actualiza el PATH de esta ventana: probamos las rutas habituales
if exist "%LocalAppData%\Programs\Python\Python312\python.exe" set "PY="%LocalAppData%\Programs\Python\Python312\python.exe""
if not defined PY call :buscar_python
if not defined PY (
    echo.
    echo   Python se ha instalado, pero esta ventana todavia no lo ve.
    echo   Cierra esta ventana y vuelve a abrir TrigoTV.bat
    goto :fin_error
)

:python_ok
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 (
    echo   *** Tu Python es demasiado antiguo: hace falta 3.10 o superior.
    echo   Descarga la version actual de https://www.python.org/downloads/
    goto :fin_error
)
%PY% -c "import sys; print('  Python', sys.version.split()[0], 'encontrado.')"

%PY% -c "import tkinter" >nul 2>&1
if errorlevel 1 (
    echo   *** A este Python le falta tkinter (las ventanas del programa^).
    echo   Reinstala Python desde python.org marcando "tcl/tk and IDLE".
    goto :fin_error
)

REM ------------------------------------------------------------ 2. Entorno
echo.
echo [2/4] Preparando el entorno .venv...
if not exist ".venv\Scripts\python.exe" (
    %PY% -m venv .venv
    if errorlevel 1 goto :fallo
)
set "VPY=.venv\Scripts\python.exe"

REM ------------------------------------------------------------ 3. Librerias
echo.
echo [3/4] Instalando librerias (playwright, pystray, openpyxl, pillow, keyring...)
"%VPY%" -m pip install --upgrade pip --disable-pip-version-check -q
if errorlevel 1 goto :sin_red
"%VPY%" -m pip install -r herramientas\requisitos.txt --disable-pip-version-check
if errorlevel 1 goto :sin_red

"%VPY%" -c "import playwright, pystray, openpyxl, PIL, keyring, tkinter" >nul 2>&1
if errorlevel 1 goto :fallo
echo   Librerias instaladas correctamente.

REM ------------------------------------------------------------ 4. Navegador
echo.
echo [4/4] Comprobando el navegador para Raices...
set "NAV="
if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" set "NAV=Google Chrome"
if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" set "NAV=Google Chrome"
if exist "%LocalAppData%\Google\Chrome\Application\chrome.exe" set "NAV=Google Chrome"
if not defined NAV if exist "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" set "NAV=Microsoft Edge"
if not defined NAV if exist "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" set "NAV=Microsoft Edge"
if defined NAV (
    echo   Se usara %NAV%.
) else (
    echo   No hay Chrome ni Edge: se descarga el navegador de Playwright...
    "%VPY%" -m playwright install chromium
    if errorlevel 1 goto :sin_red
)

echo.
echo  ===============================================
echo   LISTO. Para abrir TrigoTV: TrigoTV.bat
echo  ===============================================
echo.
attrib +h .venv >nul 2>&1
if defined DESDE_TRIGOTV exit /b 0
choice /c SN /m "Quieres abrir TrigoTV ahora"
if errorlevel 2 goto :fin
start "" ".venv\Scripts\pythonw.exe" app\kiosko_app.py
goto :fin

REM ================================================================== subrutinas
:buscar_python
set "PY="
py -3 -c "import sys" >nul 2>&1
if not errorlevel 1 (
    set "PY=py -3"
    goto :eof
)
REM "python" puede ser el atajo de la Microsoft Store, que no funciona: por eso se prueba de verdad
python -c "import sys" >nul 2>&1
if not errorlevel 1 set "PY=python"
goto :eof

:sin_python
echo.
echo   *** No se ha podido instalar Python automaticamente.
echo   1. Descargalo de https://www.python.org/downloads/
echo   2. En el instalador marca "Add python.exe to PATH"
echo   3. Vuelve a abrir TrigoTV.bat
goto :fin_error

:sin_red
echo.
echo   *** No se han podido descargar las librerias.
echo   Comprueba la conexion a Internet. Si estas en la red del centro,
echo   puede que un proxy bloquee pypi.org: prueba con otra red.
goto :fin_error

:fallo
echo.
echo   *** Algo ha fallado durante la instalacion (mira los mensajes de arriba).
goto :fin_error

:fin_error
echo.
pause
exit /b 1

:fin
echo.
pause
exit /b 0
