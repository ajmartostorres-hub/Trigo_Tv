"""
Ordena una carpeta de TrigoTV antigua (todo suelto) en:

  trigotv\\
    TrigoTV.bat               lo único que se usa con doble clic
    app\\                     el programa (.py, .html, iconos)
    datos_centro\\            los datos del centro
    herramientas\\            actualizaciones, compilar, librerías
    docs\\                    el manual

No borra nada tuyo: el código viejo de la raíz se guarda en «_programa_antiguo» (cuando veas que todo va bien,
puedes borrar esa carpeta). Solo se borran las cachés que Python vuelve a crear solo (__pycache__, build).
Lo lanza solo TrigoTV.bat si ve la carpeta a la antigua (con TrigoTV cerrado).
"""
import json
import shutil
import socket
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
APP = RAIZ / "app"
HERR = RAIZ / "herramientas"
ANTIGUO = RAIZ / "_programa_antiguo"
# lo que pasa a ser de «herramientas»
A_HERRAMIENTAS = {"TrigoTV.spec", "instalador_windows.iss", "compilar_linux.sh", "trigotv.service",
                  "credenciales.env.ejemplo", "instalar_dependencias.bat", "crear_actualizacion.bat",
                  "compilar_windows.bat", "requisitos.txt", "ordenar_carpeta.bat"}
A_DOCS = {"COMPILAR.md", "ESTRUCTURA.md"}
SUSTITUIDOS = {"iniciar_trigotv.bat": "TrigoTV.bat"}          # ya no hace falta: lo hace TrigoTV.bat
CACHES = ["__pycache__", "build"]


def salir(texto):
    print("\n*** " + texto)
    print("*** No se ha cambiado nada de la carpeta.")
    sys.exit(1)


def trigotv_abierto() -> bool:
    puertos = {8080}
    for c in (RAIZ / "datos_centro" / "config.json", RAIZ / "config.json"):
        try:
            puertos.add(int(json.loads(c.read_text(encoding="utf-8")).get("puerto") or 8080))
        except Exception:
            pass
    for p in puertos:
        try:
            with socket.create_connection(("127.0.0.1", p), timeout=0.5):
                return True
        except OSError:
            pass
    return False


def main():
    print("Ordenando", RAIZ)
    if not (APP / "kiosko_app.py").exists() or not (APP / "rutas.py").exists():
        salir("No encuentro la carpeta «app» con el programa nuevo.")
    if trigotv_abierto():
        salir("TrigoTV está abierto. Ciérralo (icono de la bandeja › Salir) y vuelve a ejecutar ordenar_carpeta.bat.")

    # 1. Datos del centro → datos_centro (lo hace el propio programa nuevo al cargarse; todo o nada)
    sys.path.insert(0, str(APP))
    import rutas
    if rutas.DATOS.resolve() != (RAIZ / "datos_centro").resolve():
        salir("No se han podido pasar los datos a «datos_centro» (¿algún archivo abierto?). Mira ordenar_datos.log.")
    if (RAIZ / "config.json").exists() and not (rutas.DATOS / "config.json").exists():
        shutil.copy2(RAIZ / "config.json", rutas.DATOS / "config.json")
    print("  ✓ Datos del centro en datos_centro")

    # 2. Código viejo de la raíz → _programa_antiguo (solo lo que ya está en app/ o herramientas/)
    movidos, quedan = [], []
    for p in sorted(RAIZ.iterdir()):
        n = p.name
        es_codigo = p.suffix.lower() in (".py", ".html") or n in ("icono.png", "icono.ico", "iconos", "config.json")
        if n in A_HERRAMIENTAS:
            nuevo = HERR / n
            if n == "ordenar_carpeta.bat":
                nuevo = HERR / "ordenar_carpeta.py"
        elif n in A_DOCS:
            nuevo = RAIZ / "docs" / n
        elif n in SUSTITUIDOS:
            nuevo = RAIZ / SUSTITUIDOS[n]
        elif es_codigo:
            nuevo = APP / n
        else:
            continue
        if not nuevo.exists():
            quedan.append(n)
            continue
        ANTIGUO.mkdir(exist_ok=True)
        destino = ANTIGUO / n
        if destino.exists():
            shutil.rmtree(destino) if destino.is_dir() else destino.unlink()
        shutil.move(str(p), str(destino))
        movidos.append(n)
    if movidos:
        (ANTIGUO / "LEEME.txt").write_text(
            "Copia del programa tal como estaba antes de ordenar la carpeta.\n"
            "El programa que se usa ahora está en la carpeta «app».\n"
            "Cuando hayas comprobado que TrigoTV funciona bien, puedes borrar esta carpeta entera.\n",
            encoding="utf-8")
    print(f"  ✓ {len(movidos)} archivos del programa antiguo guardados en _programa_antiguo")

    # 3. Cachés que se regeneran solas
    for n in CACHES:
        shutil.rmtree(RAIZ / n, ignore_errors=True)
    for c in APP.rglob("__pycache__"):
        shutil.rmtree(c, ignore_errors=True)

    print("\nLa carpeta queda así:")
    for p in sorted(RAIZ.iterdir(), key=lambda x: (x.is_file(), x.name.lower())):
        if p.name.startswith(".") and p.name != ".venv":
            continue
        print("   ", p.name + ("\\" if p.is_dir() else ""))
    if quedan:
        print("\nHe dejado donde estaban (no son del programa o no sé dónde van):", ", ".join(quedan))
    import subprocess
    if sys.platform == "win32" and (RAIZ / ".venv").is_dir():
        subprocess.run(["attrib", "+h", str(RAIZ / ".venv")], capture_output=True)
    print("\nLISTO. Abre TrigoTV con " + ("TrigoTV.bat" if sys.platform == "win32" else "./TrigoTV.sh"))


if __name__ == "__main__":
    main()
