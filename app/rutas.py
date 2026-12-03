r"""
Dónde están las cosas.

RECURSOS  archivos que vienen con el programa (páginas HTML, plantilla de config).
          De solo lectura cuando está instalado (Archivos de programa, /opt).
DATOS     lo que el programa escribe: config.json, usuarios, sesiones, la agenda
          descargada, el registro... Va en la carpeta del usuario:
            Windows: %APPDATA%\\TrigoTV
            Linux:   ~/.local/share/trigotv
          Si se ejecuta como script (TrigoTV.bat), en «datos_centro», al lado de la
          carpeta «app» donde está el código:
            trigotv\app\           el programa (.py, .html, iconos)
            trigotv\datos_centro\  los datos del centro
          Las instalaciones antiguas, que guardaban los datos sueltos junto al código, se
          ordenan solas la primera vez que arrancan.
          Se puede forzar otra carpeta con la variable KIOSKO_DATOS.
"""
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

CONGELADO = getattr(sys, "frozen", False)          # True dentro del .exe / .deb (PyInstaller)
RECURSOS = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
# carpeta del programa base (rutas.py no se actualiza desde el panel, así que esta no cambia aunque
# RECURSOS pase a apuntar a una versión instalada desde el panel)
PROGRAMA = RECURSOS
# carpeta «trigotv» que lo contiene todo: si el código está en «app», la de encima
RAIZ = PROGRAMA.parent if PROGRAMA.name.lower() == "app" else PROGRAMA
SUBCARPETA = "datos_centro"

# Lo que TrigoTV escribe (y antes se guardaba suelto junto al código). Se mueve a datos_centro.
DATOS_SUELTOS = [
    "usuarios.json", "sesiones.json", "PRIMER_ACCESO.txt", "profesores.json", "pin_clave.bin",
    ".credenciales_raices", "credenciales.env", "avisos_claves.json", "cuadrante.json", "horario.json",
    "franjas.json", "puesta.json", "parte_ajustes.json", "huelgas.json", "guardias.json", "guardias_original.bin",
    "apariencia.json", "pantallas.json", "noticias_centro.json", "eventos_centro.json", "convocatorias.json",
    "enviados.json", "navegador_sesion.json", "kiosko.log", "kiosko.log.1", "kiosko.log.2", "kiosko.log.3",
    "partes", "informes", "datos", "entrada", "navegador", "programa", "medios", "huelgas",
]
# config.json es a la vez la configuración del centro y la plantilla del programa: se COPIA (no se mueve)
COPIAR = ["config.json"]


def carpeta_usuario() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "TrigoTV"
    base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return Path(base) / "trigotv"


def _avisar(texto):
    try:
        print(texto, file=sys.stderr)
    except Exception:
        pass
    try:
        with open(RAIZ / "ordenar_datos.log", "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {texto}\n")
    except Exception:
        pass


def ordenar_datos_sueltos(raiz: Path, destino: Path) -> bool:
    """Mueve los datos que estaban sueltos en la carpeta del programa a «datos_centro». Todo o nada: si algo no se
    puede mover (por ejemplo, porque TrigoTV sigue abierto), se deja todo como estaba y se sigue usando la raíz."""
    sueltos = [n for n in DATOS_SUELTOS if (raiz / n).exists()]
    if not any(n in sueltos for n in ("usuarios.json", "profesores.json", "partes", "datos")):
        return True                                   # instalación nueva o ya ordenada: nada que hacer
    temporal = raiz / (SUBCARPETA + ".nuevo")
    shutil.rmtree(temporal, ignore_errors=True)
    temporal.mkdir()
    movidos = []
    try:
        for n in sueltos:
            shutil.move(str(raiz / n), str(temporal / n))
            movidos.append(n)
        for n in COPIAR:
            if (raiz / n).exists():
                shutil.copy2(raiz / n, temporal / n)
        (temporal / "LEEME.txt").write_text(
            "Datos del centro de TrigoTV (usuarios, profesorado, horarios, partes, copias...).\n"
            "No los subas a GitHub ni los compartas. Para pasarlos a otro ordenador, usa una copia de\n"
            "seguridad (.ttv) desde Configuración › Copias.\n", encoding="utf-8")
        temporal.rename(destino)
    except Exception as e:
        for n in reversed(movidos):                   # vuelta atrás: todo a su sitio
            try:
                shutil.move(str(temporal / n), str(raiz / n))
            except Exception:
                pass
        shutil.rmtree(temporal, ignore_errors=True)
        _avisar(f"No se han podido ordenar los datos en {SUBCARPETA} ({e}). ¿Está TrigoTV abierto? "
                "Se siguen usando donde estaban; se volverá a intentar en el próximo arranque.")
        return False
    _avisar(f"Datos del centro ordenados en {destino} ({len(movidos)} elementos).")
    return True


def _datos() -> Path:
    if os.environ.get("KIOSKO_DATOS"):
        return Path(os.environ["KIOSKO_DATOS"])
    if CONGELADO:
        return carpeta_usuario()
    destino = RAIZ / SUBCARPETA
    if destino.is_dir():
        return destino
    if ordenar_datos_sueltos(RAIZ, destino):
        return destino
    return RAIZ


DATOS = _datos()
DATOS.mkdir(parents=True, exist_ok=True)
