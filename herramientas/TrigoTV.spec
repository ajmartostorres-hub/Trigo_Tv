# -*- mode: python ; coding: utf-8 -*-
# Receta de PyInstaller para TrigoTV (sirve para Windows y Linux).
#   (desde la carpeta trigotv)  pyinstaller --noconfirm --distpath dist --workpath build herramientas/TrigoTV.spec
# Resultado: dist/TrigoTV/  (carpeta con el ejecutable y todo lo necesario)
import os
import sys
from PyInstaller.utils.hooks import collect_all, collect_submodules

WINDOWS = sys.platform == "win32"
APP = os.path.abspath(os.path.join(SPECPATH, "..", "app"))   # el código está en trigotv/app

datas = [
    (os.path.join(APP, n), ".") for n in (
        "index.html", "login.html", "admin.html", "parte.html", "pantalla_parte.html", "huelga.html",
        "config.json",           # plantilla: se copia a la carpeta del usuario la primera vez
        "icono.png")
]
binaries = []
hiddenimports = ["servidor", "autenticacion", "extraer_eventos", "descargar_jsp", "nucleo", "rutas",
                 "contenido", "codigo2fa", "guardias", "tiempo", "solar", "parte", "avisos", "informes", "perfiles", "huelgas", "horario", "copias", "puesta", "actualizar", "version", "qr", "openpyxl",
                 "cryptography.hazmat.primitives.asymmetric.ed25519", "cryptography.hazmat.primitives.serialization",
                 "PIL._tkinter_finder"]

# Playwright (controla el navegador para descargar la agenda de Raíces)
for paquete in ("playwright", "pdfplumber", "pdfminer", "pypdfium2"):   # pdfplumber: leer el PDF del horario
    d, b, h = collect_all(paquete)
    datas += d; binaries += b; hiddenimports += h

# Icono de la bandeja y llavero del sistema
hiddenimports += collect_submodules("pystray")
hiddenimports += collect_submodules("keyring.backends")
if WINDOWS:
    hiddenimports += collect_submodules("win32ctypes")          # Administrador de credenciales
else:
    hiddenimports += collect_submodules("secretstorage") + collect_submodules("jeepney")   # llavero GNOME/KDE

a = Analysis(
    [os.path.join(APP, "kiosko_app.py")],
    pathex=[APP],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["matplotlib", "numpy", "pandas", "scipy", "IPython"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="TrigoTV",
    console=False,                       # sin ventana de consola
    icon=os.path.join(APP, "icono.ico" if WINDOWS else "icono.png"),
    version=None,
)

coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="TrigoTV")
