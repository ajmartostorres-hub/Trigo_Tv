#!/usr/bin/env python3
"""
Servidor de TrigoTV (IES Felipe Trigo, Móstoles) — en actualización constante.

Hace cuatro cosas a la vez:
  1. Sirve la página del kiosko (index.html + datos/).
  2. Vigila el Principal.jsp: en cuanto el programa de descarga lo sobrescribe,
     regenera datos/eventos.json.
  3. Descarga las noticias de la web configurada cada N minutos
     (RSS/Atom, o la página HTML si no tiene RSS).
  4. Avisa a las pantallas al instante (Server-Sent Events) cuando cambia algo,
     y las recarga solas si se modifica index.html.
  5. Protege todo con inicio de sesión (administradores y usuarios normales),
     para poder abrirlo al exterior.

Opcionalmente, ejecuta también el programa que descarga el .jsp cada N minutos.

Solo usa la biblioteca estándar de Python 3.9+.
Uso:
  python3 servidor.py                                  arranca el servidor
  python3 servidor.py --crear-usuario NOMBRE [--admin] crea un usuario (pide la contraseña)
  python3 servidor.py --cambiar-clave NOMBRE           cambia la contraseña de un usuario
"""
import argparse
import collections
import email.utils
import getpass
import html
import ipaddress
import base64
import io
import json
import logging
import os
import queue
import re
import secrets
import shlex
import shutil
import ssl
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
if __name__ == "__main__" and not os.environ.get("TRIGOTV_SIN_ACTUALIZAR"):
    # modo servicio (python3 servidor.py): antes de nada, si hay una versión instalada desde el panel, se usa esa
    import actualizar as _act  # noqa: E402
    if _act.activar() != _act.en_uso()["base"]:
        import importlib  # noqa: E402
        importlib.import_module("servidor").main()
        sys.exit(0)
from rutas import DATOS as DIR, RECURSOS  # noqa: E402
import extraer_eventos  # noqa: E402
from autenticacion import Bloqueos, Sesiones, Usuarios  # noqa: E402
import contenido  # noqa: E402
import codigo2fa  # noqa: E402
import guardias as mod_guardias  # noqa: E402
import tiempo as mod_tiempo  # noqa: E402
import solar as mod_solar  # noqa: E402
import parte as mod_parte  # noqa: E402
import avisos as mod_avisos  # noqa: E402
import informes as mod_informes  # noqa: E402
import perfiles as mod_perfiles  # noqa: E402
import sonido as mod_sonido  # noqa: E402
import sorpresas as mod_sorpresas  # noqa: E402
import huelgas as mod_huelgas  # noqa: E402
import horario as mod_horario  # noqa: E402
import copias as mod_copias  # noqa: E402
import actualizar as mod_actualizar  # noqa: E402
import qr as mod_qr  # noqa: E402
import puesta as mod_puesta  # noqa: E402

from version import VERSION  # noqa: E402  (la pone crear_actualizacion.py)
DESTINOS_LOGIN = ("/parte", "/huelga", "/admin")      # tras iniciar sesión se vuelve a la página que se pedía
ENLACES_TABLET = {}                                  # código de un solo uso → {destino, expira, por}
TABLET_DIAS = 400                                    # una tablet preparada con el QR no vuelve a pedir contraseña

DATOS = DIR / "datos"
DATOS.mkdir(parents=True, exist_ok=True)

CONFIG_POR_DEFECTO = {
    "puerto": 8080,
    "archivo_jsp": "entrada/Principal.jsp",
    "comprobar_jsp_cada_seg": 5,
    "comando_descarga_jsp": "",
    "descargar_jsp_cada_min": 15,
    "url_noticias": "",
    "noticias_cada_min": 15,
    "max_noticias": 12,
    "max_subida_mb": 200,
    # --- acceso ---
    "duracion_sesion_horas": 12,
    "recordar_sesion_dias": 30,
    "redes_pantalla": [],
    "https_certificado": "",
    "https_clave": "",
    "detras_de_proxy_https": False,
}

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-7s %(message)s", datefmt="%d/%m %H:%M:%S")
log = logging.getLogger("kiosko")


class RegistroReciente(logging.Handler):
    """Guarda las últimas líneas del registro para verlas en el panel de administración."""
    def __init__(self, n=300):
        super().__init__()
        self.lineas = collections.deque(maxlen=n)
        self.setFormatter(logging.Formatter("%(asctime)s  %(levelname)-7s %(message)s", "%d/%m %H:%M:%S"))

    def emit(self, record):
        self.lineas.append(self.format(record))


registro = RegistroReciente()
log.addHandler(registro)

# Para forzar una actualización desde el panel sin esperar al siguiente ciclo
ev_descarga = threading.Event()
ev_noticias = threading.Event()


def cargar_config() -> dict:
    ruta = DIR / "config.json"
    cfg = dict(CONFIG_POR_DEFECTO)
    if ruta.exists():
        cfg.update(json.loads(ruta.read_text(encoding="utf-8")))
    else:
        plantilla = RECURSOS / "config.json"
        if plantilla.exists() and plantilla.resolve() != ruta.resolve():
            cfg.update(json.loads(plantilla.read_text(encoding="utf-8")))
        ruta.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
        log.info("Creado %s", ruta)
    return cfg


def preparar_datos():
    """Crea los JSON iniciales si aún no existen (primera ejecución)."""
    ahora = datetime.now().isoformat(timespec="seconds")
    if not (DATOS / "eventos.json").exists():
        guardar_json(DATOS / "eventos.json", {"actualizado": "", "eventos": []})
    if not (DATOS / "noticias.json").exists():
        guardar_json(DATOS / "noticias.json", {"actualizado": ahora, "noticias": [{
            "titulo": "Aún no hay noticias", "fecha": ahora[:10], "imagen": "",
            "resumen": "Configura la web de noticias (url_noticias en config.json) y aparecerán aquí."}]})


def guardar_json(ruta: Path, datos: dict):
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(ruta)


# ======================================================================
#  Avisos en tiempo real a las pantallas (Server-Sent Events)
# ======================================================================
class Avisador:
    def __init__(self):
        self._clientes: set[queue.Queue] = set()
        self._lock = threading.Lock()

    def suscribir(self) -> queue.Queue:
        q = queue.Queue(maxsize=50)
        with self._lock:
            self._clientes.add(q)
        return q

    def baja(self, q):
        with self._lock:
            self._clientes.discard(q)

    def enviar(self, tipo: str):
        with self._lock:
            for q in list(self._clientes):
                try:
                    q.put_nowait(tipo)
                except queue.Full:
                    pass

    @property
    def conectadas(self):
        return len(self._clientes)


avisador = Avisador()
estado = {"arranque": datetime.now().isoformat(timespec="seconds"), "eventos": None, "noticias": None, "descarga_jsp": None}


# ======================================================================
#  1) Eventos: vigilar el .jsp
# ======================================================================
def procesar_jsp(ruta: Path) -> bool:
    try:
        html_jsp = ruta.read_text(encoding="utf-8", errors="replace")
        eventos = extraer_eventos.filtrar(extraer_eventos.extraer(html_jsp))
    except Exception as e:
        log.warning("No se pudo leer %s: %s", ruta.name, e)
        estado["eventos"] = {"ok": False, "error": str(e), "cuando": datetime.now().isoformat(timespec="seconds")}
        return False
    destino = DATOS / "eventos.json"
    anterior = json.loads(destino.read_text(encoding="utf-8")).get("eventos") if destino.exists() else None
    guardar_json(destino, {"actualizado": datetime.now().isoformat(timespec="seconds"), "eventos": eventos})
    estado["eventos"] = {"ok": True, "total": len(eventos), "cuando": datetime.now().isoformat(timespec="seconds")}
    if eventos != anterior:
        log.info("Eventos actualizados: %d", len(eventos))
        avisador.enviar("eventos")
    return True


ev_jsp_nuevo = threading.Event()     # la descarga avisa en cuanto termina: no hay que esperar a la siguiente comprobación


def hilo_vigilar_jsp(cfg):
    ruta = (DIR / cfg["archivo_jsp"]).resolve()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    log.info("Vigilando %s", ruta)
    ultima = None
    while True:
        try:
            mt = ruta.stat().st_mtime_ns
            if mt != ultima:
                time.sleep(1)  # dar tiempo a que termine de escribirse
                if ruta.stat().st_mtime_ns == mt:
                    procesar_jsp(ruta)
                    ultima = mt
        except FileNotFoundError:
            if ultima is not None:
                log.warning("Ha desaparecido %s (se mantienen los últimos eventos)", ruta.name)
            ultima = None
        except Exception:
            log.exception("Error vigilando el .jsp")
        if ev_jsp_nuevo.wait(cfg["comprobar_jsp_cada_seg"]):
            ev_jsp_nuevo.clear()


# Se activa cuando no hay credenciales de Raíces (p. ej. tras "Cerrar sesión de Raíces")
pausa_descarga = threading.Event()


def ejecutar_descarga(cfg) -> bool:
    cmd = cfg["comando_descarga_jsp"]
    orden = cmd if isinstance(cmd, list) else shlex.split(cmd)
    # «python3 descargar_jsp.py»: el .py está junto al código (se ejecuta con cwd en la carpeta de datos)
    orden = [str(BASE / a) if a.endswith(".py") and not Path(a).is_absolute() and (BASE / a).exists() else a for a in orden]
    extra = {"creationflags": 0x08000000} if sys.platform == "win32" else {}   # CREATE_NO_WINDOW
    try:
        r = subprocess.run(orden, cwd=DIR, capture_output=True, text=True, timeout=1800,   # incluye esperar el código 2FA
                           encoding="utf-8", errors="replace", **extra)
        ok = r.returncode == 0
        if ok:
            ev_jsp_nuevo.set()
        (log.info if ok else log.warning)("Descarga del .jsp %s (código %d)", "correcta" if ok else "FALLIDA", r.returncode)
        motivo = ""
        if not ok:
            salida = (r.stdout or "") + (r.stderr or "")
            errores = [l.split("ERROR:", 1)[1].strip() for l in salida.splitlines() if "ERROR:" in l]
            if errores:
                motivo = errores[-1]
            elif salida.strip():
                motivo = salida.strip().splitlines()[-1]
            if motivo:
                log.warning("Motivo: %s", motivo[-300:])
        estado["descarga_jsp"] = {"ok": ok, "codigo": r.returncode, "error": motivo,
                                  "cuando": datetime.now().isoformat(timespec="seconds")}
        return ok
    except Exception as e:
        log.warning("No se pudo ejecutar el programa de descarga: %s", e)
        estado["descarga_jsp"] = {"ok": False, "error": str(e), "cuando": datetime.now().isoformat(timespec="seconds")}
        return False


# Intervalos que se pueden elegir desde Administración (minutos): de 15 min a 24 h
INTERVALOS_RAICES = (15, 30, 60, 120, 240, 480, 720, 1440)
programa = {"cada_min": None, "proxima": None, "en_curso": False, "ultima_manual": 0.0, "_inicio": None,
            "freno_2fa": None, "_pedida": False}


RUTA_FRENO = DIR / "entrada" / "freno_2fa.txt"     # el freno se recuerda aunque se reinicie el ordenador


def _poner_freno(valor):
    programa["freno_2fa"] = valor
    try:
        if valor:
            RUTA_FRENO.parent.mkdir(parents=True, exist_ok=True)
            RUTA_FRENO.write_text(valor, encoding="utf-8")
        else:
            RUTA_FRENO.unlink(missing_ok=True)
    except OSError:
        pass


def _es_fallo_2fa() -> bool:
    d = estado.get("descarga_jsp") or {}
    return not d.get("ok") and "verificaci" in (d.get("error") or "").lower()


def hilo_descargar_jsp(cfg):
    """Ejecuta periódicamente el programa que descarga el .jsp.
    Si se cambia el intervalo desde Administración, la próxima descarga se recalcula al momento.
    Freno del código de verificación: si Raíces pide el código (SMS) y nadie lo introduce, las descargas
    AUTOMÁTICAS se paran (si no, cada intento manda otro SMS). Solo vuelve a intentarlo cuando alguien pulsa
    «Actualizar ahora» en Administración o en el programa."""
    try:
        programa["freno_2fa"] = RUTA_FRENO.read_text(encoding="utf-8").strip() or None
        if programa["freno_2fa"]:
            log.warning("Raíces: descargas automáticas en pausa desde %s (pidió el código y nadie lo metió). "
                        "Pulsa «Actualizar ahora» para reintentar.", programa["freno_2fa"])
    except OSError:
        pass
    while True:
        inicio = programa["_inicio"] = time.time()
        pedida, programa["_pedida"] = programa["_pedida"], False
        if pausa_descarga.is_set():
            programa["en_curso"] = False
            estado["descarga_jsp"] = {"ok": False, "error": "en pausa: faltan las credenciales de Raíces",
                                      "cuando": datetime.now().isoformat(timespec="seconds")}
        elif programa["freno_2fa"] and not pedida:
            programa["en_curso"] = False            # frenada: no se intenta (no se manda otro SMS)
        else:
            programa["en_curso"] = True
            try:
                ok = ejecutar_descarga(cfg)
            finally:
                programa["en_curso"] = False
            if ok:
                if programa["freno_2fa"]:
                    log.info("Raíces: descarga correcta; se reanudan las descargas automáticas")
                _poner_freno(None)
            elif _es_fallo_2fa():
                _poner_freno(datetime.now().isoformat(timespec="seconds"))
                log.warning("Raíces pidió el código de verificación y nadie lo introdujo: descargas automáticas en pausa "
                            "para no mandar más SMS. Pulsa «Actualizar ahora» cuando tengas el móvil a mano.")
        # espera hasta la próxima, en tramos cortos para notar cambios de intervalo
        while not ev_descarga.is_set():
            proxima = inicio + cfg["descargar_jsp_cada_min"] * 60
            programa["cada_min"] = cfg["descargar_jsp_cada_min"]
            programa["proxima"] = datetime.fromtimestamp(proxima).isoformat(timespec="seconds")
            restante = proxima - time.time()
            if restante <= 0:
                break
            ev_descarga.wait(min(restante, 20))
        if ev_descarga.is_set():
            programa["_pedida"] = True              # la ha pedido alguien (botón) o se cambió el intervalo
        ev_descarga.clear()


def ip_local() -> str:
    """IP de este ordenador en la red del centro (la que deben poner los otros ordenadores)."""
    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))           # no se envía nada: solo elige la interfaz de salida
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def guardar_config_claves(cambios: dict):
    """Escribe solo esas claves en config.json, respetando el resto del archivo."""
    ruta = DIR / "config.json"
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    except Exception:
        datos = {}
    datos.update(cambios)
    guardar_json(ruta, datos)


REPO_OFICIAL = "ajmartostorres-hub/Trigo_Tv"


CADA_ACT = (10, 30, 60, 180, 360)            # cada cuántos minutos se mira GitHub


def conf_auto(c: dict) -> dict:
    """Lo que ve el programador de actualizaciones (actualizar.py, que no se actualiza solo). El modo «ya» (instalar en
    cuanto se publique, a cualquier hora) se le pasa como «instalar» a la hora del minuto siguiente."""
    c = dict(c)
    if c.get("modo") == "ya":
        from datetime import timedelta
        c.update(modo="instalar", hora=(datetime.now() + timedelta(minutes=1)).strftime("%H:%M"))
    return c


class AutoActualizacion(mod_actualizar.Automatica):
    """La de actualizar.py, más: buscar cada X minutos (no solo cada 6 horas) e instalar en cuanto aparezca."""

    def __init__(self, *a, cfg=None, **k):
        super().__init__(*a, **k)
        self._cfg = cfg if cfg is not None else {}

    @property
    def CADA(self):
        try:
            return int((self._cfg.get("actualizacion_auto") or {}).get("cada_min", 360)) * 60 - 30
        except Exception:
            return 6 * 3600

    def comprobar(self, manual=False):
        e = super().comprobar(manual)
        if (self._cfg.get("actualizacion_auto") or {}).get("modo") == "ya" and e.get("programada"):
            threading.Timer(75, self.ya.set).start()           # no esperar a la siguiente vuelta (10 min): instalar ya
        return e


def preparar_actualizacion_auto(cfg):
    """Para que las actualizaciones se instalen solas:
    1. Fija la clave de firma que viene con el programa (firma_oficial.py, la escribe crear_actualizacion.py), así la
       primera actualización de GitHub tampoco pide confirmación. Solo si aún no hay ninguna fijada: nunca la cambia.
    2. Una sola vez, activa la búsqueda automática en el repositorio oficial con el modo «instalar». Si después
       jefatura la desactiva en el panel, se respeta."""
    try:
        import firma_oficial
        clave, repo = getattr(firma_oficial, "CLAVE", ""), getattr(firma_oficial, "REPO", "")
    except ImportError:
        clave, repo = "", ""
    try:
        prog = mod_actualizar.carpeta_programa()
        fijada = prog / "clave_publica.txt"
        if clave and not fijada.exists() and len(base64.b64decode(clave, validate=True)) == 32:
            prog.mkdir(parents=True, exist_ok=True)
            fijada.write_text(clave, encoding="utf-8")
            log.info("Actualizaciones: fijada la clave de firma que trae el programa (%s)", mod_actualizar.huella_clave(clave))
    except Exception:
        log.exception("Actualizaciones: no se pudo fijar la clave de firma")
    a = dict(cfg.get("actualizacion_auto") or {})
    if not a.get("por_defecto_hecho"):
        a = {**mod_actualizar.AUTO_DEFECTO, **a, "activa": True, "modo": "instalar", "por_defecto_hecho": True}
        a["repo"] = a.get("repo") or repo or REPO_OFICIAL
        cfg["actualizacion_auto"] = a
        guardar_config_claves({"actualizacion_auto": a})
        log.info("Actualizaciones: activada la instalación automática desde %s (a las %s)", a["repo"], a["hora"])


def cambiar_intervalo(cfg, minutos: int):
    """Cambia cada cuánto se descarga la agenda y lo guarda en config.json (solo esa clave)."""
    if minutos not in INTERVALOS_RAICES:
        raise ValueError("Intervalo no permitido")
    cfg["descargar_jsp_cada_min"] = minutos
    if programa["_inicio"]:                                   # la próxima, recalculada al momento
        programa["proxima"] = datetime.fromtimestamp(programa["_inicio"] + minutos * 60).isoformat(timespec="seconds")
        ev_descarga.set() if programa["_inicio"] + minutos * 60 <= time.time() else None
    ruta = DIR / "config.json"
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    except Exception:
        datos = {}
    datos["descargar_jsp_cada_min"] = minutos
    guardar_json(ruta, datos)


# ======================================================================
#  2) Noticias: RSS/Atom o HTML
# ======================================================================
UA = "Mozilla/5.0 (TrigoTV; tablón informativo del IES Felipe Trigo)"


def descargar(url: str) -> tuple[bytes, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read(), r.headers.get("Content-Type", "")


def texto_plano(s: str, maximo: int = 400) -> str:
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s or "", flags=re.S | re.I)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\s*(The post|La entrada) .* (appeared first on|se publicó primero en) .*$", "", s)
    return s if len(s) <= maximo else s[:maximo].rsplit(" ", 1)[0] + "…"


def fecha_iso(s: str) -> str:
    if not s:
        return ""
    s = s.strip()
    try:
        return email.utils.parsedate_to_datetime(s).date().isoformat()   # RSS (RFC 822)
    except Exception:
        pass
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)                            # Atom / ISO
    if m:
        return "-".join(m.groups())
    m = re.match(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", s)                # 23/11/2026
    if m:
        d, mth, y = m.groups()
        return f"{y}-{int(mth):02d}-{int(d):02d}"
    return ""


def primera_imagen(fragmento: str, base: str) -> str:
    m = re.search(r"<img[^>]+src=[\"']([^\"']+)", fragmento or "", re.I)
    return urllib.parse.urljoin(base, html.unescape(m.group(1))) if m else ""


def parsear_feed(xml_bytes: bytes, base: str) -> list[dict]:
    raiz = ET.fromstring(xml_bytes)
    sin_ns = lambda t: t.rsplit("}", 1)[-1]
    def hijo(el, *nombres):
        for c in el:
            if sin_ns(c.tag) in nombres:
                return c
    noticias = []
    items = [e for e in raiz.iter() if sin_ns(e.tag) in ("item", "entry")]
    for it in items:
        tit = hijo(it, "title")
        desc = hijo(it, "description", "summary", "encoded", "content")
        cont = hijo(it, "encoded", "content")
        if cont is None:
            cont = desc
        fec = hijo(it, "pubDate", "published", "updated", "date")
        enl = hijo(it, "link")
        enlace = (enl.get("href") or enl.text or "").strip() if enl is not None else ""
        img = ""
        for c in it:   # enclosure / media:content / media:thumbnail
            if sin_ns(c.tag) in ("enclosure", "content", "thumbnail") and (c.get("type", "image").startswith("image") or sin_ns(c.tag) == "thumbnail") and c.get("url"):
                img = c.get("url"); break
        if not img:
            img = primera_imagen(cont.text if cont is not None else "", base)
        noticias.append({
            "titulo": texto_plano(tit.text if tit is not None else "", 200),
            "fecha": fecha_iso(fec.text if fec is not None else ""),
            "resumen": texto_plano(desc.text if desc is not None else ""),
            "imagen": img,
            "enlace": urllib.parse.urljoin(base, enlace),
        })
    return [n for n in noticias if n["titulo"]]


class LectorHTML(HTMLParser):
    """Extrae noticias de una página HTML genérica: busca bloques <article>
    (o, si no hay, elementos con class "post"/"noticia"/"news"/"entry")."""
    CLASES = {"post", "noticia", "noticias-item", "news", "news-item", "entry", "hentry", "article", "blog-post", "item-noticia"}

    def __init__(self, base, solo_article=False):
        super().__init__(convert_charrefs=True)
        self.base, self.bloques, self.pila = base, [], []
        self.solo_article = solo_article
        self.feed_url = ""

    def _es_bloque(self, tag, clases):
        if tag == "article":
            return True
        if self.solo_article or tag not in ("div", "li"):
            return False
        return any(c.lower() in self.CLASES for c in clases.split())

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "link" and "alternate" in (a.get("rel") or "") and "xml" in (a.get("type") or "") and not self.feed_url:
            self.feed_url = urllib.parse.urljoin(self.base, a.get("href", ""))
        if not self.pila and self._es_bloque(tag, a.get("class") or ""):
            self.pila.append({"nivel": 1, "tag": tag, "titulo": "", "en_tit": False, "texto": [], "img": "", "fecha": "", "enlace": ""})
            return
        if not self.pila:
            return
        b = self.pila[-1]
        if tag == b["tag"]:
            b["nivel"] += 1
        if tag in ("h1", "h2", "h3", "h4") and not b["titulo"]:
            b["en_tit"] = True
        if tag == "a" and b["en_tit"] and not b["enlace"]:
            b["enlace"] = urllib.parse.urljoin(self.base, a.get("href", ""))
        if tag == "img" and not b["img"]:
            src = a.get("data-src") or a.get("src") or ""
            if src and not src.startswith("data:"):
                b["img"] = urllib.parse.urljoin(self.base, src)
        if tag == "time" and not b["fecha"]:
            b["fecha"] = fecha_iso(a.get("datetime", ""))

    def handle_endtag(self, tag):
        if not self.pila:
            return
        b = self.pila[-1]
        if tag in ("h1", "h2", "h3", "h4"):
            b["en_tit"] = False
        if tag == b["tag"]:
            b["nivel"] -= 1
            if b["nivel"] == 0:
                self.bloques.append(self.pila.pop())

    def handle_data(self, data):
        if not self.pila:
            return
        b = self.pila[-1]
        if b["en_tit"]:
            b["titulo"] += data
        else:
            b["texto"].append(data)
            if not b["fecha"]:
                b["fecha"] = fecha_iso((re.search(r"\d{1,2}/\d{1,2}/\d{4}", data) or [""])[0])

    def noticias(self):
        out = []
        for b in self.bloques:
            tit = texto_plano(b["titulo"], 200)
            if len(tit) < 5:
                continue
            out.append({"titulo": tit, "fecha": b["fecha"], "resumen": texto_plano(" ".join(b["texto"])),
                        "imagen": b["img"], "enlace": b["enlace"]})
        return out


def obtener_noticias(url: str) -> list[dict]:
    contenido, tipo = descargar(url)
    inicio = contenido.lstrip()[:200].lower()
    if b"<rss" in inicio or b"<feed" in inicio or b"<?xml" in inicio or "xml" in tipo:
        return parsear_feed(contenido, url)

    texto = contenido.decode("utf-8", errors="replace")
    lector = LectorHTML(url, solo_article=bool(re.search(r"<article\b", texto, re.I)))
    lector.feed(texto)
    # Si la página anuncia un RSS, es mucho más fiable: lo usamos
    if lector.feed_url:
        try:
            noticias = parsear_feed(descargar(lector.feed_url)[0], lector.feed_url)
            if noticias:
                log.info("Usando el RSS de la página: %s", lector.feed_url)
                return noticias
        except Exception as e:
            log.info("RSS anunciado no válido (%s); se lee el HTML", e)
    return lector.noticias()


def hilo_noticias(cfg):
    url = cfg["url_noticias"].strip()
    if not url:
        log.info("Sin 'url_noticias' en config.json: se muestra datos/noticias.json tal cual")
        return
    while True:
        try:
            noticias = obtener_noticias(url)[: cfg["max_noticias"]]
            if not noticias:
                raise ValueError("no se encontró ninguna noticia en la página")
            destino = DATOS / "noticias.json"
            anterior = json.loads(destino.read_text(encoding="utf-8")).get("noticias") if destino.exists() else None
            guardar_json(destino, {"actualizado": datetime.now().isoformat(timespec="seconds"), "fuente": url, "noticias": noticias})
            estado["noticias"] = {"ok": True, "total": len(noticias), "cuando": datetime.now().isoformat(timespec="seconds")}
            if noticias != anterior:
                log.info("Noticias actualizadas: %d", len(noticias))
                avisador.enviar("noticias")
        except Exception as e:
            log.warning("No se pudieron obtener las noticias: %s (se mantienen las últimas)", e)
            estado["noticias"] = {"ok": False, "error": str(e), "cuando": datetime.now().isoformat(timespec="seconds")}
        ev_noticias.wait(cfg["noticias_cada_min"] * 60)
        ev_noticias.clear()


# ======================================================================
#  3) Recarga en caliente si cambia la página
# ======================================================================
def hilo_vigilar_pagina():
    ruta = RECURSOS / "index.html"
    ultima = ruta.stat().st_mtime_ns
    while True:
        time.sleep(3)
        try:
            mt = ruta.stat().st_mtime_ns
            if mt != ultima:
                ultima = mt
                log.info("index.html modificado: recargando pantallas")
                avisador.enviar("recargar")
        except FileNotFoundError:
            pass


# ======================================================================
#  Servidor HTTP con inicio de sesión
# ======================================================================
COOKIE = "kiosko_sesion"

# Lista blanca: solo se sirven estos archivos. Todo lo demás da 404
# (así nunca se expone el código, config.json, usuarios.json, credenciales...)
PAGINAS = {
    "/": ("index.html", "ver"),
    "/index.html": ("index.html", "ver"),
    "/login": ("login.html", "publico"),
    "/admin": ("admin.html", "admin"),
    "/parte": ("parte.html", "ver"),
    "/huelga": ("huelga.html", "ver"),
    "/icono.png": ("icono.png", "publico"),
}
TIPOS = {".js": "text/javascript; charset=utf-8", ".html": "text/html; charset=utf-8", ".json": "application/json; charset=utf-8", ".png": "image/png", ".svg": "image/svg+xml"}

CSP = ("default-src 'self'; img-src * data:; media-src 'self'; style-src 'self' 'unsafe-inline'; "
       "script-src 'self' 'unsafe-inline'; connect-src 'self'; "
       "frame-src 'self' https://www.youtube-nocookie.com; frame-ancestors 'self'; "
       "base-uri 'none'; form-action 'self'")


class Manejador(BaseHTTPRequestHandler):
    server_version = "TrigoTV"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 30   # corta conexiones inactivas

    # ------------------------------------------------ utilidades
    @property
    def cfg(self):
        return self.server.cfg

    def datos_pantallas(self) -> dict:
        ip = ip_local()
        base = f"{self.server.esquema}://{ip}:{self.cfg['puerto']}"
        return {"pantallas": self.server.perfiles.lista, "tablets": self.server.perfiles.tablets, "base": base,
                "ip_servidor": ip, "tu_ip": self.ip()}

    def ip(self) -> str:
        if self.cfg["detras_de_proxy_https"]:
            real = self.headers.get("X-Real-IP")
            if real:
                return real.strip()
            xff = self.headers.get("X-Forwarded-For")
            if xff:
                return xff.split(",")[-1].strip()   # la añadida por NUESTRO proxy
        return self.client_address[0]

    def es_pantalla(self) -> bool:
        try:
            ip = ipaddress.ip_address(self.ip())
        except ValueError:
            return False
        if any(ip in red for red in self.server.redes_pantalla):
            return True
        return self.server.perfiles.por_ip(str(ip)) is not None      # ordenador atado a una pantalla del centro

    def perfil(self, rol):
        """Perfil de pantalla de esta petición (jefatura, hall, sala…) o None para el tablón general."""
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        return self.server.perfiles.resolver(self.ip(), (q.get("pantalla") or [""])[0], rol)

    def token(self) -> str:
        for trozo in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = trozo.strip().partition("=")
            if k == COOKIE:
                return v
        return ""

    def quien(self):
        """(usuario, rol). rol: 'admin', 'usuario', 'pantalla' o None."""
        u = self.server.sesiones.usuario(self.token())
        if u and u.startswith("tablet:"):            # tablet preparada con el enlace QR: como un usuario normal
            return u, "usuario"
        if u:
            rol = self.server.usuarios.rol(u)
            if rol:
                return u, rol
        if self.es_pantalla():
            return None, "pantalla"
        return None, None

    def cabeceras_seguridad(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")   # el panel muestra la vista previa en un marco
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Content-Security-Policy", CSP)
        if self.server.seguro:
            self.send_header("Strict-Transport-Security", "max-age=31536000")

    def responder(self, codigo, cuerpo=b"", tipo="text/plain; charset=utf-8", extra=()):
        if isinstance(cuerpo, str):
            cuerpo = cuerpo.encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self.cabeceras_seguridad()
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(cuerpo)

    def enviar_archivo(self, ruta: Path, nombre: str, tipo="application/octet-stream"):
        """Envía un archivo grande sin cargarlo entero en memoria (copias de seguridad)."""
        tam = ruta.stat().st_size
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(tam))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Disposition", f'attachment; filename="{nombre}"')
        self.cabeceras_seguridad()
        self.end_headers()
        if self.command != "HEAD":
            with open(ruta, "rb") as f:
                shutil.copyfileobj(f, self.wfile, 1024 * 1024)

    def json(self, codigo, datos, extra=()):
        self.responder(codigo, json.dumps(datos, ensure_ascii=False), TIPOS[".json"], extra)

    def entrar_tablet(self, codigo):
        """Abre la tablet con el enlace de un solo uso del QR: crea una sesión larga solo para esa página y va a ella.
        Se hace con una página intermedia (no con una redirección) para que el navegador guarde la sesión aunque el
        enlace se abra desde la cámara o desde otra aplicación."""
        t = ENLACES_TABLET.pop(codigo, None) if re.fullmatch(r"[A-Za-z0-9_-]{8,40}", codigo or "") else None
        if not t or t["expira"] < time.time():
            pagina = ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
                      "<title>Enlace caducado</title><body style='font-family:system-ui,sans-serif;padding:32px;max-width:520px'>"
                      "<h1>Este enlace ya no vale</h1><p>Cada enlace de tablet sirve <b>una sola vez</b> y durante 15 minutos. "
                      "Pide uno nuevo en Administración (botón «📱 Preparar una tablet»).</p>")
            return self.responder(410, pagina, "text/html; charset=utf-8")
        destino = t["destino"]
        token, edad = self.server.sesiones.crear(f"tablet:{destino}", True, dur_s=TABLET_DIAS * 86400)
        log.info("Tablet preparada para %s desde %s (enlace de %s)", destino, self.ip(), t["por"])
        nombre = {"/parte": "Parte de guardias", "/huelga": "Firma de huelga"}.get(destino, "TrigoTV")
        pagina = ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
                  f"<title>{nombre}</title><body style='font-family:system-ui,sans-serif;padding:32px'>"
                  f"<h1>✓ Tablet preparada</h1><p>Abriendo «{nombre}»…</p>"
                  f"<script>setTimeout(()=>location.replace({json.dumps(destino)}),600)</script>")
        return self.responder(200, pagina, "text/html; charset=utf-8", [("Set-Cookie", self.cookie(token, edad))])

    def redirigir(self, destino):
        self.responder(302, "", extra=[("Location", destino)])

    def cookie(self, token, max_age):
        c = f"{COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={max_age}"
        return c + ("; Secure" if self.server.seguro else "")

    def leer_json(self):
        """Lee el cuerpo de un POST con las comprobaciones anti-CSRF."""
        if not (self.headers.get("Content-Type") or "").startswith("application/json"):
            raise PermissionError("Tipo de contenido no permitido")
        origen = self.headers.get("Origin")
        if origen and urllib.parse.urlsplit(origen).netloc != self.headers.get("Host"):
            raise PermissionError("Origen no permitido")
        n = int(self.headers.get("Content-Length") or 0)
        if n > 200_000:
            raise PermissionError("Petición demasiado grande")
        return json.loads(self.rfile.read(n) or b"{}")

    # ------------------------------------------------ GET
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        ruta = urllib.parse.urlsplit(self.path).path
        usuario, rol = self.quien()

        if ruta == "/sse":
            return self.sse() if rol else self.json(401, {"error": "Sesión no iniciada"})

        if ruta == "/api/yo":
            if not rol:
                return self.json(401, {"error": "Sesión no iniciada"})
            return self.json(200, {"usuario": usuario, "rol": rol})

        if ruta == "/api/estado":
            if rol != "admin":
                return self.json(403, {"error": "Solo administradores"})
            return self.json(200, {**estado, "pantallas_conectadas": avisador.conectadas,
                                   "descarga_configurada": bool(self.cfg["comando_descarga_jsp"]),
                                   "noticias_configuradas": bool(self.cfg["url_noticias"].strip()),
                                   "codigo_2fa": codigo2fa.pendiente(),
                                   "programa_raices": {**{k: v for k, v in programa.items() if not k.startswith("_")},
                                                       "cada_min": self.cfg["descargar_jsp_cada_min"],
                                                       "opciones": INTERVALOS_RAICES},
                                   "registro": list(registro.lineas)[-150:]})

        if ruta == "/api/usuarios":
            if rol != "admin":
                return self.json(403, {"error": "Solo administradores"})
            return self.json(200, {"usuarios": self.server.usuarios.listar()})

        if ruta == "/estado":   # compatibilidad: ahora solo para administradores
            return self.redirigir("/admin")

        if ruta == "/datos/eventos.json":
            if not rol:
                return self.json(401, {"error": "Sesión no iniciada"})
            if not mod_perfiles.Perfiles.permite(self.perfil(rol), "eventos"):
                return self.json(200, {"eventos": [], "actualizado": ""})
            return self.json(200, self.eventos_combinados())

        if ruta == "/api/eventos":
            if rol != "admin":
                return self.json(403, {"error": "Solo administradores"})
            raices = self.eventos_raices()
            return self.json(200, {"centro": self.server.eventos.todos(),
                                   "raices": raices.get("eventos", []),
                                   "actualizado_raices": raices.get("actualizado", "")})

        if ruta == "/datos/guardias.json":
            if not rol:
                return self.json(401, {"error": "Sesión no iniciada"})
            perfil = self.perfil(rol)
            if not mod_perfiles.Perfiles.permite(perfil, "guardias"):
                return self.json(200, {"fecha": mod_parte.hoy(), "filas": [], "origen": "oculto"})
            ausente = (perfil["ausentes"] if perfil and perfil["tipo"] == "pantalla"
                       else self.server.apariencia.datos.get("guardias_ausente", False))
            g = self.server.guardias.para_pantalla(ausente)
            hoy = mod_parte.hoy()
            if g.get("fecha") != hoy and self.server.parte.hay_cuadrante():   # sin archivo de hoy: el parte digital
                g = self.server.parte.para_pantalla(hoy, ausente)
            return self.json(200, g)

        if ruta == "/api/parte":
            if not rol:
                return self.json(401, {"error": "Sesión no iniciada"})
            if rol != "admin":                      # un ordenador del hall no ve ausencias ni guardias
                pf = self.server.perfiles.por_ip(self.ip())
                if pf and not (mod_perfiles.Perfiles.permite(pf, "parte") or mod_perfiles.Perfiles.permite(pf, "guardias")):
                    return self.json(403, {"error": "Esta pantalla no muestra el parte de guardias"})
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            fecha = (q.get("fecha") or [mod_parte.hoy()])[0]
            if rol != "admin":
                fecha = mod_parte.hoy()                    # la tablet solo ve el día de hoy
            try:
                v = self.server.parte.vista(fecha, con_registro=rol == "admin")
            except ValueError as e:
                return self.json(400, {"error": str(e)})
            return self.json(200, {**v, "profesores": [{"codigo": p["codigo"], "nombre": p["nombre"]}
                                                       for p in self.server.parte.lista_profesores()],
                                   "hay_cuadrante": self.server.parte.hay_cuadrante()})

        if ruta == "/api/cuadrante/plantilla.csv":
            if rol != "admin":
                return self.json(403, {"error": "Solo administradores"})
            return self.responder(200, self.server.parte.plantilla_cuadrante_csv(), "text/csv; charset=utf-8",
                                  [("Content-Disposition", 'attachment; filename="cuadrante_guardias.csv"')])

        if ruta in ("/api/profesores", "/parte/imprimir", "/api/parte/exportar.csv", "/api/parte/resumen",
                    "/api/parte/grafica.svg", "/parte/informe", "/api/avisos"):
            if rol != "admin":
                return self.json(403, {"error": "Solo administradores"})
            pa = self.server.parte
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            try:
                if ruta == "/api/profesores":
                    return self.json(200, {"profesores": pa.lista_profesores(), "cuadrante": pa.cuadrante,
                                           "franjas": self.server.guardias.franjas,
                                           "rechazos": list(pa.rechazos), "bloqueos": pa.bloqueos(),
                                           "pins_repetidos": pa.pins_repetidos()})
                if ruta == "/api/parte/resumen":
                    return self.json(200, pa.resumen())
                if ruta == "/api/parte/grafica.svg":          # gráfica del resumen del curso
                    r = pa.resumen()
                    svg = mod_informes.grafica_svg(r["profesores"], "desde el inicio de curso")
                    return self.responder(200, svg, "image/svg+xml; charset=utf-8")
                if ruta == "/api/avisos":
                    return self.json(200, self.server.avisos.para_panel())
                if ruta == "/parte/informe":
                    mes = (q.get("mes") or [mod_informes.mes_anterior(date.today())])[0]
                    return self.responder(200, self.server.avisos.generar_informe(mes), "text/html; charset=utf-8")
                if ruta == "/parte/imprimir":
                    fecha = (q.get("fecha") or [mod_parte.hoy()])[0]
                    nombre = self.server.apariencia.datos.get("subtitulo") or "IES Felipe Trigo"
                    return self.responder(200, pa.hoja_html(fecha, nombre), "text/html; charset=utf-8")
                desde = (q.get("desde") or [""])[0]; hasta = (q.get("hasta") or [""])[0]
                return self.responder(200, pa.exportar_csv(desde, hasta), "text/csv; charset=utf-8",
                                      [("Content-Disposition", f'attachment; filename="parte_guardias_{desde}_{hasta}.csv"')])
            except ValueError as e:
                return self.json(400, {"error": str(e)})

        if ruta == "/api/guardias":
            if rol != "admin":
                return self.json(403, {"error": "Solo administradores"})
            g = self.server.guardias
            return self.json(200, {"datos": g.datos, "franjas": g.franjas})

        if ruta == "/api/guardias/plantilla.csv":
            if rol != "admin":
                return self.json(403, {"error": "Solo administradores"})
            return self.responder(200, mod_guardias.plantilla_csv(), "text/csv; charset=utf-8",
                                  [("Content-Disposition", 'attachment; filename="plantilla_guardias.csv"')])

        if ruta == "/datos/noticias.json":
            if not rol:
                return self.json(401, {"error": "Sesión no iniciada"})
            if not mod_perfiles.Perfiles.permite(self.perfil(rol), "noticias"):
                return self.json(200, {"noticias": [], "actualizado": ""})
            return self.json(200, self.noticias_combinadas())

        if ruta == "/datos/tema.json":       # colores: los del centro o los propios de esa pantalla o tablet
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            pedido = (q.get("pantalla") or [""])[0]
            pf = self.perfil(rol) if rol else None
            return self.json(200, self.server.perfiles.tema(pedido, pf, self.server.apariencia.datos))

        if ruta == "/datos/sorpresas.json":  # sorpresas y temporada de esta pantalla o tablet (nada del profesorado)
            if not rol:
                return self.json(401, {"error": "Sesión no iniciada"})
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            pedido = (q.get("pantalla") or [""])[0]
            if pedido in ("tablet-guardias", "tablet-huelga"):
                pid = pedido
            else:
                pf = self.perfil(rol)
                pid = pf["id"] if pf else "general"
            return self.json(200, self.server.sorpresas.para_pantalla(pid))

        if ruta == "/api/logos":
            if rol != "admin":
                return self.json(403, {"error": "Solo administradores"})
            return self.json(200, self.server.logos.datos())

        if ruta == "/api/sorpresas":
            if rol != "admin":
                return self.json(403, {"error": "Solo administradores"})
            return self.json(200, self.server.sorpresas.resumen())

        if ruta == "/datos/tablet.json":     # título, letra y mensaje de la tablet de guardias o la de huelga
            if not rol:
                return self.json(401, {"error": "Sesión no iniciada"})
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            cual = (q.get("cual") or ["guardias"])[0]
            t = self.server.perfiles.tablets.get(cual if cual in ("guardias", "huelga") else "guardias")
            return self.json(200, {k: t[k] for k in ("titulo", "letra", "mensaje")})

        if ruta == "/datos/tiempo.json":
            if not rol:
                return self.json(401, {"error": "Sesión no iniciada"})
            return self.json(200, self.server.tiempo.para_pantalla())

        if ruta == "/datos/solar.json":
            if not rol:
                return self.json(401, {"error": "Sesión no iniciada"})
            return self.json(200, self.server.solar.para_pantalla())

        if ruta == "/api/solar":
            if rol != "admin":
                return self.json(403, {"error": "Solo administradores"})
            return self.json(200, self.server.solar.resumen())

        if ruta == "/api/tiempo":
            if rol != "admin":
                return self.json(403, {"error": "Solo administradores"})
            return self.json(200, self.server.tiempo.resumen())

        if ruta == "/datos/apariencia.json":
            if not rol:
                return self.json(401, {"error": "Sesión no iniciada"})
            a = mod_perfiles.Perfiles.apariencia(self.perfil(rol), self.server.apariencia.datos)
            return self.json(200, {**a, "temas": contenido.TEMAS})

        if ruta.startswith("/medios/"):
            if not rol:
                return self.responder(401, "Sesión no iniciada")
            return self.servir_medio(ruta)

        if ruta == "/api/noticias":
            if rol != "admin":
                return self.json(403, {"error": "Solo administradores"})
            return self.json(200, {"noticias": self.server.noticias.todas(),
                                   "max_subida_mb": self.cfg["max_subida_mb"]})

        if ruta == "/api/pantallas":
            if rol != "admin":
                return self.json(403, {"error": "Solo administradores"})
            return self.json(200, self.datos_pantallas())

        if ruta == "/api/huelga/hoy":              # tablet de huelga y pantalla de jefatura (sin nombres de quién firma)
            pf = self.server.perfiles.por_ip(self.ip())
            if not (rol in ("admin", "usuario") or (pf and pf["tipo"] == "parte")):
                return self.json(403, {"error": "Sin permiso"})
            return self.json(200, self.server.huelgas.para_tablet())

        if ruta in ("/api/copias", "/api/copias/descargar", "/api/copias/archivo"):
            if rol != "admin":
                return self.json(403, {"error": "Solo administradores"})
            co = self.server.copias
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            if ruta == "/api/copias":
                return self.json(200, self.datos_copias())
            if ruta == "/api/copias/archivo":
                try:
                    r = co.ruta_guardada((q.get("nombre") or [""])[0])
                except ValueError as e:
                    return self.json(404, {"error": str(e)})
                return self.enviar_archivo(r, r.name)
            con_medios = (q.get("medios") or ["1"])[0] != "0"
            tmp = mod_copias.archivo_temporal(co.dir_copias / "tmp")
            try:
                co.crear(tmp, con_medios=con_medios, motivo="descargada")
                log.info("%s ha descargado una copia de seguridad%s", usuario, "" if con_medios else " (sin imágenes ni vídeos)")
                return self.enviar_archivo(tmp, co.nombre_descarga())
            finally:
                tmp.unlink(missing_ok=True)

        if ruta == "/api/puesta":
            if rol != "admin":
                return self.json(403, {"error": "Solo administradores"})
            return self.json(200, {**self.server.puesta.estado(), "pdf": self.server.horario.info_pdf()})

        if ruta == "/api/actualizacion":
            if rol != "admin":
                return self.json(403, {"error": "Solo administradores"})
            return self.json(200, self.datos_actualizacion())

        if ruta in ("/api/horario", "/api/horario/clases"):
            if rol != "admin":
                return self.json(403, {"error": "Solo administradores"})
            if ruta == "/api/horario":
                return self.json(200, self.datos_horario())
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            codigo = (q.get("codigo") or [""])[0]
            try:
                dia = date.fromisoformat((q.get("fecha") or [""])[0]).weekday()
            except ValueError:
                dia = datetime.now().weekday()
            fecha_q = (q.get("fecha") or [""])[0]
            titular = self.server.parte.titular_de(mod_parte.codigo_limpio(codigo), fecha_q if re.match(r"^\d{4}-\d{2}-\d{2}$", fecha_q) else None)
            fuente = codigo if self.server.horario.del_profesor(codigo) or not titular else titular
            return self.json(200, {"hay_horario": self.server.horario.hay(),
                                   "entradas": [e for e in self.server.horario.del_profesor(fuente) if e["dia"] == dia],
                                   **({"titular": self.server.parte.nombre(titular)} if fuente == titular else {})})

        if ruta in ("/api/huelgas", "/api/huelgas/listado.csv", "/api/huelgas/listado.pdf", "/huelga/listado"):
            if rol != "admin":
                return self.json(403, {"error": "Solo administradores"})
            hu = self.server.huelgas
            if ruta == "/api/huelgas":
                return self.json(200, {**hu.panel(), "profesores": hu.detalle(), "tablet": self.datos_pantallas()["base"] + "/huelga"})
            centro = self.server.apariencia.datos.get("subtitulo") or "IES Felipe Trigo"
            if ruta == "/huelga/listado":                 # vista para imprimir (no cuenta como descarga)
                return self.responder(200, hu.listado_html(centro), "text/html; charset=utf-8")
            if ruta.endswith(".csv"):
                cuerpo, tipo, nombre = hu.csv(), "text/csv; charset=utf-8", hu.nombre_archivo("csv")
            else:
                h = hu.listado_html(centro, para_imprimir=False)
                pdf = self.server.avisos._pdf(h)
                if pdf:
                    cuerpo, tipo, nombre = pdf, "application/pdf", hu.nombre_archivo("pdf")
                else:                                     # sin Chromium: se descarga en HTML (se abre e imprime igual)
                    cuerpo, tipo, nombre = hu.listado_html(centro).encode("utf-8"), "text/html; charset=utf-8", hu.nombre_archivo("html")
            if hu.marcar_descargada(usuario, nombre.rsplit(".", 1)[1]):
                log.info("%s ha descargado el listado de la huelga (%s): jornada cerrada", usuario, nombre)
            return self.responder(200, cuerpo, tipo, [("Content-Disposition", f'attachment; filename="{nombre}"')])

        if ruta == "/api/pantallas/lanzador.bat":
            if rol != "admin":
                return self.json(403, {"error": "Solo administradores"})
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            p = self.server.perfiles.obtener((q.get("id") or [""])[0])
            if not p:
                return self.json(404, {"error": "Esa pantalla no existe"})
            url = f"{self.datos_pantallas()['base']}/?pantalla={p['id']}"
            return self.responder(200, mod_perfiles.lanzador_bat(p["nombre"], url), "application/octet-stream",
                                  [("Content-Disposition", f'attachment; filename="TrigoTV_pantalla_{p["id"]}.bat"')])

        if ruta == "/" and rol:                     # la pantalla de jefatura: el parte del día a pantalla completa
            pf = self.perfil(rol)
            if pf and pf["tipo"] == "parte":
                return self.responder(200, (RECURSOS / "pantalla_parte.html").read_bytes(), TIPOS[".html"])

        if ruta == "/sonido.js":                       # sonido de guardias (tablet, jefatura, sala de profesores)
            return self.responder(200, mod_sonido.JS.encode("utf-8"), TIPOS[".js"])
        if ruta in ("/icono.png", "/icono-original.png"):    # el logo de prueba que esté en uso, o el de siempre
            act = self.server.logos.archivo_activo() if ruta == "/icono.png" else None
            if act:
                return self.responder(200, act[0].read_bytes(), act[1])
            return self.responder(200, (RECURSOS / "icono.png").read_bytes(), "image/png")

        if ruta == "/sorpresas.js":                    # sorpresas y modos de temporada de las pantallas
            return self.responder(200, mod_sorpresas.JS.encode("utf-8"), TIPOS[".js"])

        if ruta.startswith("/tablet/"):               # enlace QR para preparar una tablet: entra sola y se queda
            return self.entrar_tablet(ruta.rsplit("/", 1)[1])

        if ruta not in PAGINAS:
            return self.responder(404, "No encontrado")

        archivo, permiso = PAGINAS[ruta]
        if ruta == "/login" and rol in ("admin", "usuario"):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            ir = (q.get("ir") or [""])[0]
            if ir in DESTINOS_LOGIN:
                return self.redirigir(ir)
            pq = (q.get("pantalla") or [""])[0]
            return self.redirigir("/?pantalla=" + pq if re.match(r"^[a-z0-9-]{1,24}$", pq) else "/")
        if permiso == "ver" and not rol:
            if ruta.startswith("/datos/"):
                return self.json(401, {"error": "Sesión no iniciada"})
            if ruta in DESTINOS_LOGIN:                  # tras entrar, se vuelve a la página que se pedía
                return self.redirigir("/login?ir=" + urllib.parse.quote(ruta))
            pq = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("pantalla", [""])[0]
            return self.redirigir("/login" + ("?pantalla=" + urllib.parse.quote(pq) if ruta == "/" and re.match(r"^[a-z0-9-]{1,24}$", pq) else ""))
        if permiso == "admin" and rol != "admin":
            return self.redirigir("/" if rol == "usuario" else "/login?ir=/admin")

        try:
            cuerpo = ((DIR if archivo.startswith("datos/") else RECURSOS) / archivo).read_bytes()
        except FileNotFoundError:
            return self.responder(404, "No encontrado")
        self.responder(200, cuerpo, TIPOS[Path(archivo).suffix])

    # ------------------------------------------------ POST
    def do_POST(self):
        ruta = urllib.parse.urlsplit(self.path).path
        if ruta == "/api/subir":
            return self.api_subir()
        if ruta == "/api/logos/vectorial":             # logo de Adobe Illustrator (.ai) o PDF → PNG
            return self.api_logo_vectorial()
        if ruta == "/api/sorpresas/subir":            # imagen o sonido de una sorpresa
            return self.api_subir(clases=("imagen", "audio"), max_mb=8)
        if ruta == "/api/guardias/subir":
            return self.api_subir_guardias()
        if ruta == "/api/profesores/subir":
            return self.api_subir_profesores()
        if ruta == "/api/profesores/correos":            # CSV o Excel con los correos del profesorado
            return self.api_subir_profesores(correos=True)
        if ruta == "/api/cuadrante/subir":
            return self.api_subir_profesores(cuadrante=True)
        if ruta in ("/api/horario/subir", "/api/horario/sesiones", "/api/horario/profesores"):
            return self.api_subir_horario(modo=ruta.rsplit("/", 1)[1])
        if ruta == "/api/copias/subir":
            return self.api_subir_copia()
        if ruta == "/api/actualizacion/subir":
            return self.api_subir_actualizacion()
        tablet = ruta in ("/api/parte/firmar", "/api/parte/acudir", "/api/parte/soltar")
        try:
            datos = self.leer_json()
        except PermissionError as e:
            if tablet:
                self.server.parte.anotar_rechazo(self.ip(), None, ruta.rsplit("/", 1)[1], f"{e} (Origin={self.headers.get('Origin')}, Host={self.headers.get('Host')})")
                log.warning("Parte (tablet %s): petición rechazada: %s", self.ip(), e)
            return self.json(403, {"error": str(e)})
        except Exception:
            return self.json(400, {"error": "Petición no válida"})

        if ruta == "/api/login":
            return self.api_login(datos)

        if ruta in ("/api/huelga/entrar", "/api/huelga/firmar", "/api/huelga/retirar"):   # tablet de huelga: sesión + SOLO el PIN
            u_t, rol_t = self.quien()
            if rol_t not in ("admin", "usuario"):
                return self.json(401, {"error": "Sesión no iniciada: entra con el usuario de la tablet"})
            try:
                if ruta == "/api/huelga/entrar":
                    return self.json(200, self.server.huelgas.entrar(datos.get("pin"), self.ip()))
                if ruta == "/api/huelga/retirar":
                    elegidas = datos.get("huelgas") if isinstance(datos.get("huelgas"), list) else []
                    nombre, tipos, hora = self.server.huelgas.retirar([str(x) for x in elegidas][:3], datos.get("pin"), self.ip())
                    log.info("Huelga: %s retira su firma de %s a las %s (se suma a la huelga)", nombre, ", ".join(tipos), hora)
                    try:
                        self.server.huelgas.sincronizar_parte()
                    except Exception:
                        log.exception("Huelga: error actualizando el parte")
                    return self.json(200, {"ok": True, "nombre": nombre, "tipos": tipos, "hora": hora})
                elegidas = datos.get("huelgas") if isinstance(datos.get("huelgas"), list) else [str(datos.get("huelga", ""))]
                nombre, aviso = self.server.huelgas.firmar([str(x) for x in elegidas][:3], datos.get("pin"), self.ip())
                try:
                    self.server.huelgas.sincronizar_parte()     # si estaba apuntado ausente en esta hora, se quita ya
                except Exception:
                    log.exception("Huelga: error actualizando el parte tras la firma")
            except (PermissionError, ValueError) as e:
                self.server.parte.anotar_rechazo(self.ip(), None, "huelga", e)
                log.warning("Huelga (tablet %s): rechazado: %s", self.ip(), e)
                return self.json(403 if isinstance(e, PermissionError) else 400, {"error": str(e)})
            return self.json(200, {"ok": True, "nombre": nombre, **({"aviso": aviso} if aviso else {})})

        if ruta in ("/api/parte/firmar", "/api/parte/acudir", "/api/parte/soltar"):   # tablet: vale cualquier sesión + PIN
            _, rol_tablet = self.quien()
            if not rol_tablet:
                self.server.parte.anotar_rechazo(self.ip(), datos.get("codigo"), ruta.rsplit("/", 1)[1],
                                                 "Sesión no iniciada en la tablet: hay que entrar con un usuario de TrigoTV")
                return self.json(401, {"error": "Sesión no iniciada: vuelve a entrar con el usuario de la tablet"})
            pa, aviso = self.server.parte, None
            try:
                if ruta == "/api/parte/firmar":
                    aviso = pa.firmar(str(datos.get("franja", "")), datos.get("codigo"), datos.get("pin"), self.ip())
                else:
                    pa.acudir(str(datos.get("hueco", "")), datos.get("codigo"), datos.get("pin"), self.ip(),
                              soltar=ruta.endswith("soltar"))
            except (PermissionError, ValueError) as e:
                pa.anotar_rechazo(self.ip(), datos.get("codigo"), ruta.rsplit("/", 1)[1], e)
                if isinstance(e, ValueError):
                    log.warning("Parte (tablet %s): %s no válido: %s", self.ip(), ruta.rsplit("/", 1)[1], e)
                    return self.json(400, {"error": str(e)})
                log.warning("Parte (tablet %s): %s rechazado para %s: %s", self.ip(), ruta.rsplit("/", 1)[1],
                            pa.nombre(str(datos.get("codigo") or "")) or "?", e)
                return self.json(403, {"error": str(e)})
            if ruta == "/api/parte/firmar" and not aviso:     # ¿el reparto automático le ha dado un grupo?
                codigo = mod_parte.codigo_limpio(datos.get("codigo") or "")
                fr = str(datos.get("franja", ""))
                h = next((x for x in pa.dia(mod_parte.hoy())["huecos"] if x["franja"] == fr and x["cubre"] == codigo and x.get("auto")), None)
                if h:
                    aviso = f"Firmado ✓ · Te toca {h['grupo'] or 'un grupo'}" + (f", aula {h['aula']}" if h["aula"] else "") + " (reparto automático)"
                elif pa.ajustes.get("reparto_auto"):
                    f = next((x for x in pa.franjas() if x["nombre"] == fr), None)
                    ahora_m = mod_parte.ahora().hour * 60 + mod_parte.ahora().minute
                    if f and ahora_m < mod_parte._min(f["inicio"]) and any(x["franja"] == fr and not x["cubre"] for x in pa.dia(mod_parte.hoy())["huecos"]):
                        aviso = f"Firmado ✓ · A las {f['inicio']} se reparten los grupos sin profesor: mira la tablet o la pantalla"
            return self.json(200, {"ok": True, **({"aviso": aviso} if aviso else {})})

        usuario, rol = self.quien()
        if not usuario:
            return self.json(401, {"error": "Sesión no iniciada"})

        if ruta == "/api/logout":
            self.server.sesiones.cerrar(self.token())
            log.info("Sesión cerrada: %s", usuario)
            return self.json(200, {"ok": True}, [("Set-Cookie", self.cookie("", 0))])

        if ruta == "/api/clave":   # cambiar la propia contraseña
            if not self.server.usuarios.comprobar(usuario, str(datos.get("actual", ""))):
                return self.json(400, {"error": "La contraseña actual no es correcta"})
            try:
                self.server.usuarios.cambiar_clave(usuario, str(datos.get("nueva", "")))
            except ValueError as e:
                return self.json(400, {"error": str(e)})
            self.server.sesiones.cerrar_de_usuario(usuario, salvo_token=self.token())
            log.info("%s ha cambiado su contraseña", usuario)
            return self.json(200, {"ok": True})

        if rol != "admin":
            return self.json(403, {"error": "Solo administradores"})

        if ruta == "/api/actualizar":
            que = datos.get("que")
            if que == "eventos":
                if self.cfg["comando_descarga_jsp"]:
                    if programa["en_curso"]:
                        return self.json(409, {"error": "Ya se está descargando la agenda de Raíces"})
                    if time.time() - programa["ultima_manual"] < 60:
                        return self.json(429, {"error": "Espera un minuto entre actualizaciones manuales"})
                    programa["ultima_manual"] = time.time()
                    programa["en_curso"] = True           # para que el panel lo muestre al instante
                    ev_descarga.set()
                else:
                    ruta_jsp = DIR / self.cfg["archivo_jsp"]
                    if ruta_jsp.exists():
                        procesar_jsp(ruta_jsp)
            elif que == "noticias":
                ev_noticias.set()
            elif que == "pantallas":
                avisador.enviar("recargar")
            else:
                return self.json(400, {"error": "Acción no válida"})
            log.info("%s ha pedido actualizar: %s", usuario, que)
            return self.json(200, {"ok": True})

        if ruta == "/api/usuarios":
            return self.api_usuarios(usuario, datos)

        if ruta == "/api/apariencia":
            nueva = self.server.apariencia.guardar(datos.get("apariencia") or {})
            log.info("%s ha cambiado la apariencia (%s, %s)", usuario, nueva["distribucion"], nueva["tema"])
            avisador.enviar("apariencia")
            return self.json(200, {"ok": True, "apariencia": nueva})

        if ruta == "/api/noticias":
            return self.api_noticias(usuario, datos)

        if ruta == "/api/eventos":
            return self.api_eventos(usuario, datos)

        if ruta == "/api/guardias":
            g = self.server.guardias
            try:
                if datos.get("accion") == "borrar":
                    g.borrar()
                    log.info("%s ha quitado las guardias", usuario)
                elif datos.get("accion") == "franjas":
                    g.cambiar_franjas(datos.get("franjas"), usuario)
                    log.info("%s ha cambiado el horario de franjas", usuario)
                else:
                    raise ValueError("Acción no válida")
            except ValueError as e:
                return self.json(400, {"error": str(e)})
            avisador.enviar("guardias")
            return self.json(200, {"ok": True, "datos": g.datos, "franjas": g.franjas})

        if ruta == "/api/parte":
            pa, acc = self.server.parte, datos.get("accion")
            fecha = str(datos.get("fecha") or mod_parte.hoy())
            try:
                if acc == "ajustes":
                    pa.guardar_ajustes(datos.get("ajustes") or {})
                    log.info("%s ha cambiado los ajustes del parte de guardias", usuario)
                    return self.json(200, {"ok": True, **pa.resumen()})
                if acc == "ausencia":
                    pa.anadir_ausencia(fecha, datos.get("codigo"), datos.get("nota"), datos.get("filas"), usuario)
                elif acc == "borrar_ausente":
                    pa.borrar_ausente(fecha, datos.get("codigo"), usuario)
                elif acc == "hueco":
                    pa.editar_hueco(fecha, str(datos.get("id", "")), datos, usuario)
                elif acc == "guardias":
                    pa.cambiar_guardias(fecha, str(datos.get("franja", "")), datos.get("codigos", ""), usuario)
                elif acc == "firma":
                    pa.marcar_firma(fecha, str(datos.get("franja", "")), datos.get("codigo"), bool(datos.get("firmar")), usuario)
                else:
                    raise ValueError("Acción no válida")
            except ValueError as e:
                return self.json(400, {"error": str(e)})
            return self.json(200, {"ok": True, **pa.vista(fecha, con_registro=True)})

        if ruta == "/api/copias":
            co, acc, extra = self.server.copias, datos.get("accion"), {}
            try:
                if acc == "ahora":
                    extra["hecha"] = co.copia_interna("manual", con_medios=True)
                elif acc == "descartar":
                    co.descartar_pendiente()
                elif acc == "restaurar":
                    r = co.restaurar_pendiente()
                    recargar_datos(self.server)
                    extra.update(r)
                    log.warning("%s ha CARGADO la copia de seguridad del %s (copia previa: %s)", usuario, r["manifest"].get("creada"), r["seguridad"])
                elif acc == "curso_nuevo":
                    if str(datos.get("confirmar", "")).strip().upper() != "ALZHEIMER":
                        raise ValueError("Para empezar un curso nuevo escribe Alzheimer en la casilla de confirmación")
                    r = co.curso_nuevo(bool(datos.get("anuncios")))
                    recargar_datos(self.server)
                    extra.update(r)
                    log.warning("%s ha EMPEZADO UN CURSO NUEVO: borrado %s (copia previa: %s)", usuario, ", ".join(r["borrados"]) or "nada", r["seguridad"])
                else:
                    raise ValueError("Acción no válida")
            except ValueError as e:
                return self.json(400, {"error": str(e)})
            return self.json(200, {"ok": True, **self.datos_copias(), **extra})

        if ruta == "/api/tablet":                       # enlace QR para preparar una tablet (un solo uso, 15 min)
            acc = datos.get("accion")
            if acc == "enlace":
                destino = datos.get("destino")
                if destino not in ("/parte", "/huelga"):
                    return self.json(400, {"error": "Destino no válido"})
                ahora = time.time()
                for k in [k for k, v in ENLACES_TABLET.items() if v["expira"] < ahora]:
                    ENLACES_TABLET.pop(k, None)
                codigo = secrets.token_urlsafe(12)
                ENLACES_TABLET[codigo] = {"destino": destino, "expira": ahora + 15 * 60, "por": usuario}
                host = (self.headers.get("Host") or "").strip()
                if not host or re.match(r"^(localhost|127\.|\[::1\])", host):
                    base = self.datos_pantallas()["base"]
                else:
                    base = f"{self.server.esquema}://{host}"
                url = f"{base}/tablet/{codigo}"
                log.info("%s ha creado un enlace para preparar la tablet de %s", usuario, destino)
                return self.json(200, {"ok": True, "url": url, "svg": mod_qr.qr_svg(url, modulo=6), "minutos": 15,
                                       "direccion": f"{base}{destino}"})
            if acc == "desconectar":
                destino = datos.get("destino")
                for d in (("/parte", "/huelga") if destino not in ("/parte", "/huelga") else (destino,)):
                    self.server.sesiones.cerrar_de_usuario(f"tablet:{d}")
                log.info("%s ha desconectado las tablets (%s)", usuario, destino or "todas")
                return self.json(200, {"ok": True})
            return self.json(400, {"error": "Acción no válida"})

        if ruta == "/api/actualizacion":
            acc = datos.get("accion")
            try:
                if acc == "instalar":
                    try:
                        self.server.copias.copia_interna("antes_de_actualizar", con_medios=False)
                    except Exception:
                        log.exception("Actualización: no se pudo hacer la copia de seguridad previa")
                    info = mod_actualizar.instalar(usuario)
                    log.info("%s ha instalado la versión %s de TrigoTV: se reinicia", usuario, info["version"])
                    mod_actualizar.reiniciar()
                    return self.json(200, {"ok": True, "reiniciando": True, **info})
                if acc == "auto_guardar":
                    c = {**mod_actualizar.AUTO_DEFECTO, **(self.cfg.get("actualizacion_auto") or {})}
                    repo = str(datos.get("repo", c["repo"])).strip()
                    repo = re.sub(r"^https?://github\.com/", "", repo).strip("/").removesuffix(".git")
                    if repo and not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}", repo):
                        raise ValueError("El repositorio tiene que ser como usuario/repositorio")
                    hora = str(datos.get("hora", c["hora"]))
                    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", hora):
                        raise ValueError("Revisa la hora de instalación")
                    modo = datos.get("modo", c["modo"])
                    if modo not in ("instalar", "ya", "avisar"):
                        raise ValueError("Modo no válido")
                    try:
                        cada = int(datos.get("cada_min", c.get("cada_min", 360)))
                    except (TypeError, ValueError):
                        cada = 360
                    if cada not in CADA_ACT:
                        raise ValueError("Cada cuánto buscar: valor no válido")
                    c.update(activa=bool(datos.get("activa", c["activa"])), repo=repo, hora=hora, modo=modo, cada_min=cada)
                    if c["activa"] and not repo:
                        raise ValueError("Para activarla, pon el repositorio de GitHub")
                    self.server.auto_act.guardar_conf(c)
                    if "token" in datos and datos["token"] != "":
                        tok = "" if datos["token"] == "-" else str(datos["token"]).strip()
                        if tok and not re.fullmatch(r"[A-Za-z0-9_]{20,255}", tok):
                            raise ValueError("Ese token no parece de GitHub")
                        self.server.avisos._guardar_secreto("github_token", tok)
                    log.info("%s ha cambiado la actualización automática (%s, %s, %s a las %s)", usuario,
                             "activada" if c["activa"] else "desactivada", repo or "sin repositorio", modo, hora)
                elif acc == "auto_buscar":
                    try:
                        self.server.auto_act.comprobar(manual=True)
                    except Exception as e:
                        raise ValueError(str(e))
                elif acc == "descartar":
                    mod_actualizar.descartar()
                elif acc == "volver":
                    mod_actualizar.volver_atras(usuario)
                    log.info("%s ha vuelto a la versión anterior de TrigoTV: se reinicia", usuario)
                    mod_actualizar.reiniciar()
                    return self.json(200, {"ok": True, "reiniciando": True})
                elif acc == "reiniciar":
                    log.info("%s ha reiniciado TrigoTV desde el panel", usuario)
                    mod_actualizar.reiniciar()
                    return self.json(200, {"ok": True, "reiniciando": True})
                else:
                    raise ValueError("Acción no válida")
            except ValueError as e:
                return self.json(400, {"error": str(e)})
            return self.json(200, {"ok": True, **self.datos_actualizacion()})

        if ruta == "/api/puesta":
            try:
                if datos.get("accion") == "confirmar":
                    paso = str(datos.get("paso", ""))
                    est = self.server.puesta.confirmar(paso, usuario)
                    log.info("%s ha confirmado el paso «%s» de la puesta en marcha", usuario, mod_puesta.TITULOS.get(paso, paso))
                else:
                    raise ValueError("Acción no válida")
            except ValueError as e:
                return self.json(400, {"error": str(e)})
            return self.json(200, {**est, "pdf": self.server.horario.info_pdf()})

        if ruta == "/api/horario":
            h, acc = self.server.horario, datos.get("accion")
            try:
                if acc == "guardar":
                    d = h.guardar_pendiente(usuario)
                    log.info("%s ha guardado el horario del profesorado (%d profesores)", usuario, len(d["profesores"]))
                elif acc == "descartar":
                    h.pendiente = None
                elif acc in ("leer_pdf", "profesores_pdf"):   # usar el PDF de Peñalara que ya se subió
                    contenido, nombre = h.pdf_guardado()
                    if not contenido:
                        raise ValueError("Todavía no se ha subido el PDF de Peñalara")
                    if acc == "profesores_pdf":
                        return self._profesores_del_pdf(contenido, usuario)
                    return self._leer_horario(contenido, nombre, usuario)
                elif acc == "borrar":
                    h.borrar()
                    log.info("%s ha borrado el horario del profesorado", usuario)
                elif acc == "propuesta":          # propuesta de cuadrante con las guardias del horario (no se guarda)
                    if not h.hay():
                        raise ValueError("Antes hay que guardar el horario del profesorado (paso 3)")
                    claves = [str(x) for x in (datos.get("tipos") or [])]
                    if not claves:
                        raise ValueError("Elige al menos un tipo de guardia")
                    cuad = mod_horario.cuadrante_de_guardias(h.datos.get("profesores", {}), self.server.guardias.franjas, claves)
                    total = sum(len(v) for k, d in cuad.items() if k != "lugar" for v in d.values())
                    if not total:
                        raise ValueError("No hay ninguna guardia de esos tipos en el horario")
                    return self.json(200, {"ok": True, "propuesta": cuad, "guardias": total})
                elif acc == "cuadrante":          # el cuadrante de guardias, sacado de las guardias del horario
                    if not h.hay():
                        raise ValueError("Antes hay que guardar el horario del profesorado (paso 3)")
                    claves = [str(x) for x in (datos.get("tipos") or [])]
                    if not claves:
                        raise ValueError("Elige al menos un tipo de guardia")
                    cuad = mod_horario.cuadrante_de_guardias(h.datos.get("profesores", {}), self.server.guardias.franjas, claves)
                    total = sum(len(v) for k, d in cuad.items() if k != "lugar" for v in d.values())
                    if not total:
                        raise ValueError("No hay ninguna guardia de esos tipos en el horario")
                    desconocidos = self.server.parte.guardar_cuadrante(cuad)
                    log.info("%s ha sacado el cuadrante de guardias del horario (%d guardias; tipos: %s)", usuario, total, ", ".join(claves))
                    return self.json(200, {"ok": True, "guardias": total, "desconocidos": desconocidos, **self.datos_horario()})
                else:
                    raise ValueError("Acción no válida")
            except ValueError as e:
                return self.json(400, {"error": str(e)})
            return self.json(200, {"ok": True, **self.datos_horario()})

        if ruta == "/api/huelgas":
            hu, acc, extra = self.server.huelgas, datos.get("accion"), {}
            try:
                if acc == "tipo":
                    cambios = {k: datos[k] for k in ("activa", "nombre", "desde", "hasta") if k in datos}
                    hu.cambiar_tipo(str(datos.get("tipo", "")), cambios, usuario)
                    if "activa" in cambios:
                        log.info("%s ha %s la %s de hoy", usuario, "activado" if cambios["activa"] else "desactivado",
                                 mod_huelgas.TIPOS.get(datos.get("tipo"), "huelga").lower())
                elif acc == "marcar":
                    hu.marcar(datos.get("codigo"), datos.get("tipos") or [], usuario, datos.get("nota") or "")
                elif acc == "nota":
                    hu.nota(datos.get("codigo"), datos.get("nota"), usuario)
                elif acc == "otro":
                    hu.otro_motivo(datos.get("codigo"), datos.get("motivo"))
                elif acc == "pasar_al_parte":
                    extra["apuntados"] = hu.pasar_al_parte(usuario)
                    log.info("%s ha pasado al parte %d ausencias por huelga", usuario, extra["apuntados"])
                else:
                    raise ValueError("Acción no válida")
            except ValueError as e:
                return self.json(400, {"error": str(e)})
            try:
                hu.sincronizar_parte()
            except Exception:
                log.exception("Huelga: error actualizando el parte")
            return self.json(200, {"ok": True, **hu.panel(), "profesores": hu.detalle(), **extra})

        if ruta == "/api/pantallas" and datos.get("accion") == "sonido":
            try:
                self.server.perfiles.cambiar_sonidos(datos.get("sonidos") or {})
            except ValueError as e:
                return self.json(400, {"error": str(e)})
            log.info("%s ha cambiado el sonido de guardias de las pantallas", usuario)
            avisador.enviar("apariencia")
            avisador.enviar("parte")
            return self.json(200, {"ok": True, **self.datos_pantallas()})

        if ruta == "/api/logos":
            try:
                r = self.server.logos.cambiar(str(datos.get("accion") or ""), str(datos.get("url") or ""), datos.get("nombre") or "")
            except ValueError as e:
                return self.json(400, {"error": str(e)})
            if datos.get("accion") in ("usar", "quitar"):
                log.info("%s ha cambiado el logo (%s)", usuario, r["activo"] or "el de siempre")
                avisador.enviar("recargar")                # las pantallas se recargan con el logo nuevo
            return self.json(200, r)

        if ruta == "/api/sorpresas":
            try:
                if datos.get("accion") == "lanzar":
                    self.server.sorpresas.lanzar(str(datos.get("id") or ""))
                    avisador.enviar("sorpresas")
                    return self.json(200, {"ok": True})
                self.server.sorpresas.guardar(datos.get("datos"))
            except ValueError as e:
                return self.json(400, {"error": str(e)})
            log.info("%s ha cambiado las sorpresas y el modo de temporada", usuario)
            avisador.enviar("sorpresas")
            return self.json(200, self.server.sorpresas.resumen())

        if ruta == "/api/pantallas" and datos.get("accion") == "vista_tema":     # vista previa de colores sin guardar
            asp = mod_perfiles.limpiar_aspecto(datos.get("aspecto"))
            a = mod_perfiles.Perfiles.apariencia({"tipo": "vista", "aspecto": asp}, self.server.apariencia.datos)
            return self.json(200, {k: a.get(k) for k in ("modo", "colores", "tamano_letra", "nombre", "secciones")})

        if ruta == "/api/pantallas" and datos.get("accion") == "probar_sonido":
            pid = str(datos.get("id") or "")
            if pid != "tablet" and not mod_perfiles.suena(self.server.perfiles.obtener(pid)):
                return self.json(400, {"error": "Esa pantalla no tiene sonido de guardias"})
            avisador.enviar("probarsonido-" + pid)
            return self.json(200, {"ok": True})

        if ruta == "/api/pantallas":
            try:
                self.server.perfiles.guardar(datos.get("pantallas"))
                if isinstance(datos.get("tablets"), dict):
                    self.server.perfiles.guardar_tablets(datos["tablets"])
            except ValueError as e:
                return self.json(400, {"error": str(e)})
            log.info("%s ha cambiado las pantallas del centro", usuario)
            avisador.enviar("tablets")
            avisador.enviar("recargar")
            return self.json(200, {"ok": True, **self.datos_pantallas()})

        if ruta == "/api/avisos":
            av, acc = self.server.avisos, datos.get("accion")
            try:
                if acc == "guardar":
                    r = av.cambiar(datos.get("avisos") or {})
                    log.info("%s ha cambiado la configuración de avisos", usuario)
                    return self.json(200, {"ok": True, **r})
                if acc == "probar":
                    return self.json(200, {"ok": True, "resultado": av.probar(), **av.para_panel()})
                if acc == "probar_personal":
                    c = mod_parte.codigo_limpio(datos.get("codigo") or "")
                    if c not in self.server.parte.profesores:
                        raise ValueError("Elige un profesor")
                    return self.json(200, {"ok": True, "resultado": av.probar_personal(c), **av.para_panel()})
                if acc == "enviar_informe":
                    mes = str(datos.get("mes") or "")
                    res = av.enviar_informe(mes)
                    log.info("%s ha enviado el informe de guardias de %s", usuario, mes)
                    return self.json(200, {"ok": True, "resultado": res, **av.para_panel()})
                raise ValueError("Acción no válida")
            except ValueError as e:
                return self.json(400, {"error": str(e)})

        if ruta == "/api/profesores":
            pa, acc, extra = self.server.parte, datos.get("accion"), {}
            try:
                if acc == "guardar":
                    pa.guardar_profesor(datos.get("codigo"), datos.get("nombre"), datos.get("pin") or None, datos.get("anterior"),
                                        datos.get("correo") if "correo" in datos else None)
                    antes, nuevo = mod_parte.codigo_limpio(datos.get("anterior") or ""), mod_parte.codigo_limpio(datos.get("codigo") or "")
                    if antes and nuevo and antes != nuevo:
                        self.server.horario.renombrar(antes, nuevo)
                elif acc == "borrar":
                    pa.borrar_profesor(datos.get("codigo"))
                elif acc == "importar":
                    extra["importados"] = pa.importar_profesores(str(datos.get("texto", ""))[:200_000])
                elif acc == "correos":
                    extra["correos"] = pa.poner_correos(str(datos.get("texto", ""))[:200_000])
                    log.info("%s ha puesto el correo a %d profesores", usuario, extra["correos"]["puestos"])
                elif acc == "pins":
                    extra["pins"] = pa.nuevos_pins(datos.get("codigos") or None, bool(datos.get("solo_sin_pin")))
                    log.info("%s ha generado %d PIN de profesores", usuario, len(extra["pins"]))
                elif acc == "probar_pin":
                    extra["resultado"] = pa.probar_pin(datos.get("codigo"), datos.get("pin"))
                elif acc == "desbloquear":
                    pa.desbloquear()
                    log.info("%s ha quitado los bloqueos de PIN", usuario)
                elif acc == "sustituto":
                    c = pa.poner_sustituto(datos.get("titular"), datos.get("sustituto") or None, datos.get("nombre") or "",
                                           datos.get("pin") or None, datos.get("codigo_nuevo") or "", datos.get("desde") or "",
                                           datos.get("hasta") or "")
                    log.info("%s ha puesto a %s como sustituto de %s", usuario, pa.nombre(c), pa.nombre(mod_parte.codigo_limpio(datos.get("titular") or "")))
                elif acc == "quitar_sustituto":
                    pa.quitar_sustituto(datos.get("codigo"))
                    log.info("%s ha terminado la sustitución de %s", usuario, pa.nombre(mod_parte.codigo_limpio(datos.get("codigo") or "")))
                elif acc == "pin_codigo":
                    extra["pin_codigo"] = pa.pin_es_codigo(datos.get("codigos") or None)
                    log.info("%s ha puesto el código como clave a %d profesores", usuario, extra["pin_codigo"]["puestos"])
                elif acc == "cuadrante":
                    extra["desconocidos"] = pa.guardar_cuadrante(datos.get("cuadrante") or {})
                    log.info("%s ha guardado el cuadrante semanal de guardias", usuario)
                else:
                    raise ValueError("Acción no válida")
            except ValueError as e:
                return self.json(400, {"error": str(e)})
            return self.json(200, {"ok": True, "profesores": pa.lista_profesores(), "cuadrante": pa.cuadrante,
                                   "rechazos": list(pa.rechazos), "bloqueos": pa.bloqueos(), **extra})

        if ruta == "/api/solar":
            so = self.server.solar
            if datos.get("accion") == "probar":
                return self.json(200, so.probar(datos))
            if datos.get("accion") == "instalaciones":        # Solar.web: a qué instalaciones da acceso la clave
                try:
                    return self.json(200, {"ok": True, "instalaciones": so.instalaciones()})
                except (ValueError, RuntimeError) as e:
                    return self.json(400, {"error": str(e)})
            if datos.get("accion") == "actualizar":
                so.ahora.set()
                return self.json(200, {"ok": True, **so.resumen()})
            try:
                r = so.cambiar(datos, guardar_config_claves)
            except ValueError as e:
                return self.json(400, {"error": str(e)})
            log.info("%s ha cambiado la configuración de la fotovoltaica (%s, %s)", usuario, r["fuente"],
                     "activada" if r["activo"] else "desactivada")
            return self.json(200, {"ok": True, **r})

        if ruta == "/api/tiempo":
            t = self.server.tiempo
            if datos.get("accion") == "actualizar":
                t.ahora.set()
                return self.json(200, {"ok": True, **t.resumen()})
            try:
                r = t.cambiar(datos, guardar_config_claves)
            except ValueError as e:
                return self.json(400, {"error": str(e)})
            log.info("%s ha cambiado la configuración del tiempo (estación %s)", usuario, r["estacion"])
            return self.json(200, {"ok": True, **r})

        if ruta == "/api/intervalo_raices":
            try:
                minutos = int(datos.get("cada_min", 0))
                cambiar_intervalo(self.cfg, minutos)
            except (ValueError, TypeError):
                return self.json(400, {"error": "Elige un intervalo entre 15 minutos y 24 horas"})
            log.info("%s ha cambiado la actualización de Raíces a cada %s", usuario,
                     f"{minutos} min" if minutos < 60 else f"{minutos // 60} h")
            return self.json(200, {"ok": True, "cada_min": minutos})

        if ruta == "/api/codigo2fa":
            try:
                if datos.get("cancelar"):
                    codigo2fa.cancelar()
                    log.info("%s ha cancelado la petición del código de verificación", usuario)
                else:
                    codigo2fa.responder(str(datos.get("codigo", "")))
                    log.info("%s ha introducido el código de verificación de Raíces", usuario)
            except ValueError as e:
                return self.json(400, {"error": str(e)})
            return self.json(200, {"ok": True})

        return self.json(404, {"error": "No encontrado"})

    def api_login(self, datos):
        nombre = str(datos.get("usuario", "")).strip()[:64]
        clave = str(datos.get("clave", ""))[:256]
        ip = self.ip()
        espera = self.server.bloqueos.bloqueado(ip, nombre)
        if espera:
            log.warning("Inicio de sesión bloqueado: %s desde %s", nombre, ip)
            return self.json(429, {"error": f"Demasiados intentos fallidos. Prueba dentro de {espera // 60 + 1} minutos."})
        if not self.server.usuarios.comprobar(nombre, clave):
            self.server.bloqueos.fallo(ip, nombre)
            log.warning("Inicio de sesión FALLIDO: '%s' desde %s", nombre, ip)
            time.sleep(0.5)
            return self.json(401, {"error": "Usuario o contraseña incorrectos"})
        self.server.bloqueos.exito(ip, nombre)
        token, dur = self.server.sesiones.crear(nombre, bool(datos.get("recordar")))
        rol = self.server.usuarios.rol(nombre)
        log.info("Sesión iniciada: %s (%s) desde %s", nombre, rol, ip)
        return self.json(200, {"ok": True, "rol": rol}, [("Set-Cookie", self.cookie(token, dur))])

    def api_usuarios(self, yo, datos):
        acc, nombre = datos.get("accion"), str(datos.get("nombre", "")).strip()
        us, ses = self.server.usuarios, self.server.sesiones
        try:
            if acc == "crear":
                us.crear(nombre, str(datos.get("clave", "")), datos.get("rol", "usuario"))
            elif acc == "clave":
                us.cambiar_clave(nombre, str(datos.get("clave", "")))
                ses.cerrar_de_usuario(nombre, salvo_token=self.token() if nombre == yo else None)
            elif acc == "rol":
                us.cambiar_rol(nombre, datos.get("rol"))
            elif acc == "borrar":
                if nombre == yo:
                    raise ValueError("No puedes borrar tu propio usuario")
                us.borrar(nombre)
                ses.cerrar_de_usuario(nombre)
            else:
                raise ValueError("Acción no válida")
        except ValueError as e:
            return self.json(400, {"error": str(e)})
        log.info("%s: usuario '%s' → %s", yo, nombre, acc)
        return self.json(200, {"ok": True, "usuarios": us.listar()})

    # ------------------------------------------------ contenido
    def eventos_raices(self) -> dict:
        try:
            return json.loads((DATOS / "eventos.json").read_text(encoding="utf-8"))
        except Exception:
            return {}

    def eventos_combinados(self) -> dict:
        """Agenda de las pantallas: eventos de Raíces (solo lectura) + eventos creados desde la web."""
        raices = self.eventos_raices()
        lista = [{**e, "origen": "raices"} for e in raices.get("eventos", [])]
        lista += [contenido.evento_para_pantalla(e) for e in self.server.eventos.todos()]
        lista.sort(key=lambda e: e["inicio"])
        return {"actualizado": raices.get("actualizado", ""), "eventos": lista}

    def api_eventos(self, usuario, datos):
        ev = self.server.eventos
        try:
            acc = datos.get("accion")
            if datos.get("origen") == "raices":
                raise ValueError("Los eventos de Raíces son de solo lectura: no se pueden modificar ni borrar desde TrigoTV")
            if acc == "guardar":
                e = ev.guardar(datos.get("evento") or {}, usuario)
                log.info("%s ha guardado el evento «%s» (%s)", usuario, e["titulo"][:60], e["inicio"])
            elif acc == "borrar":
                ev.borrar(str(datos.get("id", "")))
                log.info("%s ha borrado un evento del centro", usuario)
            else:
                raise ValueError("Acción no válida")
        except ValueError as e:
            return self.json(400, {"error": str(e)})
        avisador.enviar("eventos")
        return self.json(200, {"ok": True, "centro": ev.todos()})

    def noticias_combinadas(self) -> dict:
        web = {}
        try:
            web = json.loads((DATOS / "noticias.json").read_text(encoding="utf-8"))
        except Exception:
            pass
        propias = [contenido.para_pantalla(n) for n in self.server.noticias.publicadas()]
        de_web = [{**n, "origen": "web"} for n in web.get("noticias", [])]
        return {"actualizado": web.get("actualizado", ""), "noticias": propias + de_web}

    def servir_medio(self, ruta):
        r = contenido.RE_MEDIO.match(ruta)
        archivo = (DIR / "medios" / f"{r.group(1)}.{r.group(2)}") if r else None
        if not archivo or not archivo.is_file():
            return self.responder(404, "No encontrado")
        tam = archivo.stat().st_size
        mime = contenido.TIPOS_MEDIO[r.group(2)][0]
        inicio, fin, codigo = 0, tam - 1, 200
        rango = self.headers.get("Range", "")
        m = re.match(r"bytes=(\d*)-(\d*)$", rango.strip())
        if m and (m.group(1) or m.group(2)):          # los vídeos piden trozos para poder avanzar
            if m.group(1):
                inicio = int(m.group(1))
                fin = min(int(m.group(2)), tam - 1) if m.group(2) else tam - 1
            else:
                inicio = max(0, tam - int(m.group(2)))
            if inicio > fin or inicio >= tam:
                return self.responder(416, "", extra=[("Content-Range", f"bytes */{tam}")])
            codigo = 206
        self.send_response(codigo)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(fin - inicio + 1))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "private, max-age=604800, immutable")
        if codigo == 206:
            self.send_header("Content-Range", f"bytes {inicio}-{fin}/{tam}")
        self.cabeceras_seguridad()
        self.end_headers()
        if self.command == "HEAD":
            return
        try:
            with open(archivo, "rb") as f:
                f.seek(inicio)
                restante = fin - inicio + 1
                while restante > 0:
                    trozo = f.read(min(256 * 1024, restante))
                    if not trozo:
                        break
                    self.wfile.write(trozo)
                    restante -= len(trozo)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def api_logo_vectorial(self):
        usuario, rol = self.quien()
        origen = self.headers.get("Origin")
        if self.headers.get("X-Subida") != "1" or (origen and urllib.parse.urlsplit(origen).netloc != self.headers.get("Host")):
            self.close_connection = True
            return self.json(403, {"error": "Petición no permitida"})
        if rol != "admin":
            self.close_connection = True
            return self.json(403, {"error": "Solo administradores"})
        try:
            longitud = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            longitud = 0
        if not 0 < longitud <= 60 * 1024 * 1024:
            return self.json(400, {"error": "El archivo está vacío o pasa de 60 MB"})
        nombre = urllib.parse.unquote(self.headers.get("X-Nombre") or "logo")[:80]
        try:
            png = contenido.logo_de_vectorial(self.rfile.read(longitud))
            r = contenido.guardar_subida(io.BytesIO(png), len(png), DIR / "medios", 20 * 1024 * 1024, ("imagen",))
            datos = self.server.logos.cambiar("anadir", r["url"], Path(nombre).stem)
        except ValueError as e:
            return self.json(400, {"error": str(e)})
        except Exception:
            log.exception("No se pudo convertir el logo %s", nombre)
            return self.json(400, {"error": "No se pudo leer ese archivo. Exporta el logo a SVG o PNG."})
        log.info("%s ha subido un logo desde %s", usuario, nombre)
        return self.json(200, datos)

    def api_subir(self, clases=("imagen", "video"), max_mb=None):
        usuario, rol = self.quien()
        longitud = int(self.headers.get("Content-Length") or 0)
        # Cabecera propia obligatoria: un formulario de otra web no puede enviarla (protección CSRF)
        origen = self.headers.get("Origin")
        if self.headers.get("X-Subida") != "1" or (origen and urllib.parse.urlsplit(origen).netloc != self.headers.get("Host")):
            self.close_connection = True
            return self.json(403, {"error": "Petición no permitida"})
        if rol != "admin":
            self.close_connection = True
            return self.json(403, {"error": "Solo administradores"})
        try:
            r = contenido.guardar_subida(self.rfile, longitud, DIR / "medios", (max_mb or self.cfg["max_subida_mb"]) * 1024 * 1024, clases)
        except ValueError as e:
            self.close_connection = True
            return self.json(400, {"error": str(e)})
        log.info("%s ha subido %s (%.1f MB)", usuario, {"imagen": "una imagen", "audio": "un sonido"}.get(r["tipo"], "un vídeo"), r["bytes"] / 1048576)
        return self.json(200, r)

    def api_subir_profesores(self, cuadrante=False, correos=False):
        """Lista de profesores o cuadrante semanal en CSV o Excel (cuerpo de la petición = el archivo)."""
        usuario, rol = self.quien()
        longitud = int(self.headers.get("Content-Length") or 0)
        origen = self.headers.get("Origin")
        if self.headers.get("X-Subida") != "1" or (origen and urllib.parse.urlsplit(origen).netloc != self.headers.get("Host")):
            self.close_connection = True
            return self.json(403, {"error": "Petición no permitida"})
        if rol != "admin":
            self.close_connection = True
            return self.json(403, {"error": "Solo administradores"})
        if longitud <= 0 or longitud > mod_guardias.MAX_ARCHIVO:
            self.close_connection = True
            return self.json(400, {"error": "El archivo está vacío o supera los 5 MB"})
        contenido = self.rfile.read(longitud)
        nombre = urllib.parse.unquote(self.headers.get("X-Nombre", "profesores.csv"))
        pa = self.server.parte
        if correos:
            try:
                r = pa.correos_de_archivo(contenido, nombre)
            except ValueError as e:
                return self.json(400, {"error": str(e)})
            except Exception:
                log.exception("Error leyendo los correos")
                return self.json(400, {"error": "No se pudo leer el archivo. Comprueba que es un .csv o un Excel (.xlsx)"})
            log.info("%s ha cargado los correos desde %s: %d puestos", usuario, Path(nombre).name, r["puestos"])
            return self.json(200, {"ok": True, "correos": r, "profesores": pa.lista_profesores()})
        if cuadrante:
            try:
                r = pa.importar_cuadrante(contenido, nombre)
            except ValueError as e:
                return self.json(400, {"error": str(e)})
            except Exception:
                log.exception("Error leyendo el cuadrante")
                return self.json(400, {"error": "No se pudo leer el archivo. Comprueba que es un .csv o un Excel (.xlsx)"})
            log.info("%s ha cargado el cuadrante desde %s: %d guardias", usuario, Path(nombre).name, r["guardias"])
            return self.json(200, {"ok": True, **r, "profesores": pa.lista_profesores()})
        try:
            r = pa.importar_archivo(contenido, nombre)
        except ValueError as e:
            return self.json(400, {"error": str(e)})
        except Exception:
            log.exception("Error leyendo la lista de profesores")
            return self.json(400, {"error": "No se pudo leer el archivo. Comprueba que es un .csv o un Excel (.xlsx)"})
        log.info("%s ha cargado %s: %d profesores nuevos, %d ya estaban", usuario, Path(nombre).name, len(r["nuevos"]), r["repetidos"])
        return self.json(200, {"ok": True, **r, "profesores": pa.lista_profesores(), "cuadrante": pa.cuadrante})

    def datos_actualizacion(self) -> dict:
        r = mod_actualizar.resumen()
        aa = getattr(self.server, "auto_act", None)
        if aa:
            r["auto"] = {**mod_actualizar.AUTO_DEFECTO, **(self.cfg.get("actualizacion_auto") or {}),
                         "token_guardado": bool(self.server.avisos._secreto("github_token")), "estado": aa.estado()}
        return r

    def api_subir_actualizacion(self):
        """Paquete .ttu (cuerpo de la petición = el archivo). Se comprueba y queda preparado; no se instala todavía."""
        usuario, rol = self.quien()
        longitud = int(self.headers.get("Content-Length") or 0)
        origen = self.headers.get("Origin")
        if self.headers.get("X-Subida") != "1" or (origen and urllib.parse.urlsplit(origen).netloc != self.headers.get("Host")):
            self.close_connection = True
            return self.json(403, {"error": "Petición no permitida"})
        if rol != "admin":
            self.close_connection = True
            return self.json(403, {"error": "Solo administradores"})
        if longitud <= 0 or longitud > mod_actualizar.MAX_PAQUETE:
            self.close_connection = True
            return self.json(400, {"error": "El archivo está vacío o es demasiado grande"})
        contenido = self.rfile.read(longitud)
        try:
            info = mod_actualizar.revisar(contenido, mod_actualizar.en_uso()["version"] or VERSION)
        except ValueError as e:
            log.warning("%s ha subido un paquete de actualización no válido: %s", usuario, e)
            return self.json(400, {"error": str(e)})
        except Exception:
            log.exception("Error revisando el paquete de actualización")
            return self.json(400, {"error": "No se pudo leer el paquete"})
        log.info("%s ha subido el paquete de la versión %s (preparado, sin instalar)", usuario, info["version"])
        return self.json(200, {"ok": True, **self.datos_actualizacion()})

    def api_subir_horario(self, modo="subir"):
        """PDF con el horario de todo el profesorado (cuerpo de la petición = el archivo). Se lee y queda pendiente
        de revisar; no se guarda hasta que jefatura pulsa «Guardar el horario»."""
        usuario, rol = self.quien()
        longitud = int(self.headers.get("Content-Length") or 0)
        origen = self.headers.get("Origin")
        if self.headers.get("X-Subida") != "1" or (origen and urllib.parse.urlsplit(origen).netloc != self.headers.get("Host")):
            self.close_connection = True
            return self.json(403, {"error": "Petición no permitida"})
        if rol != "admin":
            self.close_connection = True
            return self.json(403, {"error": "Solo administradores"})
        if longitud <= 0 or longitud > mod_horario.MAX_PDF:
            self.close_connection = True
            return self.json(400, {"error": "El archivo está vacío o supera los 40 MB"})
        contenido = self.rfile.read(longitud)
        nombre = urllib.parse.unquote(self.headers.get("X-Nombre", "horario.pdf"))
        if not contenido.startswith(b"%PDF"):
            return self.json(400, {"error": "Ese archivo no es un PDF. Sube el PDF con el horario de todo el profesorado"})
        # el PDF se guarda: con subirlo una vez (en el paso 1, 2 o 3) sirve para los demás pasos
        self.server.horario.guardar_pdf(contenido, nombre)
        if modo == "profesores":
            return self._profesores_del_pdf(contenido, usuario)
        if modo == "sesiones":                       # paso 1: proponer las sesiones con las filas de hora del PDF (no se guarda nada)
            try:
                r = mod_horario.sesiones_del_pdf(contenido)
            except ValueError as e:
                return self.json(400, {"error": str(e)})
            except Exception:
                log.exception("Error sacando las sesiones del PDF de horarios")
                return self.json(400, {"error": "No se pudo leer el PDF"})
            log.info("%s ha sacado %d sesiones del PDF %s", usuario, len(r["sesiones"]), Path(nombre).name)
            return self.json(200, r)
        return self._leer_horario(contenido, nombre, usuario)

    def _profesores_del_pdf(self, contenido, usuario):
        """Paso 2: crea el profesorado con las cabeceras del PDF de Peñalara (PIN = su código)."""
        if not self.server.puesta.hecho("sesiones"):
            return self.json(400, {"error": "Antes hay que confirmar el paso 1 (sesiones del centro)"})
        try:
            leido = mod_horario.profesores_del_pdf(contenido)
        except ValueError as e:
            return self.json(400, {"error": str(e)})
        except Exception:
            log.exception("Error sacando el profesorado del PDF")
            return self.json(400, {"error": "No se pudo leer el PDF"})
        r = self.server.parte.importar_de_pdf(leido["profesores"])
        log.info("%s ha creado el profesorado desde el PDF: %d nuevos, %d ya estaban", usuario, len(r["nuevos"]), r["ya_estaban"])
        return self.json(200, {"ok": True, **r, "en_pdf": len(leido["profesores"]), "sin_nombre": leido["sin_nombre"],
                               "sin_cabecera": leido["sin_cabecera"]})

    def _leer_horario(self, contenido, nombre, usuario):
        pu = self.server.puesta
        for paso, txt in (("sesiones", "1 (sesiones del centro)"), ("profesores", "2 (profesorado)")):
            if not pu.hecho(paso):
                return self.json(400, {"error": f"Antes de subir el horario hay que confirmar el paso {txt} en "
                                                "Profesorado › Puesta en marcha: el horario se lee con esas sesiones y esos nombres"})
        pa = self.server.parte
        profes = {c: p["nombre"] for c, p in pa.profesores.items()}
        if not profes:
            return self.json(400, {"error": "Antes hay que cargar la lista de profesores (Profesorado › Profesores y PIN)"})
        try:
            r = self.server.horario.leer(contenido, nombre, profes, self.server.guardias.franjas)
        except ValueError as e:
            return self.json(400, {"error": str(e)})
        except Exception:
            log.exception("Error leyendo el PDF de horarios")
            return self.json(400, {"error": "No se pudo leer el PDF. Si es un PDF escaneado (una foto), no tiene texto que leer"})
        log.info("%s ha subido el horario %s: %d profesores reconocidos en %d páginas", usuario, Path(nombre).name,
                 len(r["horarios"]), r["paginas"])
        return self.json(200, self.datos_horario())

    def api_subir_copia(self):
        """Archivo .ttv (cuerpo de la petición). Se comprueba y queda a la espera de que jefatura pulse «Cargar»."""
        usuario, rol = self.quien()
        longitud = int(self.headers.get("Content-Length") or 0)
        origen = self.headers.get("Origin")
        if self.headers.get("X-Subida") != "1" or (origen and urllib.parse.urlsplit(origen).netloc != self.headers.get("Host")):
            self.close_connection = True
            return self.json(403, {"error": "Petición no permitida"})
        if rol != "admin":
            self.close_connection = True
            return self.json(403, {"error": "Solo administradores"})
        if longitud <= 0 or longitud > 2 * 1024 ** 3:
            self.close_connection = True
            return self.json(400, {"error": "El archivo está vacío o es demasiado grande"})
        co = self.server.copias
        tmp = mod_copias.archivo_temporal(co.dir_copias / "tmp")
        try:
            with open(tmp, "wb") as f:
                quedan = longitud
                while quedan > 0:
                    trozo = self.rfile.read(min(quedan, 1024 * 1024))
                    if not trozo:
                        raise ValueError("La subida se cortó: vuelve a intentarlo")
                    f.write(trozo)
                    quedan -= len(trozo)
            co.descartar_pendiente()
            m = co.guardar_pendiente(tmp)
        except ValueError as e:
            tmp.unlink(missing_ok=True)
            return self.json(400, {"error": str(e)})
        except Exception:
            tmp.unlink(missing_ok=True)
            log.exception("Error leyendo una copia de seguridad")
            return self.json(400, {"error": "No se pudo leer el archivo: ¿es una copia de TrigoTV (.ttv)?"})
        log.info("%s ha subido una copia de seguridad del %s para revisarla", usuario, m.get("creada"))
        return self.json(200, self.datos_copias())

    def datos_copias(self):
        co = self.server.copias
        return {"version": VERSION, "lista": co.listar(), "actual": co.resumen_actual(),
                "pendiente": co.pendiente["manifest"] if co.pendiente else None}

    def datos_horario(self):
        h, pa = self.server.horario, self.server.parte
        nombres = {c: p["nombre"] for c, p in pa.profesores.items()}
        pend = h.pendiente
        return {"guardado": {k: v for k, v in h.datos.items() if k != "profesores"} if h.hay() else None,
                "pdf": h.info_pdf(),
                "horarios": h.datos.get("profesores", {}),
                "pendiente": ({k: v for k, v in pend.items()} if pend else None),
                "nombres": nombres, "franjas": self.server.guardias.franjas, "dias": mod_horario.DIAS,
                "tipos_guardia": mod_horario.tipos_de_guardia(h.datos.get("profesores", {}), self.server.guardias.franjas)}

    def api_subir_guardias(self):
        usuario, rol = self.quien()
        longitud = int(self.headers.get("Content-Length") or 0)
        origen = self.headers.get("Origin")
        if self.headers.get("X-Subida") != "1" or (origen and urllib.parse.urlsplit(origen).netloc != self.headers.get("Host")):
            self.close_connection = True
            return self.json(403, {"error": "Petición no permitida"})
        if rol != "admin":
            self.close_connection = True
            return self.json(403, {"error": "Solo administradores"})
        if longitud <= 0 or longitud > mod_guardias.MAX_ARCHIVO:
            self.close_connection = True
            return self.json(400, {"error": "El archivo está vacío o supera los 5 MB"})
        contenido = self.rfile.read(longitud)
        nombre = urllib.parse.unquote(self.headers.get("X-Nombre", "guardias.csv"))
        try:
            d = self.server.guardias.cargar(contenido, nombre, self.headers.get("X-Fecha", ""), usuario)
        except ValueError as e:
            return self.json(400, {"error": str(e)})
        except Exception:
            log.exception("Error leyendo el archivo de guardias")
            return self.json(400, {"error": "No se pudo leer el archivo. Comprueba que es un Excel (.xlsx) o un .csv"})
        log.info("%s ha cargado las guardias del %s (%s, %d guardias)", usuario, d["fecha"], d["archivo"], len(d["filas"]))
        avisador.enviar("guardias")
        return self.json(200, {"ok": True, "datos": d})

    def api_noticias(self, usuario, datos):
        ns = self.server.noticias
        try:
            acc = datos.get("accion")
            if acc == "guardar":
                n = ns.guardar(datos.get("noticia") or {}, usuario)
                log.info("%s ha guardado la noticia «%s»", usuario, n["titulo"][:60])
            elif acc == "borrar":
                ns.borrar(str(datos.get("id", "")))
                log.info("%s ha borrado una noticia", usuario)
            elif acc == "mover":
                ns.mover(str(datos.get("id", "")), -1 if datos.get("direccion") == "arriba" else 1)
            else:
                raise ValueError("Acción no válida")
        except ValueError as e:
            return self.json(400, {"error": str(e)})
        avisador.enviar("noticias")
        return self.json(200, {"ok": True, "noticias": ns.todas()})

    # ------------------------------------------------ avisos en tiempo real
    def sse(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Accel-Buffering", "no")   # para nginx
        self.cabeceras_seguridad()
        self.end_headers()
        self.close_connection = True
        q = avisador.suscribir()
        try:
            ver = mod_actualizar.en_uso()["version"] or VERSION    # las pantallas se recargan solas si cambia (actualización)
            self.wfile.write(f"retry: 5000\nevent: hola\ndata: {json.dumps({'version': ver})}\n\n".encode())
            self.wfile.flush()
            while True:
                try:
                    tipo = q.get(timeout=20)
                    self.wfile.write(f"event: {tipo}\ndata: {{}}\n\n".encode())
                except queue.Empty:
                    self.wfile.write(b": latido\n\n")   # mantiene viva la conexión
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            avisador.baja(q)

    def log_message(self, fmt, *args):
        pass  # silencioso; los eventos importantes ya se registran


def pedir_clave(nombre) -> str:
    while True:
        c1 = getpass.getpass(f"Contraseña para '{nombre}' (mín. 8 caracteres): ")
        c2 = getpass.getpass("Repítela: ")
        if c1 != c2:
            print("No coinciden, otra vez.")
        elif len(c1) < 8:
            print("Demasiado corta.")
        else:
            return c1


def crear_admin_inicial(usuarios):
    """Si no hay usuarios, crea 'admin' con contraseña aleatoria. Devuelve la contraseña (o None)."""
    if not usuarios.vacio():
        return None
    clave = secrets.token_urlsafe(12)
    usuarios.crear("admin", clave, "admin")
    aviso = DIR / "PRIMER_ACCESO.txt"
    aviso.write_text(f"Usuario: admin\nContraseña: {clave}\n\nCámbiala en el panel de administración y borra este archivo.\n",
                     encoding="utf-8")
    try:
        aviso.chmod(0o600)
    except Exception:
        pass
    # La contraseña NO va al registro (lo ven todos los administradores y queda en disco):
    # solo a la consola, a PRIMER_ACCESO.txt y a la ventana del programa de escritorio.
    log.warning("PRIMER ARRANQUE: creado el usuario 'admin'. Su contraseña está en %s", aviso)
    if sys.stdout and hasattr(sys.stdout, "isatty") and sys.stdout.isatty():
        print(f"\n{'=' * 60}\n  PRIMER ARRANQUE · usuario: admin   contraseña: {clave}\n"
              f"  Cámbiala al entrar en /admin.\n{'=' * 60}\n", flush=True)
    return clave


def recargar_datos(servidor):
    """Tras cargar una copia o empezar un curso nuevo: vuelve a leer los datos del disco sin parar TrigoTV."""
    cfg = servidor.cfg
    try:
        nueva = json.loads((DIR / "config.json").read_text(encoding="utf-8"))
        for k, v in nueva.items():
            if k not in mod_copias.CONFIG_LOCAL and k in cfg:
                cfg[k] = v
    except Exception:
        log.exception("Recarga: config.json")
    servidor.usuarios = Usuarios(DIR / "usuarios.json")
    servidor.apariencia = contenido.Apariencia(DIR / "apariencia.json")
    servidor.noticias = contenido.NoticiasPropias(DIR / "noticias_centro.json", DIR / "medios")
    servidor.sorpresas = mod_sorpresas.Sorpresas(DIR / "sorpresas.json")
    servidor.logos = contenido.Logos(DIR / "logos.json", DIR / "medios")
    servidor.noticias.otros_en_uso = lambda: servidor.sorpresas.medios_en_uso() | servidor.logos.en_uso()
    servidor.eventos = contenido.EventosPropios(DIR / "eventos_centro.json")
    servidor.guardias = mod_guardias.Guardias(DIR)
    servidor.parte = mod_parte.Parte(DIR, lambda: servidor.guardias.franjas,
                                     lambda: (avisador.enviar("parte"), avisador.enviar("guardias")))
    servidor.perfiles = mod_perfiles.Perfiles(DIR / "pantallas.json")
    servidor.horario = mod_horario.Horario(DIR)
    servidor.huelgas = mod_huelgas.Huelgas(DIR, servidor.parte, lambda: avisador.enviar("huelga"),
                                           mod_horario.HorarioEfectivo(servidor.horario, servidor.parte.titular_de))
    servidor.puesta = mod_puesta.Puesta(DIR, servidor)
    servidor.avisos.parte = servidor.parte
    servidor.redes_pantalla = [ipaddress.ip_network(r, strict=False) for r in cfg.get("redes_pantalla", [])]
    for canal in ("recargar", "parte", "guardias", "huelga", "eventos", "noticias", "apariencia", "sorpresas"):
        try:
            avisador.enviar(canal)
        except Exception:
            pass
    log.info("Datos recargados")


def arrancar(cfg, usuarios=None):
    """Crea el servidor web y lanza los hilos de actualización.
    Devuelve el servidor (sin llamar a serve_forever). Lanza OSError si el puerto está ocupado."""
    preparar_datos()
    usuarios = usuarios or Usuarios(DIR / "usuarios.json")

    servidor = ThreadingHTTPServer(("0.0.0.0", cfg["puerto"]), Manejador)   # primero: falla si el puerto está ocupado
    if not mod_actualizar.en_uso()["version"]:
        mod_actualizar._activo.update(base=VERSION, version=VERSION)
    mod_actualizar.confirmar_cuando_vaya_bien()          # una versión recién instalada que arranca bien se da por buena
    servidor.daemon_threads = True
    servidor.cfg = cfg
    servidor.usuarios = usuarios
    servidor.sesiones = Sesiones(DIR / "sesiones.json", cfg["duracion_sesion_horas"], cfg["recordar_sesion_dias"])
    servidor.bloqueos = Bloqueos()
    servidor.apariencia = contenido.Apariencia(DIR / "apariencia.json")
    servidor.noticias = contenido.NoticiasPropias(DIR / "noticias_centro.json", DIR / "medios")
    servidor.sorpresas = mod_sorpresas.Sorpresas(DIR / "sorpresas.json")
    servidor.logos = contenido.Logos(DIR / "logos.json", DIR / "medios")
    servidor.noticias.otros_en_uso = lambda: servidor.sorpresas.medios_en_uso() | servidor.logos.en_uso()
    servidor.eventos = contenido.EventosPropios(DIR / "eventos_centro.json")
    servidor.guardias = mod_guardias.Guardias(DIR)
    servidor.tiempo = mod_tiempo.Tiempo(DATOS, cfg, lambda: avisador.enviar("tiempo"))
    servidor.solar = mod_solar.Solar(DATOS, cfg, lambda: avisador.enviar("solar"),
                                     almacen=lambda: getattr(servidor, "avisos", None), guardar_config=guardar_config_claves)
    servidor.parte = mod_parte.Parte(DIR, lambda: servidor.guardias.franjas,
                                     lambda: (avisador.enviar("parte"), avisador.enviar("guardias")))
    servidor.perfiles = mod_perfiles.Perfiles(DIR / "pantallas.json")
    servidor.copias = mod_copias.Copias(DIR, VERSION, lambda: servidor.apariencia.datos.get("subtitulo") or "IES Felipe Trigo")

    def hilo_copias():
        while True:
            try:
                n = servidor.copias.automatica()
                if n:
                    log.info("Copia de seguridad diaria: %s", n)
            except Exception:
                log.exception("No se pudo hacer la copia de seguridad diaria")
            time.sleep(3 * 3600)
    threading.Thread(target=hilo_copias, daemon=True, name="copias").start()
    servidor.horario = mod_horario.Horario(DIR)
    servidor.huelgas = mod_huelgas.Huelgas(DIR, servidor.parte, lambda: avisador.enviar("huelga"),
                                           mod_horario.HorarioEfectivo(servidor.horario, servidor.parte.titular_de))
    servidor.puesta = mod_puesta.Puesta(DIR, servidor)

    def hilo_huelga_parte():
        while True:
            try:
                servidor.huelgas.sincronizar_parte()
            except Exception:
                log.exception("Huelga: error apuntando ausencias en el parte")
            try:
                servidor.parte.repartir()                 # reparto automático de grupos (si está activado)
            except Exception:
                log.exception("Parte: error en el reparto automático")
            time.sleep(20)
    threading.Thread(target=hilo_huelga_parte, daemon=True, name="huelga-parte").start()
    servidor.avisos = mod_avisos.Avisos(DIR, cfg, servidor.parte, guardar_config_claves,
                                        al_alertar=lambda: (avisador.enviar("parte"), avisador.enviar("guardias")),
                                        centro=lambda: servidor.apariencia.datos.get("subtitulo") or "IES Felipe Trigo")
    servidor.solar.mover_clave_antigua()
    # actualización automática desde GitHub: viene activada (se instala sola a la hora elegida)
    preparar_actualizacion_auto(cfg)
    servidor.auto_act = AutoActualizacion(
        conf=lambda: conf_auto(cfg.get("actualizacion_auto") or {}),
        guardar_conf=lambda c: (cfg.__setitem__("actualizacion_auto", c), guardar_config_claves({"actualizacion_auto": c})),
        token=lambda: servidor.avisos._secreto("github_token"),
        version_en_uso=lambda: mod_actualizar.en_uso()["version"] or VERSION,
        avisar=lambda asunto, texto: servidor.avisos.enviar(asunto, texto),
        antes_de_instalar=lambda: servidor.copias.copia_interna("antes_de_actualizar", con_medios=False), cfg=cfg)
    threading.Thread(target=servidor.auto_act.bucle, daemon=True, name="actualizacion-auto").start()

    def limpieza_diaria():
        while True:
            try:
                servidor.noticias.limpiar_huerfanos(otros_en_uso=servidor.sorpresas.medios_en_uso() | servidor.logos.en_uso())
            except Exception:
                log.exception("Error limpiando archivos subidos sin usar")
            time.sleep(6 * 3600)
    threading.Thread(target=limpieza_diaria, name="limpieza", daemon=True).start()
    servidor.redes_pantalla = [ipaddress.ip_network(r, strict=False) for r in cfg["redes_pantalla"]]

    esquema = "http"
    if cfg["https_certificado"] and cfg["https_clave"]:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(DIR / cfg["https_certificado"], DIR / cfg["https_clave"])
        servidor.socket = ctx.wrap_socket(servidor.socket, server_side=True, do_handshake_on_connect=False)
        esquema = "https"
    servidor.seguro = esquema == "https" or cfg["detras_de_proxy_https"]
    servidor.esquema = esquema

    hilos = [
        threading.Thread(target=hilo_vigilar_jsp, args=(cfg,), name="jsp", daemon=True),
        threading.Thread(target=hilo_noticias, args=(cfg,), name="noticias", daemon=True),
        threading.Thread(target=hilo_vigilar_pagina, name="pagina", daemon=True),
        threading.Thread(target=servidor.tiempo.hilo, name="tiempo", daemon=True),
        threading.Thread(target=servidor.solar.hilo, name="solar", daemon=True),
        threading.Thread(target=servidor.avisos.hilo, name="avisos-arranque", daemon=True),
    ]
    if cfg["comando_descarga_jsp"]:
        hilos.append(threading.Thread(target=hilo_descargar_jsp, args=(cfg,), name="descarga", daemon=True))
    for h in hilos:
        h.start()

    if not servidor.seguro:
        log.warning("Sin HTTPS: las contraseñas viajan sin cifrar. Para acceder desde el exterior "
                    "configura https_certificado/https_clave o pon el kiosko detrás de un proxy HTTPS.")
    if servidor.redes_pantalla:
        log.info("Pantallas sin inicio de sesión desde: %s", ", ".join(cfg["redes_pantalla"]))
    log.info("Datos en %s", DIR)
    log.info("TrigoTV disponible en %s://<IP-del-servidor>:%d/  ·  administración en /admin", esquema, cfg["puerto"])
    return servidor


def main():
    ap = argparse.ArgumentParser(description="Servidor de TrigoTV")
    ap.add_argument("--crear-usuario", metavar="NOMBRE")
    ap.add_argument("--admin", action="store_true", help="con --crear-usuario: crear como administrador")
    ap.add_argument("--cambiar-clave", metavar="NOMBRE")
    args = ap.parse_args()

    usuarios = Usuarios(DIR / "usuarios.json")
    if args.crear_usuario:
        usuarios.crear(args.crear_usuario, pedir_clave(args.crear_usuario), "admin" if args.admin else "usuario")
        print(f"Usuario '{args.crear_usuario}' creado ({'admin' if args.admin else 'usuario'})")
        return
    if args.cambiar_clave:
        usuarios.cambiar_clave(args.cambiar_clave, pedir_clave(args.cambiar_clave))
        print("Contraseña cambiada")
        return

    cfg = cargar_config()
    crear_admin_inicial(usuarios)
    servidor = arrancar(cfg, usuarios)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        log.info("Detenido")


if __name__ == "__main__":
    main()
