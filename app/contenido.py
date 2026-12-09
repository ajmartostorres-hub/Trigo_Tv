"""
Contenido editable desde el panel de administración:

- Apariencia: distribución, colores, tamaños y tiempos de la pantalla.
- Noticias del centro: escritas por los administradores, con imágenes,
  vídeos subidos o vídeos de YouTube, fechas de publicación y retirada.
- Medios subidos: solo imágenes y vídeos reales (se comprueba el contenido
  del archivo, no la extensión), con nombre aleatorio y límite de tamaño.
"""
import json
import re
import secrets
import threading
import time
from datetime import date, datetime
from pathlib import Path


def _guardar(ruta: Path, datos):
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(ruta)


# ======================================================================
#  Apariencia
# ======================================================================
TEMAS = {   # cada tema tiene su versión oscura y su versión clara
    "noche": {
        "oscuro": {"fondo": "#0f1720", "panel": "#17222e", "panel2": "#1e2b39", "borde": "#2a3a4b", "texto": "#eef3f8",
                   "suave": "#9fb0c2", "acento": "#f2b134", "hoy": "#3aa0ff", "festivo": "#e05a5a",
                   "alta": "#f2b134", "media": "#6fc2a0", "baja": "#7c9cff"},
        "claro": {"fondo": "#eef2f6", "panel": "#ffffff", "panel2": "#f3f6f9", "borde": "#d6dee7", "texto": "#13202d",
                  "suave": "#5b6b7c", "acento": "#d48a00", "hoy": "#0a6fd6", "festivo": "#d23c3c",
                  "alta": "#d48a00", "media": "#1f9a6b", "baja": "#4a63d9"},
    },
    "trigo": {
        "oscuro": {"fondo": "#2b1d0e", "panel": "#3a2814", "panel2": "#4a3420", "borde": "#5e4529", "texto": "#fff6e5",
                   "suave": "#d9c3a0", "acento": "#f5c542", "hoy": "#8fd3ff", "festivo": "#ff7a6b",
                   "alta": "#f5c542", "media": "#9bd67a", "baja": "#a9b8ff"},
        "claro": {"fondo": "#f7efe1", "panel": "#fffaf0", "panel2": "#f6ead4", "borde": "#e3d0ad", "texto": "#2b1d0e",
                  "suave": "#6e5737", "acento": "#b7791f", "hoy": "#1f6fb2", "festivo": "#c0392b",
                  "alta": "#b7791f", "media": "#3f8f2f", "baja": "#4a5fc9"},
    },
    "verde": {
        "oscuro": {"fondo": "#0d1c17", "panel": "#13271f", "panel2": "#1a3329", "borde": "#284a3c", "texto": "#eafaf2",
                   "suave": "#9ec7b4", "acento": "#4fd39a", "hoy": "#6cc4ff", "festivo": "#ff7f7f",
                   "alta": "#f2c14e", "media": "#4fd39a", "baja": "#93a8ff"},
        "claro": {"fondo": "#e9f5ef", "panel": "#ffffff", "panel2": "#eef7f2", "borde": "#cfe3d8", "texto": "#0d2a1f",
                  "suave": "#4e6b5e", "acento": "#138a5a", "hoy": "#1667b7", "festivo": "#c93b3b",
                  "alta": "#b8860b", "media": "#138a5a", "baja": "#4a5fc9"},
    },
    "contraste": {
        "oscuro": {"fondo": "#000000", "panel": "#000000", "panel2": "#111111", "borde": "#ffffff", "texto": "#ffffff",
                   "suave": "#e6e6e6", "acento": "#ffd400", "hoy": "#00b7ff", "festivo": "#ff4d4d",
                   "alta": "#ffd400", "media": "#3dff9a", "baja": "#8fa6ff"},
        "claro": {"fondo": "#ffffff", "panel": "#ffffff", "panel2": "#f0f0f0", "borde": "#000000", "texto": "#000000",
                  "suave": "#1a1a1a", "acento": "#0047b3", "hoy": "#0047b3", "festivo": "#b00000",
                  "alta": "#8a4b00", "media": "#006b35", "baja": "#2e3fbf"},
    },
}
MODOS = ("oscuro", "claro")
SECCIONES = ("cabecera", "eventos", "noticias", "guardias")
NOMBRES_COLOR = list(TEMAS["noche"]["oscuro"].keys())

DISTRIBUCIONES = ("eventos-noticias", "noticias-eventos", "eventos-arriba", "noticias-arriba", "solo-eventos", "solo-noticias")
MODOS_NOTICIAS = ("lista", "carrusel")
ORIGENES = ("ambas", "centro", "web")

APARIENCIA_DEFECTO = {
    "nombre": "TrigoTV",
    "subtitulo": "IES Felipe Trigo · Móstoles",
    "tema": "noche",
    "tema_base": "noche",           # tema del que se parte cuando los colores están personalizados
    "modo": "oscuro",               # oscuro | claro
    "colores": dict(TEMAS["noche"]["oscuro"]),
    # color propio de cada parte de la pantalla ("" = el del tema)
    "secciones": {s: {"fondo": "", "acento": ""} for s in SECCIONES},
    "tamano_letra": 100,            # %
    "distribucion": "eventos-noticias",
    "proporcion": 50,               # % del ancho (o alto) para eventos
    "noticias_modo": "lista",
    "noticias_origen": "ambas",
    "mostrar_reloj": True,
    "mostrar_leyenda": True,
    "mostrar_titulos": True,
    "dias_adelante": 60,
    "segundos_pagina": 15,
    "segundos_noticia": 12,
    "max_eventos": 5,               # cuántos eventos próximos se muestran como máximo
    "guardias_posicion": "abajo",   # abajo | arriba | oculta
    "guardias_tamano": "grande",    # grande (panel con tarjetas) | franja (una línea)
    "guardias_alto": 40,            # % del alto de la pantalla para el panel grande
    "guardias_siguiente": True,     # mostrar también la siguiente franja
    "guardias_ausente": False,      # mostrar a quién se cubre (dato personal: desactivado por defecto)
    "tiempo_mostrar": "alternar",   # alternar (con las noticias) | cabecera | ambos | oculto
    "tiempo_segundos": 15,          # cuánto se ve el tiempo cada vez que se alterna con las noticias
    "solar_mostrar": "alternar",    # alternar (con las noticias) | oculto  (solo si la fotovoltaica está activada)
    "solar_segundos": 15,
    "tiempo_prevision": True,       # los próximos 3 días junto al tiempo actual
}
RE_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


def _entero(v, defecto, minimo, maximo):
    try:
        return max(minimo, min(maximo, int(v)))
    except (TypeError, ValueError):
        return defecto


def validar_apariencia(d: dict) -> dict:
    """Devuelve una apariencia válida a partir de lo recibido (lo que no valga se ignora)."""
    a = json.loads(json.dumps(APARIENCIA_DEFECTO))
    if not isinstance(d, dict):
        return a
    for k in ("nombre", "subtitulo"):
        if isinstance(d.get(k), str):
            a[k] = d[k].strip()[:80]
    tema, modo = d.get("tema"), d.get("modo")
    if tema == "claro":                      # versiones anteriores: el tema «Claro» es ahora el modo claro
        tema, modo = "noche", modo if modo in MODOS else "claro"
    a["modo"] = modo if modo in MODOS else "oscuro"
    if tema in TEMAS or tema == "personalizado":
        a["tema"] = tema
    a["tema_base"] = a["tema"] if a["tema"] in TEMAS else (d.get("tema_base") if d.get("tema_base") in TEMAS else "noche")
    base = TEMAS[a["tema_base"]][a["modo"]]
    colores = d.get("colores") if isinstance(d.get("colores"), dict) else {}
    a["colores"] = {k: (colores[k] if isinstance(colores.get(k), str) and RE_COLOR.match(colores[k]) else base[k])
                    for k in NOMBRES_COLOR}
    if a["tema"] in TEMAS and colores and a["colores"] != base:
        a["tema"] = "personalizado"
    secs = d.get("secciones") if isinstance(d.get("secciones"), dict) else {}
    for sec in SECCIONES:
        v = secs.get(sec) if isinstance(secs.get(sec), dict) else {}
        for k in ("fondo", "acento"):
            c = v.get(k)
            a["secciones"][sec][k] = c.lower() if isinstance(c, str) and RE_COLOR.match(c) else ""
    a["tamano_letra"] = _entero(d.get("tamano_letra"), 100, 70, 160)
    if d.get("distribucion") in DISTRIBUCIONES:
        a["distribucion"] = d["distribucion"]
    a["proporcion"] = _entero(d.get("proporcion"), 50, 25, 75)
    if d.get("noticias_modo") in MODOS_NOTICIAS:
        a["noticias_modo"] = d["noticias_modo"]
    if d.get("noticias_origen") in ORIGENES:
        a["noticias_origen"] = d["noticias_origen"]
    for k in ("mostrar_reloj", "mostrar_leyenda", "mostrar_titulos"):
        if isinstance(d.get(k), bool):
            a[k] = d[k]
    a["dias_adelante"] = _entero(d.get("dias_adelante"), 60, 7, 365)
    a["segundos_pagina"] = _entero(d.get("segundos_pagina"), 15, 5, 120)
    a["segundos_noticia"] = _entero(d.get("segundos_noticia"), 12, 4, 120)
    a["max_eventos"] = _entero(d.get("max_eventos"), 5, 1, 30)
    if d.get("guardias_tamano") in ("grande", "franja"):
        a["guardias_tamano"] = d["guardias_tamano"]
    a["guardias_alto"] = _entero(d.get("guardias_alto"), 40, 20, 65)
    if d.get("guardias_posicion") in ("abajo", "arriba", "oculta"):
        a["guardias_posicion"] = d["guardias_posicion"]
    if d.get("tiempo_mostrar") in ("alternar", "cabecera", "ambos", "oculto"):
        a["tiempo_mostrar"] = d["tiempo_mostrar"]
    a["tiempo_segundos"] = _entero(d.get("tiempo_segundos"), 15, 5, 120)
    if d.get("solar_mostrar") in ("alternar", "oculto"):
        a["solar_mostrar"] = d["solar_mostrar"]
    a["solar_segundos"] = _entero(d.get("solar_segundos"), 15, 5, 120)
    if isinstance(d.get("tiempo_prevision"), bool):
        a["tiempo_prevision"] = d["tiempo_prevision"]
    for k in ("guardias_siguiente", "guardias_ausente"):
        if isinstance(d.get(k), bool):
            a[k] = d[k]
    return a


class Apariencia:
    def __init__(self, ruta: Path):
        self.ruta = ruta
        self._lock = threading.Lock()
        try:
            self.datos = validar_apariencia(json.loads(ruta.read_text(encoding="utf-8")))
        except Exception:
            self.datos = validar_apariencia({})

    def guardar(self, d: dict) -> dict:
        with self._lock:
            self.datos = validar_apariencia(d)
            _guardar(self.ruta, self.datos)
            return self.datos


# ======================================================================
#  Medios subidos
# ======================================================================
TIPOS_MEDIO = {
    # ext: (mime, clase)
    "jpg": ("image/jpeg", "imagen"), "png": ("image/png", "imagen"), "gif": ("image/gif", "imagen"),
    "webp": ("image/webp", "imagen"), "mp4": ("video/mp4", "video"), "webm": ("video/webm", "video"),
    "mp3": ("audio/mpeg", "audio"), "ogg": ("audio/ogg", "audio"), "wav": ("audio/wav", "audio"),   # solo sorpresas
}
RE_MEDIO = re.compile(r"^/medios/([a-f0-9]{32})\.(jpg|png|gif|webp|mp4|webm|mp3|ogg|wav)$")


def detectar_tipo(cabecera: bytes):
    """Tipo real según los primeros bytes (no se fía de la extensión). None si no es imagen/vídeo permitido."""
    if cabecera.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if cabecera.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if cabecera[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if cabecera[:4] == b"RIFF" and cabecera[8:12] == b"WEBP":
        return "webp"
    if cabecera[4:8] == b"ftyp" and cabecera[8:12] in (b"isom", b"iso2", b"mp41", b"mp42", b"avc1", b"M4V ", b"dash", b"MSNV", b"iso5", b"iso6"):
        return "mp4"
    if cabecera.startswith(b"\x1a\x45\xdf\xa3"):
        return "webm"
    if cabecera.startswith(b"ID3") or (len(cabecera) > 1 and cabecera[0] == 0xFF and cabecera[1] & 0xE0 == 0xE0):
        return "mp3"
    if cabecera.startswith(b"OggS"):
        return "ogg"
    if cabecera[:4] == b"RIFF" and cabecera[8:12] == b"WAVE":
        return "wav"
    return None


def guardar_subida(entrada, longitud: int, carpeta: Path, max_bytes: int, clases=("imagen", "video")) -> dict:
    """Lee `longitud` bytes de `entrada` y los guarda en `carpeta` con nombre aleatorio.
    Lanza ValueError si no es un tipo permitido o supera el tamaño."""
    if longitud <= 0:
        raise ValueError("Archivo vacío")
    if longitud > max_bytes:
        raise ValueError(f"El archivo supera el máximo de {max_bytes / (1024 * 1024):.0f} MB")
    carpeta.mkdir(parents=True, exist_ok=True)
    cabecera = entrada.read(min(64, longitud))
    ext = detectar_tipo(cabecera)
    if ext and TIPOS_MEDIO[ext][1] not in clases:
        ext = None
    if not ext:
        # vaciar lo que quede para que la conexión no se quede a medias
        restante = longitud - len(cabecera)
        while restante > 0:
            trozo = entrada.read(min(65536, restante))
            if not trozo:
                break
            restante -= len(trozo)
        raise ValueError("Formato no permitido. Usa imágenes JPG, PNG, GIF o WEBP" +
                         (", o sonidos MP3, OGG o WAV." if "audio" in clases else ", o vídeos MP4 o WEBM."))
    nombre = f"{secrets.token_hex(16)}.{ext}"
    tmp = carpeta / (nombre + ".subiendo")
    try:
        with open(tmp, "wb") as f:
            f.write(cabecera)
            restante = longitud - len(cabecera)
            while restante > 0:
                trozo = entrada.read(min(1024 * 1024, restante))
                if not trozo:
                    raise ValueError("La subida se interrumpió")
                f.write(trozo)
                restante -= len(trozo)
        tmp.replace(carpeta / nombre)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    return {"tipo": TIPOS_MEDIO[ext][1], "url": f"/medios/{nombre}", "bytes": longitud}


def youtube_id(texto: str):
    """Extrae el identificador de un enlace de YouTube (watch, youtu.be, shorts, embed)."""
    if not isinstance(texto, str):
        return None
    texto = texto.strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", texto):
        return texto
    m = re.search(r"(?:youtube(?:-nocookie)?\.com/(?:watch\?(?:.*&)?v=|embed/|shorts/|live/)|youtu\.be/)([A-Za-z0-9_-]{11})", texto)
    return m.group(1) if m else None


# ======================================================================
#  Noticias del centro
# ======================================================================
RE_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RE_ID = re.compile(r"^[a-f0-9]{12}$")
MAX_MEDIOS = 10


def _fecha(v):
    if isinstance(v, str) and RE_FECHA.match(v):
        try:
            date.fromisoformat(v)
            return v
        except ValueError:
            pass
    return ""


def validar_medios(lista) -> list:
    medios = []
    for m in (lista or [])[:MAX_MEDIOS]:
        if not isinstance(m, dict):
            continue
        if m.get("tipo") == "youtube":
            vid = youtube_id(m.get("id") or m.get("url") or "")
            if vid:
                medios.append({"tipo": "youtube", "id": vid})
        elif m.get("tipo") in ("imagen", "video") and isinstance(m.get("url"), str):
            r = RE_MEDIO.match(m["url"])
            if r and TIPOS_MEDIO[r.group(2)][1] == m["tipo"]:
                medios.append({"tipo": m["tipo"], "url": m["url"]})
    return medios


class NoticiasPropias:
    def __init__(self, ruta: Path, carpeta_medios: Path):
        self.ruta = ruta
        self.medios = carpeta_medios
        self._lock = threading.Lock()
        try:
            self._lista = json.loads(ruta.read_text(encoding="utf-8"))
            assert isinstance(self._lista, list)
        except Exception:
            self._lista = []

    def todas(self) -> list:
        return json.loads(json.dumps(self._lista))

    def publicadas(self, hoy: str = None) -> list:
        hoy = hoy or date.today().isoformat()
        vis = [n for n in self._lista
               if (not n.get("desde") or n["desde"] <= hoy) and (not n.get("hasta") or n["hasta"] >= hoy)]
        # destacadas primero; luego en el orden en que las colocó el administrador
        return sorted(vis, key=lambda n: not n.get("destacada"))

    def guardar(self, d: dict, autor: str) -> dict:
        titulo = (d.get("titulo") or "").strip()[:200] if isinstance(d.get("titulo"), str) else ""
        if not titulo:
            raise ValueError("La noticia necesita un título")
        texto = d.get("texto") if isinstance(d.get("texto"), str) else ""
        enlace = d.get("enlace").strip() if isinstance(d.get("enlace"), str) else ""
        if enlace and not re.match(r"^https?://[^\s<>\"']+$", enlace):
            raise ValueError("El enlace debe empezar por http:// o https://")
        desde, hasta = _fecha(d.get("desde")), _fecha(d.get("hasta"))
        if desde and hasta and hasta < desde:
            raise ValueError("La fecha de retirada es anterior a la de publicación")
        n = {
            "titulo": titulo,
            "texto": texto.strip()[:5000],
            "fecha": _fecha(d.get("fecha")) or date.today().isoformat(),
            "desde": desde, "hasta": hasta,
            "destacada": bool(d.get("destacada")),
            "enlace": enlace[:500],
            "medios": validar_medios(d.get("medios")),
        }
        ahora = datetime.now().isoformat(timespec="seconds")
        with self._lock:
            ident = d.get("id")
            if ident:
                previa = next((x for x in self._lista if x["id"] == ident), None)
                if not previa:
                    raise ValueError("Esa noticia ya no existe")
                retirados = {m["url"] for m in previa.get("medios", []) if "url" in m} - \
                            {m["url"] for m in n["medios"] if "url" in m}
                previa.update(n, modificada=ahora, modificada_por=autor)
                resultado = previa
            else:
                resultado = {"id": secrets.token_hex(6), **n, "creada": ahora, "autor": autor}
                self._lista.insert(0, resultado)
                retirados = set()
            _guardar(self.ruta, self._lista)
        self._limpiar_medios(retirados)
        return json.loads(json.dumps(resultado))

    def borrar(self, ident: str):
        with self._lock:
            n = next((x for x in self._lista if x["id"] == ident), None)
            if not n:
                raise ValueError("Esa noticia ya no existe")
            self._lista.remove(n)
            _guardar(self.ruta, self._lista)
        self._limpiar_medios({m["url"] for m in n.get("medios", []) if "url" in m})

    def mover(self, ident: str, direccion: int):
        with self._lock:
            i = next((k for k, x in enumerate(self._lista) if x["id"] == ident), None)
            if i is None:
                raise ValueError("Esa noticia ya no existe")
            j = max(0, min(len(self._lista) - 1, i + direccion))
            self._lista.insert(j, self._lista.pop(i))
            _guardar(self.ruta, self._lista)

    otros_en_uso = staticmethod(lambda: set())          # lo pone el servidor: archivos que usan las sorpresas

    def _limpiar_medios(self, urls: set):
        """Borra los archivos que ya no usa ninguna noticia (ni ninguna sorpresa)."""
        if not urls:
            return
        en_uso = {m.get("url") for x in self._lista for m in x.get("medios", [])} | self.otros_en_uso()
        for u in urls - en_uso:
            r = RE_MEDIO.match(u)
            if r:
                (self.medios / f"{r.group(1)}.{r.group(2)}").unlink(missing_ok=True)

    def limpiar_huerfanos(self, edad_min_seg=24 * 3600, otros_en_uso=()):
        """Borra subidas que nunca llegaron a usarse en una noticia ni en una sorpresa (tras un día)."""
        en_uso = {m.get("url") for x in self._lista for m in x.get("medios", [])} | set(otros_en_uso)
        ahora = time.time()
        for f in self.medios.glob("*"):
            url = f"/medios/{f.name}"
            if f.is_file() and url not in en_uso and ahora - f.stat().st_mtime > edad_min_seg:
                f.unlink(missing_ok=True)


def para_pantalla(n: dict) -> dict:
    """Convierte una noticia del centro al formato que pinta el kiosko."""
    portada = ""
    for m in n.get("medios", []):
        if m["tipo"] == "imagen":
            portada = m["url"]
            break
        if m["tipo"] == "youtube" and not portada:
            portada = f"https://i.ytimg.com/vi/{m['id']}/hqdefault.jpg"
    return {"id": n["id"], "origen": "centro", "titulo": n["titulo"], "fecha": n.get("fecha", ""),
            "resumen": n.get("texto", ""), "imagen": portada, "medios": n.get("medios", []),
            "enlace": n.get("enlace", ""), "destacada": n.get("destacada", False)}


# ======================================================================
#  Eventos del centro (creados desde la web; los de Raíces son de solo lectura)
# ======================================================================
TIPOS_EVENTO = ("alta", "media", "baja", "festivo")
RE_HORA = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class EventosPropios:
    """Eventos creados por los administradores. Se pueden crear, modificar y borrar.
    Los eventos que vienen de Raíces NO pasan por aquí: no se pueden tocar desde TrigoTV."""

    def __init__(self, ruta: Path):
        self.ruta = ruta
        self._lock = threading.Lock()
        try:
            self._lista = json.loads(ruta.read_text(encoding="utf-8"))
            assert isinstance(self._lista, list)
        except Exception:
            self._lista = []

    def todos(self) -> list:
        return sorted(json.loads(json.dumps(self._lista)), key=lambda e: (e["inicio"], e.get("hora_inicio", "")))

    def guardar(self, d: dict, autor: str) -> dict:
        titulo = d.get("titulo").strip()[:200] if isinstance(d.get("titulo"), str) else ""
        if not titulo:
            raise ValueError("El evento necesita un título")
        inicio = _fecha(d.get("inicio"))
        if not inicio:
            raise ValueError("Indica la fecha del evento")
        fin = _fecha(d.get("fin")) or inicio
        if fin < inicio:
            raise ValueError("La fecha de fin es anterior a la de inicio")
        todo_el_dia = bool(d.get("todo_el_dia", True))
        hi = d.get("hora_inicio") if isinstance(d.get("hora_inicio"), str) else ""
        hf = d.get("hora_fin") if isinstance(d.get("hora_fin"), str) else ""
        if not todo_el_dia:
            if not RE_HORA.match(hi):
                raise ValueError("Indica la hora de inicio (HH:MM) o marca «Todo el día»")
            hf = hf if RE_HORA.match(hf) else hi
            if fin == inicio and hf < hi:
                raise ValueError("La hora de fin es anterior a la de inicio")
        else:
            hi = hf = ""
        tipo = d.get("tipo") if d.get("tipo") in TIPOS_EVENTO else "media"
        descripcion = d.get("descripcion").strip()[:500] if isinstance(d.get("descripcion"), str) else ""
        e = {"titulo": titulo, "descripcion": descripcion, "inicio": inicio, "fin": fin,
             "todo_el_dia": todo_el_dia, "hora_inicio": hi, "hora_fin": hf, "tipo": tipo}
        ahora = datetime.now().isoformat(timespec="seconds")
        with self._lock:
            ident = d.get("id")
            if ident:
                previo = next((x for x in self._lista if x["id"] == ident), None)
                if not previo:
                    raise ValueError("Ese evento no existe o no se puede modificar (los de Raíces son de solo lectura)")
                previo.update(e, modificado=ahora, modificado_por=autor)
                resultado = previo
            else:
                resultado = {"id": secrets.token_hex(6), **e, "creado": ahora, "autor": autor}
                self._lista.append(resultado)
            _guardar(self.ruta, self._lista)
        return json.loads(json.dumps(resultado))

    def borrar(self, ident: str):
        with self._lock:
            e = next((x for x in self._lista if x["id"] == ident), None)
            if not e:
                raise ValueError("Ese evento no existe o no se puede borrar (los de Raíces son de solo lectura)")
            self._lista.remove(e)
            _guardar(self.ruta, self._lista)


def evento_para_pantalla(e: dict) -> dict:
    """Formato que pinta el kiosko (el mismo que los eventos de Raíces)."""
    con_hora = not e.get("todo_el_dia", True) and e.get("hora_inicio")
    return {
        "titulo": e["titulo"], "descripcion": e.get("descripcion", ""),
        "inicio": f"{e['inicio']}T{e['hora_inicio']}" if con_hora else e["inicio"],
        "fin": f"{e['fin']}T{e.get('hora_fin') or e['hora_inicio']}" if con_hora else e["fin"],
        "todoElDia": not con_hora, "tipo": e.get("tipo", "media"),
        "origen": "centro", "id": e["id"],
    }


# ======================================================================
#  Logos de prueba (Configuración › Aspecto › Logo)
# ======================================================================
class Logos:
    """Logos subidos para probar cuál queda mejor. El que está «en uso» se sirve como /icono.png en todas las
    pantallas, tablets y el panel; sin ninguno, sale el icono de siempre."""

    def __init__(self, ruta: Path, medios: Path):
        self.ruta, self.medios = ruta, medios
        try:
            d = json.loads(ruta.read_text(encoding="utf-8"))
        except Exception:
            d = {}
        self.lista = [x for x in d.get("lista", []) if isinstance(x, dict) and self._valida(x.get("url"))][:30]
        self.activo = d.get("activo") if any(x["url"] == d.get("activo") for x in self.lista) else ""

    @staticmethod
    def _valida(url) -> bool:
        r = RE_MEDIO.match(str(url or ""))
        return bool(r) and TIPOS_MEDIO[r.group(2)][1] == "imagen"

    def archivo_activo(self):
        """(ruta, mime) del logo en uso, o None para el de siempre."""
        r = RE_MEDIO.match(self.activo or "")
        if not r:
            return None
        f = self.medios / f"{r.group(1)}.{r.group(2)}"
        return (f, TIPOS_MEDIO[r.group(2)][0]) if f.is_file() else None

    def _guardar(self):
        _guardar(self.ruta, {"lista": self.lista, "activo": self.activo})

    def datos(self) -> dict:
        return {"lista": self.lista, "activo": self.activo}

    def cambiar(self, accion, url="", nombre="") -> dict:
        if accion == "anadir":
            if not self._valida(url):
                raise ValueError("Sube una imagen (PNG, JPG, GIF o WEBP)")
            if len(self.lista) >= 30:
                raise ValueError("Como mucho 30 logos de prueba: quita alguno")
            if not any(x["url"] == url for x in self.lista):
                self.lista.append({"url": url, "nombre": " ".join(str(nombre or "").split())[:40] or f"Logo {len(self.lista) + 1}",
                                   "subido": datetime.now().strftime("%d/%m/%Y")})
        elif accion == "usar":
            if url and not any(x["url"] == url for x in self.lista):
                raise ValueError("Ese logo no está en la lista")
            self.activo = url or ""
        elif accion == "quitar":
            self.lista = [x for x in self.lista if x["url"] != url]
            if self.activo == url:
                self.activo = ""
            r = RE_MEDIO.match(url or "")
            if r:
                (self.medios / f"{r.group(1)}.{r.group(2)}").unlink(missing_ok=True)
        elif accion == "renombrar":
            for x in self.lista:
                if x["url"] == url:
                    x["nombre"] = " ".join(str(nombre or "").split())[:40] or x["nombre"]
        else:
            raise ValueError("Acción no válida")
        self._guardar()
        return self.datos()

    def en_uso(self) -> set:
        return {x["url"] for x in self.lista}


def logo_de_vectorial(datos: bytes, lado=1024) -> bytes:
    """Un logo de Adobe Illustrator (.ai guardado «compatible con PDF», lo normal) o PDF → PNG transparente de ~1024 px,
    recortado al dibujo. Lo hace con pdfium (viene con pdfplumber, el que lee el horario de Peñalara)."""
    if not datos.startswith(b"%PDF"):
        if datos.lstrip().startswith(b"%!PS"):
            raise ValueError("Ese .ai es de una versión antigua de Illustrator (PostScript). Guárdalo de nuevo con "
                             "«Crear archivo compatible con PDF» o expórtalo a SVG o PNG.")
        raise ValueError("No es un archivo de Illustrator o PDF que se pueda leer. Exporta el logo a SVG o PNG.")
    try:
        import pypdfium2 as pdfium
    except ImportError:
        raise ValueError("Falta la librería para leer Illustrator/PDF (pypdfium2): ejecuta instalar_dependencias")
    import io as _io
    doc = pdfium.PdfDocument(datos)
    try:
        if len(doc) < 1:
            raise ValueError("El archivo no tiene ninguna página")
        pag = doc[0]
        ancho, alto = pag.get_size()
        escala = min(8.0, lado / max(ancho, alto, 1))
        img = pag.render(scale=escala, fill_color=(255, 255, 255, 0), may_draw_forms=True).to_pil().convert("RGBA")
    finally:
        doc.close()
    caja = img.getchannel("A").getbbox()
    if not caja:
        raise ValueError("El logo sale vacío (¿está todo en una capa oculta?)")
    img = img.crop(caja)
    out = _io.BytesIO()
    img.save(out, "PNG", optimize=True)
    return out.getvalue()
