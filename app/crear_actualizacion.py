#!/usr/bin/env python3
"""
Crea un paquete de actualización de TrigoTV (.ttu) para subirlo desde el panel:
Configuración › Actualizar programa.

Uso (en la carpeta del programa, en el ordenador donde se hacen los cambios):
    python crear_actualizacion.py                       versión automática (fecha y hora de ahora)
    python crear_actualizacion.py --notas "Arreglado el informe mensual"
    python crear_actualizacion.py --notas "…" --github usuario/trigotv     y además lo publica en GitHub

Qué hace
- Pone la versión nueva en version.py (año.mes.día.hhmm), así el programa sabe que es más nuevo.
- Mete en el paquete el código (.py), las páginas (.html), el icono y la plantilla de config.
- Lo firma con tu clave privada. La primera vez la crea en
      Windows: %USERPROFILE%\\.trigotv_firma\\clave_privada.pem
      Linux:   ~/.trigotv_firma/clave_privada.pem
  GUÁRDALA Y HAZ COPIA: el servidor solo acepta paquetes firmados con la misma clave que el primero que instaló.
  Si la pierdes, habrá que borrar a mano programa/clave_publica.txt en la carpeta de datos del servidor.
  NUNCA la subas a GitHub ni la metas en el zip del programa.
- Cada actualización va a su propia carpeta nueva dentro de trigotv:
      actualizaciones/2026-12-03 1850 - Fotovoltaica Solar.web/
          TrigoTV-actualizacion-2026.12.03.1850.ttu   ← lo que se sube al servidor (o a GitHub)
          CAMBIOS.txt                                 ← qué cambia, qué archivos y cómo instalarla
          archivos_cambiados/                         ← copia de los archivos que cambian respecto a la anterior
          manifest.json                               ← para comparar con la siguiente

Necesita la librería «cryptography» (pip install cryptography; ya va en requisitos.txt).
"""
import argparse
import base64
import os
import shutil
import getpass
import hashlib
import json
import re
import sys
import zipfile
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CARPETA_CLAVE = Path.home() / ".trigotv_firma"
NO_VAN = {"crear_actualizacion.py", "actualizar.py", "rutas.py"}     # actualizar.py y rutas.py: solo con el instalador
OTROS = ["index.html", "login.html", "admin.html", "parte.html", "pantalla_parte.html", "huelga.html",
         "config.json", "icono.png"]


def clave_privada():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    ruta = CARPETA_CLAVE / "clave_privada.pem"
    if ruta.exists():
        return serialization.load_pem_private_key(ruta.read_bytes(), password=None)
    if clave_ya_publicada():
        sys.exit("\n*** Este ordenador no tiene la clave de firma del centro, y ya se ha publicado con ella desde otro.\n"
                 "    Si se creara una nueva, los servidores rechazarían esta actualización.\n"
                 f"    Copia la carpeta «.trigotv_firma» del ordenador desde el que se publica a:\n    {CARPETA_CLAVE}\n"
                 "    (por un pendrive: es secreta, no la mandes por correo ni la subas a ningún sitio).")
    CARPETA_CLAVE.mkdir(parents=True, exist_ok=True)
    k = Ed25519PrivateKey.generate()
    ruta.write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                     serialization.NoEncryption()))
    try:
        ruta.chmod(0o600)
    except Exception:
        pass
    print(f"\n*** Clave de firma NUEVA creada en {ruta}")
    print("*** Haz una copia en un pendrive y guárdala bien. No la subas a GitHub.\n")
    return k


def huella(pub_b64):
    h = hashlib.sha256(base64.b64decode(pub_b64)).hexdigest()[:16].upper()
    return " ".join(h[i:i + 4] for i in range(0, 16, 4))


def _carpeta_raiz() -> Path:
    return AQUI.parent if AQUI.name.lower() == "app" else AQUI


def _nombre_carpeta(version, notas) -> str:
    v = version.split(".")
    fecha = f"{v[0]}-{int(v[1]):02d}-{int(v[2]):02d}" + (f" {v[3]:0>4}" if len(v) > 3 else "")
    titulo = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", notas or "").strip(" .")[:50].rstrip(" .")
    return fecha + (f" - {titulo}" if titulo else "")


def _anterior(base: Path):
    """manifest.json de la actualización anterior (la carpeta más reciente que lo tenga)."""
    for c in sorted((x for x in base.iterdir() if x.is_dir()), key=lambda x: x.name, reverse=True) if base.is_dir() else []:
        try:
            return c.name, json.loads((c / "manifest.json").read_text(encoding="utf-8"))
        except Exception:
            continue
    return None, None


# lo que nunca puede subirse a GitHub (por si alguien quita algo del .gitignore)
PROHIBIDO = ("datos_centro/", ".venv/", "dist/", "actualizaciones/", "_programa_antiguo/", "usuarios.json", "sesiones.json",
             "profesores.json", "pin_clave.bin", ".credenciales_raices", "credenciales.env", "avisos_claves.json",
             "PRIMER_ACCESO.txt", ".ttu", ".ttv", "horario_penalara.pdf", "clave_privada")


def _git(*args, capturar=False):
    import subprocess
    return subprocess.run(["git", *args], cwd=_carpeta_raiz(), text=True, encoding="utf-8", errors="replace",
                          capture_output=capturar)


def clave_ya_publicada() -> bool:
    """¿Se ha publicado ya con una clave? (el programa la lleva en firma_oficial.py o hay actualizaciones firmadas)"""
    if (AQUI / "firma_oficial.py").exists():
        return True
    base = _carpeta_raiz() / "actualizaciones"
    return base.is_dir() and any(base.glob("*/manifest.json"))


def escribir_firma_oficial(repo=""):
    """firma_oficial.py viaja con el programa: los servidores nuevos ya conocen tu clave (pública) y tu repositorio,
    así las actualizaciones de GitHub se instalan solas desde la primera. Solo se reescribe si cambia."""
    import base64
    from cryptography.hazmat.primitives import serialization
    pub = base64.b64encode(clave_privada().public_key().public_bytes(serialization.Encoding.Raw,
                                                                       serialization.PublicFormat.Raw)).decode()
    ruta = AQUI / "firma_oficial.py"
    antes = ruta.read_text(encoding="utf-8") if ruta.exists() else ""
    repo = repo or repo_de_git() or (re.search(r'REPO = "([^"]*)"', antes) or [None, ""])[1]
    texto = ('"""Clave PÚBLICA con la que se firman las actualizaciones de TrigoTV y repositorio de donde se descargan.\n'
             'La escribe herramientas/crear_actualizacion (no la toques a mano). No es secreta: la privada no sale de tu PC."""\n'
             f'CLAVE = "{pub}"\nREPO = "{repo}"\n')
    if texto != antes:
        ruta.write_text(texto, encoding="utf-8")


RESULTADO = {}          # lo lee herramientas/publicar_app.py (con --resumen-json)


def _resumen(a):
    if getattr(a, "resumen_json", False):
        print("@@RESULTADO " + json.dumps(RESULTADO, ensure_ascii=False), flush=True)


def buscar_gh():
    """El programa gh (GitHub CLI), aunque se acabe de instalar y aún no esté en el PATH."""
    return shutil.which("gh") or next((str(x) for x in (
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "GitHub CLI" / "gh.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "GitHub CLI" / "gh.exe") if x.is_file()), None)


def publicar_release(repo, version, ttu: Path, notas) -> bool:
    """Sube el .ttu a las Releases de GitHub (etiqueta v<versión>): los servidores lo instalan solos."""
    import subprocess
    gh = buscar_gh()
    if not gh:
        print("\nNo encuentro el programa «gh» (GitHub CLI: https://cli.github.com). Publícalo a mano:\n"
              f"  GitHub › {repo} › Releases › Draft a new release › etiqueta v{version} › adjunta {ttu.name}")
        return False
    r = subprocess.run([gh, "release", "create", f"v{version}", str(ttu), "--repo", repo,
                        "--title", f"TrigoTV {version}", "--notes", notas or f"TrigoTV {version}"])
    print("Publicado en GitHub: los servidores lo instalarán solos a la hora elegida." if r.returncode == 0 else
          "No se pudo publicar en GitHub (mira el mensaje de arriba).")
    return r.returncode == 0


def repo_de_git() -> str:
    """«usuario/repositorio» del remoto origin (https://github.com/usuario/repo.git o git@github.com:usuario/repo)."""
    r = _git("remote", "get-url", "origin", capturar=True)
    m = re.search(r"github\.com[:/]([^/\s]+/[^/\s]+?)(?:\.git)?/?$", (r.stdout or "").strip())
    return m.group(1) if m else ""


def subir_codigo(mensaje) -> bool:
    """git add + commit + push del programa, comprobando antes que no se cuela nada privado."""
    if not shutil.which("git"):
        print("\n*** No encuentro Git: no se ha subido el código a GitHub (instálalo con  winget install Git.Git).")
        return False
    r = _git("status", "--porcelain", "--untracked-files=all", capturar=True)
    if r.returncode:
        print("\n*** Esta carpeta no es un repositorio de Git: no se ha subido el código.")
        return False
    cambios = [l[3:].strip().strip('"') for l in r.stdout.splitlines() if l.strip()]
    malos = [c for c in cambios if any(x.lower() in c.lower() for x in PROHIBIDO)]
    if malos:
        print("\n*** NO SE SUBE NADA A GITHUB: hay archivos privados que se colarían:\n    " + "\n    ".join(malos[:15]) +
              "\n    Revisa el .gitignore (o quítalos de la carpeta) y vuelve a intentarlo.")
        return False
    if cambios:
        print(f"\nSubiendo el código a GitHub ({len(cambios)} archivos cambiados)…")
        _git("add", "-A")
        _git("commit", "-q", "-m", mensaje)
    else:
        print("\nEl código ya estaba igual en Git.")
    p = _git("push", "-q")
    if p.returncode:                                    # otro ordenador ha publicado antes: se trae lo suyo y se reintenta
        print("Trayendo antes lo que se publicó desde otro ordenador (git pull)…")
        if _git("pull", "--rebase", "-q").returncode:
            _git("rebase", "--abort")
            print("*** Los cambios de este ordenador chocan con los publicados desde otro. No se ha subido nada:\n"
                  "    pide ayuda o resuélvelo con  git pull  y vuelve a publicar.")
            return False
        p = _git("push", "-q")
    if p.returncode:
        print("*** No se pudo subir el código (git push). Mira el mensaje de arriba.")
        return False
    print("Código subido a GitHub.")
    return True


def main():
    ap = argparse.ArgumentParser(description="Crea un paquete de actualización de TrigoTV (.ttu)")
    ap.add_argument("--notas", default="", help="qué cambia (sale en el panel antes de instalar)")
    ap.add_argument("--version", default="", help="versión a mano (por defecto: año.mes.día.hhmm de ahora)")
    ap.add_argument("--sin-cambios", action="store_true", help="crearla aunque no cambie nada respecto a la anterior")
    ap.add_argument("--no-abrir", action="store_true", help="no abrir la carpeta al terminar (Windows)")
    ap.add_argument("--git", action="store_true", help="además, subir el código a GitHub (git add, commit y push)")
    ap.add_argument("--github", default="", metavar="USUARIO/REPO",
                    help="además, publicarlo como «Release» en ese repositorio de GitHub (necesita el programa gh)")
    ap.add_argument("--solo-release", default="", metavar="CARPETA",
                    help="no crea nada: publica en GitHub el .ttu que ya está en esa carpeta de actualizaciones")
    ap.add_argument("--resumen-json", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args()
    try:
        from cryptography.hazmat.primitives import serialization
    except ImportError:
        sys.exit("Falta la librería cryptography: ejecuta  pip install cryptography")

    if a.github == "auto":
        a.github = repo_de_git()
        if not a.github:
            print("*** No sé cuál es tu repositorio de GitHub (git remote origin): la versión no se publicará en Releases.")
    if a.solo_release:
        c = Path(a.solo_release)
        c = c if c.is_absolute() else _carpeta_raiz() / "actualizaciones" / c
        ttus = sorted(c.glob("TrigoTV-actualizacion-*.ttu"))
        if not ttus or not a.github:
            sys.exit("No encuentro el .ttu en esa carpeta o no sé cuál es el repositorio de GitHub.")
        m = json.loads((c / "manifest.json").read_text(encoding="utf-8")) if (c / "manifest.json").exists() else {}
        ver = m.get("version") or re.search(r"(\d{4}\.\d+\.\d+(?:\.\d+)?)\.ttu$", ttus[-1].name).group(1)
        RESULTADO.update(version=ver, carpeta=str(c), release=publicar_release(a.github, ver, ttus[-1], a.notas or m.get("notas", "")))
        _resumen(a)
        sys.exit(0 if RESULTADO["release"] else 1)
    version = a.version or datetime.now().strftime("%Y.%m.%d.%H%M")
    if not re.fullmatch(r"\d{4}\.\d{1,2}\.\d{1,2}(\.\d{1,4})?", version):
        sys.exit("Versión no válida (tiene que ser como 2026.11.27 o 2026.11.27.1805)")
    escribir_firma_oficial(a.github)
    archivos = sorted(p for p in AQUI.glob("*.py") if p.name not in NO_VAN) + [AQUI / n for n in OTROS]
    faltan = [p.name for p in archivos if not p.exists()]
    if faltan:
        sys.exit("Faltan archivos: " + ", ".join(faltan))
    for p in archivos:                                  # que compile antes de enviarlo
        if p.suffix == ".py":
            compile(p.read_text(encoding="utf-8"), p.name, "exec")

    # qué cambia respecto a la actualización anterior (version.py cambia siempre: no cuenta)
    base = _carpeta_raiz() / "actualizaciones"
    nombre_ant, man_ant = _anterior(base)
    ahora_h = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in archivos if p.name != "version.py"}
    antes_h = {k: v for k, v in ((man_ant or {}).get("archivos") or {}).items() if k != "version.py"}
    nuevos = sorted(n for n in ahora_h if n not in antes_h)
    cambiados = sorted(n for n in ahora_h if n in antes_h and ahora_h[n] != antes_h[n])
    quitados = sorted(n for n in antes_h if n not in ahora_h)
    if man_ant and not (nuevos or cambiados or quitados) and not a.sin_cambios:
        if a.git:                                       # sin cambios en el programa: se sube solo el resto (manual…)
            print(f"El programa no ha cambiado desde la última actualización ({nombre_ant}): no se crea ninguna nueva.")
            RESULTADO.update(sin_cambios=True, codigo=subir_codigo(a.notas or "Cambios en la documentación"))
            _resumen(a)
            sys.exit(0 if RESULTADO["codigo"] else 1)
        sys.exit(f"No ha cambiado nada desde la última actualización ({nombre_ant}). No se crea ninguna nueva.\n"
                 "(Si de verdad quieres repetirla, añade --sin-cambios.)")
    if man_ant and not a.version and str(man_ant.get("version", "")) >= version:
        sys.exit(f"La última actualización ya es la versión {man_ant.get('version')}: espera un minuto y vuelve a intentarlo "
                 "(cada versión tiene que ser más nueva que la anterior).")
    carpeta = base / _nombre_carpeta(version, a.notas)
    if carpeta.exists():
        sys.exit(f"Ya existe la carpeta {carpeta}. Espera un minuto (la versión lleva la hora) o pon otra --version.")

    vpy = AQUI / "version.py"
    texto = vpy.read_text(encoding="utf-8")
    vpy.write_text(re.sub(r'VERSION = "[^"]*"', f'VERSION = "{version}"', texto), encoding="utf-8")

    k = clave_privada()
    pub = base64.b64encode(k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    manifest = {"programa": "TrigoTV", "version": version, "fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "notas": a.notas[:500], "autor": getpass.getuser(), "clave_publica": pub,
                "archivos": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in archivos}}
    raw = json.dumps(manifest, ensure_ascii=False, indent=1).encode("utf-8")
    firma = k.sign(raw)

    carpeta.mkdir(parents=True)
    salida = carpeta / f"TrigoTV-actualizacion-{version}.ttu"
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", raw)
        z.writestr("firma.sig", firma)
        for p in archivos:
            z.write(p, p.name)
    (carpeta / "manifest.json").write_bytes(raw)
    copia = carpeta / "archivos_cambiados"
    for n in (nuevos + cambiados) if man_ant else []:   # la primera lleva todo: no hace falta copia aparte
        copia.mkdir(exist_ok=True)
        shutil.copy2(AQUI / n, copia / n)
    lineas = [f"TrigoTV {version}", f"Creada el {manifest['fecha']} por {manifest['autor']}", "",
              "QUÉ CAMBIA", f"  {a.notas or '(sin notas)'}", ""]
    if man_ant:
        lineas += [f"ARCHIVOS (respecto a la anterior: {nombre_ant})"]
        lineas += [f"  nuevo:      {n}" for n in nuevos] + [f"  cambiado:   {n}" for n in cambiados]
        lineas += [f"  quitado:    {n}" for n in quitados]
        if not (nuevos or cambiados or quitados):
            lineas += ["  (ninguno: misma versión del programa)"]
        lineas += ["  (copia de los nuevos y cambiados en «archivos_cambiados»)"]
    else:
        lineas += ["ARCHIVOS", f"  Primera actualización: van los {len(archivos)} archivos del programa."]
    lineas += ["", "CÓMO INSTALARLA EN EL SERVIDOR",
               f"  TrigoTV › Configuración › Actualizar programa › subir {salida.name} › Instalar.",
               "  (o publicarla en GitHub: el servidor la instala sola a la hora elegida)", "",
               f"Firma: {huella(pub)}  (tiene que ser la misma que la del servidor)"]
    (carpeta / "CAMBIOS.txt").write_text("\n".join(lineas) + "\n", encoding="utf-8")
    print(f"\nActualización lista en: {carpeta}")
    print(f"  {salida.name}  ({salida.stat().st_size // 1024} KB, {len(archivos)} archivos)")
    if man_ant:
        print(f"  Cambian {len(nuevos) + len(cambiados)} archivos respecto a {nombre_ant}" +
              (f" ({', '.join((nuevos + cambiados)[:8])}{'…' if len(nuevos + cambiados) > 8 else ''})" if nuevos or cambiados else ""))
    print(f"Versión {version} · firma {huella(pub)}")
    RESULTADO.update(version=version, carpeta=str(carpeta), ttu=str(salida), firma=huella(pub),
                     cambiados=nuevos + cambiados, quitados=quitados)
    if a.git:                                           # primero el código (con la versión nueva) y luego la versión
        RESULTADO["codigo"] = subir_codigo(f"{a.notas or 'Actualización'} (versión {version})")
    if a.github:
        RESULTADO["release"] = publicar_release(a.github, version, salida, a.notas)
    else:
        print("Súbelo en TrigoTV › Configuración › Actualizar programa, o publícalo con --github usuario/repo.")
    if sys.platform == "win32" and not a.no_abrir:
        try:
            os.startfile(carpeta)                       # abre la carpeta en el Explorador
        except Exception:
            pass
    _resumen(a)


if __name__ == "__main__":
    main()
