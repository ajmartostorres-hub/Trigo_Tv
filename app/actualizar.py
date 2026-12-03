"""
Actualizar TrigoTV sin reinstalar: se sube desde el panel un paquete «.ttu» (lo crea crear_actualizacion.py en el
ordenador donde se programa) y el programa se pone al día y se reinicia solo.

Cómo funciona
- El paquete es un ZIP con el código del programa (los .py y las páginas .html), un manifest.json con la versión, la
  huella SHA-256 de cada archivo y la clave pública con que se ha firmado, y firma.sig (firma Ed25519 del manifest).
- La primera actualización que se instala FIJA esa clave pública (se enseña su huella antes de instalar). Desde ese
  momento solo se aceptan paquetes firmados con la misma clave: aunque alguien entrara como administrador, no podría
  meter código propio. Para cambiar de clave hay que borrar a mano DATOS/programa/clave_publica.txt en el servidor.
- Se instala en la carpeta de datos (DATOS/programa/actual), no en «Archivos de programa»: no hacen falta permisos
  de administrador del ordenador. Al arrancar, si hay una versión instalada así y es más nueva que la del programa
  instalado, se usa su código en lugar del que trae el programa.
- Se guarda la versión anterior. Si la nueva no llega a arrancar bien dos veces seguidas, se vuelve sola a la
  anterior. También se puede volver a mano desde el panel.
- Lo que NO se puede actualizar así: librerías nuevas (si el paquete importa algo que no está instalado, se rechaza)
  y los archivos rutas.py y actualizar.py del propio programa. Para eso, el instalador completo.
"""
import ast
import base64
import hashlib
import importlib.abc
import importlib.util
import io
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from datetime import datetime
from pathlib import Path

log = logging.getLogger("kiosko")

MAX_PAQUETE = 30 * 1024 * 1024
RE_ARCHIVO = re.compile(r"^[A-Za-z0-9_]{1,60}\.(py|html|png|ico|json|md|txt|csv)$")
NECESARIOS = ["servidor.py", "version.py", "index.html", "admin.html", "login.html", "parte.html", "huelga.html",
              "pantalla_parte.html", "config.json", "icono.png"]
NO_SE_ACTUALIZAN = {"actualizar.py", "rutas.py"}            # se cargan antes de poder cambiarlos
INTENTOS_MAX = 2                                           # arranques fallidos antes de volver a la versión anterior

_activo = {"carpeta": None, "version": None, "base": None}
reiniciador = None          # lo pone el programa: cómo volver a arrancar (por defecto, salir con código 3: systemd)


# ---------------------------------------------------------------- utilidades
def version_tupla(v) -> tuple:
    try:
        return tuple(int(x) for x in str(v).split("."))
    except ValueError:
        return (0,)


def carpeta_programa() -> Path:
    from rutas import DATOS
    c = DATOS / "programa"
    c.mkdir(parents=True, exist_ok=True)
    return c


def _leer_json(ruta: Path, defecto=None):
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except Exception:
        return defecto


def _escribir_json(ruta: Path, datos):
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(ruta)


def huella_clave(clave_b64: str) -> str:
    h = hashlib.sha256(base64.b64decode(clave_b64)).hexdigest()[:16].upper()
    return " ".join(h[i:i + 4] for i in range(0, 16, 4))


def _manifest(carpeta: Path):
    return _leer_json(carpeta / "manifest.json")


# ---------------------------------------------------------------- arranque
class _Buscador(importlib.abc.MetaPathFinder):
    """Hace que «import parte» cargue el parte.py de la versión instalada (antes que el que trae el programa)."""

    def __init__(self, carpeta: Path, nombres):
        self.carpeta, self.nombres = carpeta, set(nombres)

    def find_spec(self, fullname, path, target=None):
        if fullname in self.nombres:
            return importlib.util.spec_from_file_location(fullname, str(self.carpeta / f"{fullname}.py"))
        return None


def activar(contar_arranque=True):
    """Se llama al empezar, antes de importar nada del programa. Devuelve la versión en uso.
    Si hay una versión instalada desde el panel más nueva que la del programa, su código pasa por delante."""
    if _activo["version"]:
        return _activo["version"]
    import version as _v
    base = _v.VERSION
    _activo.update(base=base, version=base)
    try:
        prog = carpeta_programa()
    except Exception:
        return base
    actual = prog / "actual"
    m = _manifest(actual)
    if not m:
        return base
    if version_tupla(m.get("version")) <= version_tupla(base):
        log.info("Actualización: el programa instalado (%s) ya es igual o más nuevo que %s; se usa el instalado",
                 base, m.get("version"))
        return base
    estado = _leer_json(prog / "estado.json", {}) or {}
    if contar_arranque and estado.get("probando"):
        estado["intentos"] = estado.get("intentos", 0) + 1
        if estado["intentos"] > INTENTOS_MAX:
            log.error("Actualización: la versión %s no ha llegado a arrancar bien %d veces: se vuelve a la anterior",
                      m.get("version"), INTENTOS_MAX)
            _volver(prog, motivo=f"la versión {m.get('version')} no arrancaba")
            _activo.update(base=None, version=None)
            return activar(contar_arranque=False)
        _escribir_json(prog / "estado.json", estado)
    nombres = [p.stem for p in actual.glob("*.py") if p.name not in NO_SE_ACTUALIZAN]
    for n in nombres:                                   # por si ya se había importado algo (modo servicio)
        if n in sys.modules and n not in ("__main__",):
            del sys.modules[n]
    sys.meta_path.insert(0, _Buscador(actual, nombres))
    import rutas
    rutas.RECURSOS = actual                              # páginas .html, icono y plantilla de config
    _activo.update(carpeta=actual, version=m.get("version"))
    log.info("Actualización: en uso la versión %s (instalada desde el panel; el programa trae la %s)", m.get("version"), base)
    return m.get("version")


def en_uso():
    return dict(_activo)


def confirmar_cuando_vaya_bien(segundos=60):
    """Si la versión nueva sigue en marcha al cabo de un minuto, se da por buena."""
    def hilo():
        time.sleep(segundos)
        try:
            prog = carpeta_programa()
            e = _leer_json(prog / "estado.json", {}) or {}
            if e.get("probando"):
                e.update(probando=False, intentos=0, confirmada=datetime.now().strftime("%Y-%m-%d %H:%M"))
                _escribir_json(prog / "estado.json", e)
                log.info("Actualización: la versión %s funciona bien", _activo.get("version"))
        except Exception:
            log.exception("Actualización: no se pudo confirmar la versión")
    threading.Thread(target=hilo, daemon=True, name="confirmar-version").start()


def esperar_pid(pid: int, maximo=60):
    """Espera a que termine el proceso anterior (al reiniciar tras una actualización)."""
    fin = time.time() + maximo
    while time.time() < fin:
        if not _pid_vivo(pid):
            return
        time.sleep(0.5)


def _pid_vivo(pid: int) -> bool:
    if sys.platform == "win32":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x00100000 | 0x1000, False, pid)        # SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        try:
            return k.WaitForSingleObject(h, 0) == 0x102             # WAIT_TIMEOUT: sigue vivo
        finally:
            k.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def reiniciar(tras=1.5):
    """Vuelve a arrancar el programa con la versión nueva (en un hilo, para que la respuesta web salga antes)."""
    def hilo():
        time.sleep(tras)
        log.info("Actualización: reiniciando TrigoTV")
        try:
            if reiniciador:
                reiniciador()
        finally:
            os._exit(3)                                    # sin reiniciador (servicio systemd): sale y systemd lo arranca
    threading.Thread(target=hilo, daemon=True, name="reinicio").start()


def lanzar_de_nuevo(orden: list):
    """Reiniciador del programa de escritorio: lanza otra copia que espera a que esta termine."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    subprocess.Popen([*orden, "--segundo-plano", "--esperar-pid", str(os.getpid())], creationflags=flags, close_fds=True)


# ---------------------------------------------------------------- paquetes
def _clave_fijada(prog: Path):
    r = prog / "clave_publica.txt"
    return r.read_text(encoding="utf-8").strip() if r.exists() else None


def _verificar_firma(clave_b64: str, firma: bytes, datos: bytes):
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        from cryptography.exceptions import InvalidSignature
    except ImportError:
        raise ValueError("Falta la librería «cryptography» para comprobar la firma del paquete. Instala una vez "
                         "el programa completo (instalador) de esta versión o una posterior")
    try:
        Ed25519PublicKey.from_public_bytes(base64.b64decode(clave_b64)).verify(firma, datos)
    except (InvalidSignature, ValueError):
        raise ValueError("La firma del paquete no es válida: el archivo está dañado o lo ha modificado alguien")


def _imports(codigo: str):
    try:
        arbol = ast.parse(codigo)
    except SyntaxError as e:
        raise ValueError(f"Error de sintaxis en la línea {e.lineno}: {e.msg}")
    out = set()
    # solo los import del nivel del módulo (fuera de try y de funciones): esos son los que tiene que haber sí o sí;
    # los de dentro de funciones o de try suelen ser opcionales (bandeja del sistema, llavero, Windows…)
    for n in arbol.body:
        if isinstance(n, ast.Import):
            out |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            out.add(n.module.split(".")[0])
    return out


def revisar(contenido: bytes, version_en_uso: str) -> dict:
    """Comprueba un paquete subido y lo deja preparado (DATOS/programa/nueva). No instala nada."""
    if len(contenido) > MAX_PAQUETE:
        raise ValueError("El paquete es demasiado grande")
    try:
        z = zipfile.ZipFile(io.BytesIO(contenido))
    except zipfile.BadZipFile:
        raise ValueError("Ese archivo no es un paquete de actualización de TrigoTV (.ttu)")
    with z:
        nombres = z.namelist()
        if "manifest.json" not in nombres or "firma.sig" not in nombres:
            raise ValueError("Al paquete le falta el manifest o la firma: créalo con crear_actualizacion.py")
        raw = z.read("manifest.json")
        firma = z.read("firma.sig")
        try:
            m = json.loads(raw.decode("utf-8"))
        except Exception:
            raise ValueError("El manifest del paquete está dañado")
        if m.get("programa") != "TrigoTV":
            raise ValueError("Ese paquete no es de TrigoTV")
        clave = str(m.get("clave_publica") or "")
        _verificar_firma(clave, firma, raw)
        prog = carpeta_programa()
        fijada = _clave_fijada(prog)
        if fijada and fijada != clave:
            raise ValueError("Este paquete está firmado con otra clave distinta de la de siempre. Por seguridad no se "
                             "instala. (Si de verdad has cambiado de ordenador o de clave, hay que borrar a mano "
                             "programa/clave_publica.txt en la carpeta de datos del servidor.)")
        version = str(m.get("version") or "")
        if not re.fullmatch(r"\d{4}\.\d{1,2}\.\d{1,2}(\.\d{1,4})?", version):
            raise ValueError("La versión del paquete no es válida")
        if version_tupla(version) <= version_tupla(version_en_uso):
            raise ValueError(f"El paquete es la versión {version} y TrigoTV ya tiene la {version_en_uso} (o una más nueva)")
        archivos = m.get("archivos") or {}
        if not isinstance(archivos, dict) or not archivos:
            raise ValueError("El paquete no trae archivos")
        sobran = [n for n in nombres if n not in archivos and n not in ("manifest.json", "firma.sig")]
        if sobran:
            raise ValueError(f"El paquete trae archivos que no están en su manifest: {', '.join(sobran[:5])}")
        for n in archivos:
            if not RE_ARCHIVO.match(n) or n in NO_SE_ACTUALIZAN:
                raise ValueError(f"Nombre de archivo no permitido en el paquete: {n}")
        faltan = [n for n in NECESARIOS if n not in archivos]
        if faltan:
            raise ValueError(f"Al paquete le faltan archivos del programa: {', '.join(faltan)}")
        datos = {}
        total = 0
        for n, h in archivos.items():
            b = z.read(n)
            total += len(b)
            if total > 100 * 1024 * 1024:
                raise ValueError("El paquete descomprimido es demasiado grande")
            if hashlib.sha256(b).hexdigest() != h:
                raise ValueError(f"El archivo {n} no coincide con su huella: el paquete está dañado")
            datos[n] = b
    # el código: que compile y que no necesite librerías que no están instaladas
    propios = {Path(n).stem for n in datos if n.endswith(".py")} | {Path(n).stem for n in NO_SE_ACTUALIZAN}
    faltan_libs = set()
    for n, b in datos.items():
        if not n.endswith(".py"):
            continue
        try:
            compile(b.decode("utf-8"), n, "exec")
            imps = _imports(b.decode("utf-8"))
        except (SyntaxError, ValueError, UnicodeDecodeError) as e:
            raise ValueError(f"{n}: {e}")
        for mod in imps - propios:
            if mod in sys.builtin_module_names or mod in sys.modules:
                continue
            try:
                if importlib.util.find_spec(mod) is None:
                    faltan_libs.add(mod)
            except (ImportError, ValueError):
                faltan_libs.add(mod)
    opcionales = {"win32api", "winreg", "msvcrt", "ctypes", "gi", "AppKit", "pystray", "secretstorage", "jeepney"}
    faltan_libs -= opcionales
    if faltan_libs:
        raise ValueError("El paquete necesita librerías que este TrigoTV no tiene instaladas (" + ", ".join(sorted(faltan_libs)) +
                         "). Para esta versión hace falta el instalador completo")
    nueva = prog / "nueva"
    shutil.rmtree(nueva, ignore_errors=True)
    nueva.mkdir()
    for n, b in datos.items():
        (nueva / n).write_bytes(b)
    (nueva / "manifest.json").write_bytes(raw)
    return info_paquete(m, nueva_clave=not fijada)


def info_paquete(m, nueva_clave=False) -> dict:
    return {"version": m.get("version"), "fecha": m.get("fecha", ""), "notas": m.get("notas", ""),
            "archivos": len(m.get("archivos") or {}), "huella": huella_clave(m["clave_publica"]) if m.get("clave_publica") else "",
            "clave_nueva": nueva_clave, "autor": m.get("autor", "")}


def pendiente():
    m = _manifest(carpeta_programa() / "nueva")
    return info_paquete(m, nueva_clave=not _clave_fijada(carpeta_programa())) if m else None


def descartar():
    shutil.rmtree(carpeta_programa() / "nueva", ignore_errors=True)


def instalar(autor="") -> dict:
    """Pone la versión preparada como la actual (la de antes pasa a «anterior»). Hay que reiniciar después."""
    prog = carpeta_programa()
    nueva, actual, anterior = prog / "nueva", prog / "actual", prog / "anterior"
    m = _manifest(nueva)
    if not m:
        raise ValueError("No hay ningún paquete preparado: súbelo otra vez")
    if not _clave_fijada(prog):
        (prog / "clave_publica.txt").write_text(m["clave_publica"], encoding="utf-8")
        log.info("Actualización: fijada la clave de firma %s", huella_clave(m["clave_publica"]))
    shutil.rmtree(anterior, ignore_errors=True)
    if actual.is_dir():
        actual.rename(anterior)
    nueva.rename(actual)
    historial = (_leer_json(prog / "estado.json", {}) or {}).get("historial", [])
    historial.append({"version": m["version"], "instalada": datetime.now().strftime("%Y-%m-%d %H:%M"), "por": autor})
    _escribir_json(prog / "estado.json", {"probando": True, "intentos": 0, "historial": historial[-20:]})
    return info_paquete(m)


def _volver(prog: Path, motivo=""):
    """La anterior pasa a ser la actual. Si no hay anterior, se deja de usar la instalada desde el panel y vuelve
    a funcionar el programa tal como se instaló."""
    actual, anterior = prog / "actual", prog / "anterior"
    if not actual.is_dir() and not anterior.is_dir():
        raise ValueError("No hay ninguna versión instalada desde el panel")
    roto = prog / "descartada"
    shutil.rmtree(roto, ignore_errors=True)
    dejada = (_manifest(actual) or {}).get("version")
    if actual.is_dir():
        actual.rename(roto)
    if anterior.is_dir():
        anterior.rename(actual)
    e = _leer_json(prog / "estado.json", {}) or {}
    e.update(probando=False, intentos=0)
    if dejada:                                   # la búsqueda automática no la vuelve a instalar
        e["descartadas"] = sorted(set(e.get("descartadas", [])) | {dejada}, key=version_tupla)[-20:]
    e.setdefault("historial", []).append({"version": (_manifest(actual) or {}).get("version", "del programa"),
                                          "instalada": datetime.now().strftime("%Y-%m-%d %H:%M"), "por": "vuelta atrás: " + motivo})
    _escribir_json(prog / "estado.json", e)


def volver_atras(autor=""):
    _volver(carpeta_programa(), motivo=autor or "a mano")


def resumen() -> dict:
    prog = carpeta_programa()
    e = _leer_json(prog / "estado.json", {}) or {}
    act, ant = _manifest(prog / "actual"), _manifest(prog / "anterior")
    fij = _clave_fijada(prog)
    try:
        import cryptography  # noqa: F401
        cripto = True
    except ImportError:
        cripto = False
    return {"version": _activo.get("version"), "base": _activo.get("base"),
            "instalada_desde_panel": bool(_activo.get("carpeta")),
            "actual": info_paquete(act) if act else None, "anterior": info_paquete(ant) if ant else None,
            "probando": bool(e.get("probando")), "historial": list(reversed(e.get("historial", [])))[:10],
            "huella_fijada": huella_clave(fij) if fij else "", "firma_disponible": cripto, "pendiente": pendiente()}


# ---------------------------------------------------------------- actualización automática desde GitHub
RE_ASSET = re.compile(r"^TrigoTV-actualizacion-(\d{4}\.\d{1,2}\.\d{1,2}(?:\.\d{1,4})?)\.ttu$")
AUTO_DEFECTO = {"activa": False, "repo": "", "modo": "instalar", "hora": "22:00"}


def _http(url, token="", binario=False, maximo=MAX_PAQUETE):
    import urllib.request
    r = urllib.request.Request(url, headers={"User-Agent": "TrigoTV", "Accept": "application/octet-stream" if binario
                                             else "application/vnd.github+json"})
    if token:
        r.add_unredirected_header("Authorization", f"Bearer {token}")    # no se reenvía al servidor de descargas
    with urllib.request.urlopen(r, timeout=60) as resp:
        datos = resp.read(maximo + 1)
    if len(datos) > maximo:
        raise ValueError("La respuesta es demasiado grande")
    return datos


def buscar_en_github(repo: str, token: str = "") -> dict:
    """La versión más nueva publicada en las «Releases» del repositorio (usuario/repositorio), o None."""
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}", repo or ""):
        raise ValueError("El repositorio tiene que ser como usuario/repositorio")
    try:
        rels = json.loads(_http(f"https://api.github.com/repos/{repo}/releases?per_page=15", token).decode("utf-8"))
    except Exception as e:
        codigo = getattr(e, "code", None)
        if codigo == 404:
            raise ValueError("GitHub dice que ese repositorio no existe o es privado (si es privado, pon el token)")
        if codigo == 401:
            raise ValueError("GitHub no acepta el token: revisa que esté bien copiado y no haya caducado")
        if codigo == 403:
            raise ValueError("GitHub no deja entrar: el token no tiene permiso, se ha pasado el límite de consultas "
                             "(espera una hora) o un proxy del centro lo bloquea")
        raise ValueError(f"No se puede conectar con GitHub ({e}). ¿Este ordenador tiene salida a internet?")
    mejor = None
    for rel in rels if isinstance(rels, list) else []:
        if rel.get("draft"):
            continue
        for a in rel.get("assets") or []:
            m = RE_ASSET.match(a.get("name") or "")
            if m and (not mejor or version_tupla(m.group(1)) > version_tupla(mejor["version"])):
                mejor = {"version": m.group(1), "nombre": a["name"], "api": a.get("url"), "directa": a.get("browser_download_url"),
                         "tamano": a.get("size", 0), "notas": (rel.get("body") or "")[:500], "publicada": rel.get("published_at", "")}
    return mejor


def proxima_hora(hhmm: str, desde: datetime = None) -> datetime:
    from datetime import timedelta
    desde = desde or datetime.now()
    h, m = (int(x) for x in hhmm.split(":"))
    t = desde.replace(hour=h, minute=m, second=0, microsecond=0)
    return t if t > desde else t + timedelta(days=1)


class Automatica:
    """Busca cada pocas horas en GitHub; si hay una versión más nueva, la descarga, comprueba la firma y la deja
    preparada. Con el modo «instalar», la instala sola a la hora elegida (y avisa). La PRIMERA vez (sin firma fijada)
    nunca se instala sola: hay que confirmarla en el panel."""

    CADA = 6 * 3600

    def __init__(self, conf, guardar_conf, token, version_en_uso, avisar, antes_de_instalar):
        self.conf, self.guardar_conf, self.token = conf, guardar_conf, token          # conf() → dict; token() → str
        self.version_en_uso, self.avisar, self.antes_de_instalar = version_en_uso, avisar, antes_de_instalar
        self.ya = threading.Event()
        self.ruta = carpeta_programa() / "auto.json"

    def estado(self) -> dict:
        return _leer_json(self.ruta, {}) or {}

    def _guardar(self, **cambios):
        e = self.estado()
        e.update(cambios)
        _escribir_json(self.ruta, e)
        return e

    def comprobar(self, manual=False) -> dict:
        c = {**AUTO_DEFECTO, **(self.conf() or {})}
        ahora = datetime.now().strftime("%Y-%m-%d %H:%M")
        if not c["repo"]:
            raise ValueError("Pon primero el repositorio de GitHub (usuario/repositorio)")
        try:
            r = buscar_en_github(c["repo"], self.token())
        except ValueError as e:
            self._guardar(ultima=ahora, error=str(e), resultado="")
            raise
        en_uso = self.version_en_uso()
        descartadas = set((_leer_json(carpeta_programa() / "estado.json", {}) or {}).get("descartadas", []))
        if not r or version_tupla(r["version"]) <= version_tupla(en_uso):
            return self._guardar(ultima=ahora, error="", resultado=f"Al día: no hay versiones más nuevas que la {en_uso}",
                                 encontrada=None, programada=None)
        if r["version"] in descartadas and not manual:
            return self._guardar(ultima=ahora, error="", resultado=f"La {r['version']} se descartó (no arrancaba o se volvió "
                                 "atrás): no se instala sola. Publica una versión nueva o súbela a mano", programada=None)
        pend = pendiente()
        if not pend or pend.get("version") != r["version"]:
            datos = _http(r["api"], self.token(), binario=True) if self.token() else _http(r["directa"], binario=True)
            revisar(datos, en_uso)                       # firma, huellas, que compile… (si falla, lanza ValueError)
            pend = pendiente()
        primera = pend.get("clave_nueva")
        programada = None
        if c["modo"] == "instalar" and not primera:
            antes = self.estado()                       # si ya estaba programada esta misma versión, se respeta la hora
            if antes.get("programada") and (antes.get("encontrada") or {}).get("version") == r["version"]:
                programada = antes["programada"]
            else:
                programada = proxima_hora(c["hora"]).strftime("%Y-%m-%d %H:%M")
        cuando = (datetime.strptime(programada, "%Y-%m-%d %H:%M").strftime("el %d/%m a las %H:%M") if programada else "")
        e = self._guardar(ultima=ahora, error="", encontrada={k: r[k] for k in ("version", "notas", "publicada")},
                          programada=programada,
                          resultado=(f"Versión {r['version']} descargada y comprobada. " +
                                     ("Es la primera: confírmala tú en el panel (se fija la firma)." if primera else
                                      f"Se instalará sola {cuando}." if programada else
                                      "Pulsa «Instalar y reiniciar» cuando quieras.")))
        if not manual or programada:
            try:
                self.avisar("TrigoTV: hay una versión nueva", e["resultado"] + (f"\n\nQué cambia: {r['notas']}" if r["notas"] else ""))
            except Exception:
                pass
        return e

    def bucle(self):
        while True:
            self.ya.wait(600)
            manual = self.ya.is_set()
            self.ya.clear()
            c = {**AUTO_DEFECTO, **(self.conf() or {})}
            try:
                e = self.estado()
                if c["activa"] and c["repo"]:
                    ultima = e.get("ultima")
                    vencida = not ultima or (datetime.now() - datetime.strptime(ultima, "%Y-%m-%d %H:%M")).total_seconds() > self.CADA
                    if vencida or manual:
                        try:
                            e = self.comprobar(manual=manual)
                        except ValueError as err:
                            log.warning("Actualización automática: %s", err)
                            e = self.estado()
                    prog = e.get("programada")
                    pend = pendiente()
                    if (prog and pend and c["modo"] == "instalar" and not pend.get("clave_nueva")
                            and datetime.now() >= datetime.strptime(prog, "%Y-%m-%d %H:%M")):
                        self._guardar(programada=None, resultado=f"Instalada sola la versión {pend['version']} el "
                                      f"{datetime.now():%d/%m a las %H:%M}")
                        self.antes_de_instalar()
                        instalar("actualización automática (GitHub)")
                        log.info("Actualización automática: instalada la versión %s; se reinicia", pend["version"])
                        try:
                            self.avisar("TrigoTV se ha actualizado", f"Instalada la versión {pend['version']}. Si no arrancase, "
                                        "volverá sola a la anterior.")
                        except Exception:
                            pass
                        reiniciar()
            except Exception:
                log.exception("Actualización automática: error")
