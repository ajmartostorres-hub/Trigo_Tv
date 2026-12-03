@echo off
REM ==================================================================
REM  Compila TrigoTV para Windows.
REM  Requisitos: Python 3.10+ de python.org (marcando "Add to PATH").
REM  Resultado:  dist\TrigoTV\TrigoTV.exe
REM  Y si tienes Inno Setup instalado: dist\TrigoTV-Instalador.exe
REM ==================================================================
setlocal
cd /d "%~dp0.."

echo.
echo [1/4] Creando entorno virtual...
if not exist .venv (
    py -3 -m venv .venv || python -m venv .venv || goto :error
)
call .venv\Scripts\activate.bat || goto :error

echo.
echo [2/4] Instalando dependencias...
python -m pip install --upgrade pip
python -m pip install -r herramientas\requisitos.txt || goto :error

echo.
echo [3/4] Compilando con PyInstaller...
pyinstaller --noconfirm --clean --distpath dist --workpath build herramientas\TrigoTV.spec || goto :error

echo.
echo [4/4] Creando el instalador (Inno Setup)...
set ISCC="%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist %ISCC% (
    %ISCC% herramientas\instalador_windows.iss || goto :error
    echo.
    echo LISTO: dist\TrigoTV-Instalador.exe
) else (
    echo Inno Setup no esta instalado: se omite el instalador.
    echo Descargalo de https://jrsoftware.org/isdl.php si quieres un unico .exe instalable.
    echo.
    echo LISTO: dist\TrigoTV\TrigoTV.exe
)
goto :eof

:error
echo.
echo *** ERROR durante la compilacion ***
exit /b 1
