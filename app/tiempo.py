"""
El tiempo para TrigoTV.

- Fuente principal: la estación de Meteoclimatic Móstoles-SW (ESMAD2800000028935E), en el mismo
  código postal que el IES. Datos de su hilo RSS (formato documentado en wiki.meteoclimatic.net/wiki/RSS).
  Licencia CC BY-NC-ND: uso no comercial y citando la fuente (las pantallas la muestran).

- Observación REAL de la estación de AEMET más cercana al IES (temperatura, humedad, viento,
  lluvia de hoy, mínima y máxima). Necesita una clave gratuita de AEMET OpenData:
  https://opendata.aemet.es/centrodedescargas/altaUsuario
- Estado del cielo y previsión de los próximos días: Open-Meteo (gratis, sin clave).
- Sin clave de AEMET, todo sale de Open-Meteo (modelo meteorológico, no una estación).

Los datos se guardan en datos/tiempo.json y las pantallas se avisan al cambiar.
"""
import email.utils
import html
import json
import logging
import math
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger("kiosko")

UA = "TrigoTV (tablon informativo del IES Felipe Trigo, Mostoles)"
AEMET = "https://opendata.aemet.es/opendata/api"
OPEN_METEO = "https://api.open-meteo.com/v1/forecast"
METEOCLIMATIC = "https://www.meteoclimatic.net/feed/rss/"

# IES Felipe Trigo · C/ Pintor Velázquez, 66 · Móstoles
DEFECTO = {"fuente": "meteoclimatic", "meteoclimatic": "ESMAD2800000028935E",
           "aemet_api_key": "", "estacion": "auto", "lat": 40.3208, "lon": -3.8809, "cada_min": 15}
FUENTES = ("meteoclimatic", "aemet", "open-meteo")
RE_METEOCLIMATIC = re.compile(r"^[A-Z]{5}[0-9]{13}[A-Z]$")
MAX_ANTIGUEDAD_H = 3          # si la estación lleva más sin enviar datos, se usa otra fuente
RE_CLAVE = re.compile(r"^[A-Za-z0-9._\-]{20,2000}$")
RE_IDEMA = re.compile(r"^[0-9A-Z]{4,6}$")

CIELO = {  # códigos WMO (Open-Meteo)
    0: "Despejado", 1: "Poco nuboso", 2: "Nubes y claros", 3: "Cubierto", 45: "Niebla", 48: "Niebla con escarcha",
    51: "Llovizna débil", 53: "Llovizna", 55: "Llovizna intensa", 56: "Llovizna helada", 57: "Llovizna helada",
    61: "Lluvia débil", 63: "Lluvia", 65: "Lluvia fuerte", 66: "Lluvia helada", 67: "Lluvia helada",
    71: "Nieve débil", 73: "Nieve", 75: "Nieve fuerte", 77: "Granizo fino", 80: "Chubascos débiles",
    81: "Chubascos", 82: "Chubascos fuertes", 85: "Chubascos de nieve", 86: "Chubascos de nieve",
    95: "Tormenta", 96: "Tormenta con granizo", 99: "Tormenta con granizo",
}
PUNTOS = ["N", "NE", "E", "SE", "S", "SO", "O", "NO"]


def _pedir(url, cabeceras=None, espera=25) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json", **(cabeceras or {})})
    with urllib.request.urlopen(req, timeout=espera) as r:
        return r.read()


def _json(b: bytes):
    try:
        return json.loads(b.decode("utf-8"))
    except UnicodeDecodeError:
        return json.loads(b.decode("latin-1"))          # AEMET a veces responde en ISO-8859-15


def _aemet(ruta, clave):
    try:
        meta = _json(_pedir(AEMET + ruta, {"api_key": clave}))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise RuntimeError("AEMET no acepta la clave (¿está bien copiada o ha caducado?)")
        raise RuntimeError(f"AEMET respondió {e.code}")
    if meta.get("estado") != 200:
        raise RuntimeError("AEMET: " + str(meta.get("descripcion") or meta.get("estado")))
    return _json(_pedir(meta["datos"]))


def _km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _hora(fint: str) -> datetime:
    """'2026-11-24T09:00:00+0000' o sin zona (UTC) → hora local."""
    s = fint.strip().replace("Z", "+00:00")
    s = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", s)
    d = datetime.fromisoformat(s)
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone()


def _num(v, dec=1):
    try:
        return round(float(v), dec)
    except (TypeError, ValueError):
        return None


def _punto(grados):
    g = _num(grados, 0)
    return None if g is None else PUNTOS[int((g % 360) / 45 + 0.5) % 8]


# ---------------------------------------------------------------- Meteoclimatic
def _mc(v):
    v = (v or "").strip().replace(",", ".")
    try:
        return float(v)
    except ValueError:
        return None


def observacion_meteoclimatic(cfg):
    """[[<código;(T;Tmax;Tmin);(H;Hmax;Hmin);(B;Bmax;Bmin);(W;Wmax;Azim);(P);Nombre>]]"""
    codigo = cfg["meteoclimatic"]
    crudo = _pedir(f"{METEOCLIMATIC}{codigo}",
                   {"Accept": "application/rss+xml, application/xml;q=0.9, */*;q=0.8"})
    try:
        texto = crudo.decode("utf-8")
    except UnicodeDecodeError:
        texto = crudo.decode("latin-1")
    texto = html.unescape(texto)
    m = re.search(r"\[\[<" + re.escape(codigo) + r";(.*?)>\]\]", texto, re.S)
    if not m:
        raise RuntimeError(f"no hay datos de la estación {codigo} (¿código correcto?)")
    registro = re.sub(r"\s+", " ", m.group(1))
    grupos = re.findall(r"\(([^)]*)\)", registro)
    if len(grupos) < 5:
        raise RuntimeError("formato no reconocido: " + registro[:120])
    t, h, b, w, p = [[_mc(x) for x in g.split(";")] + [None, None, None] for g in grupos[:5]]
    nombre = registro.rsplit(";", 1)[-1].strip() or codigo
    observado = None
    fecha = re.search(r"<item>.*?<pubDate>(.*?)</pubDate>", texto, re.S) or re.search(r"<pubDate>(.*?)</pubDate>", texto)
    if fecha:
        try:
            observado = email.utils.parsedate_to_datetime(fecha.group(1).strip()).astimezone()
        except Exception:
            observado = None
    if observado and (datetime.now().astimezone() - observado).total_seconds() > MAX_ANTIGUEDAD_H * 3600:
        raise RuntimeError(f"La estación {nombre} no envía datos desde el {observado:%d/%m a las %H:%M}")
    if t[0] is None:
        raise RuntimeError(f"La estación {nombre} no da la temperatura ahora")
    return {
        "fuente": "meteoclimatic",
        "estacion": {"idema": codigo, "nombre": nombre, "km": None},
        "observado": (observado or datetime.now().astimezone()).isoformat(timespec="minutes"),
        "temp": t[0], "max_hoy": t[1], "min_hoy": t[2],
        "humedad": None if h[0] is None else round(h[0]),
        "presion": None if b[0] is None else round(b[0]),
        "viento_kmh": None if w[0] is None else round(w[0]),
        "racha_kmh": None if w[1] is None else round(w[1]),
        "viento_dir": _punto(w[2]) if w[0] else None,
        "lluvia_hoy": p[0] if p[0] is not None else 0.0,
    }


# ---------------------------------------------------------------- AEMET
def observacion_aemet(cfg):
    clave = cfg["aemet_api_key"]
    todas = _aemet("/observacion/convencional/todas", clave)
    ultimas = {}
    for o in todas:
        if o.get("ta") is None or o.get("lat") is None or not o.get("idema"):
            continue
        k = o["idema"]
        if k not in ultimas or o.get("fint", "") > ultimas[k].get("fint", ""):
            ultimas[k] = o
    if not ultimas:
        raise RuntimeError("AEMET no ha devuelto observaciones")
    cercanas = sorted(({"idema": k, "nombre": (o.get("ubi") or k).title(), "km": round(_km(cfg["lat"], cfg["lon"], o["lat"], o["lon"]), 1),
                        "altitud": o.get("alt")} for k, o in ultimas.items()), key=lambda e: e["km"])
    if cfg["estacion"] != "auto" and cfg["estacion"] in ultimas:
        elegida = next(e for e in cercanas if e["idema"] == cfg["estacion"])
    else:
        if cfg["estacion"] != "auto":
            log.warning("La estación %s no tiene datos ahora: se usa la más cercana", cfg["estacion"])
        elegida = cercanas[0]

    # últimas 24 h de esa estación: mínima, máxima y lluvia de hoy
    try:
        serie = _aemet(f"/observacion/convencional/datos/estacion/{elegida['idema']}", clave)
    except Exception:
        serie = [ultimas[elegida["idema"]]]
    serie = sorted((o for o in serie if o.get("fint")), key=lambda o: o["fint"])
    o = serie[-1]
    hoy = datetime.now().astimezone().date()
    de_hoy = [x for x in serie if _hora(x["fint"]).date() == hoy]
    mins = [v for x in de_hoy for v in (x.get("tamin"), x.get("ta")) if v is not None]
    maxs = [v for x in de_hoy for v in (x.get("tamax"), x.get("ta")) if v is not None]
    lluvia = [x.get("prec") for x in de_hoy if isinstance(x.get("prec"), (int, float))]
    vv, vmax = _num(o.get("vv")), _num(o.get("vmax"))
    return {
        "fuente": "aemet",
        "estacion": elegida,
        "observado": _hora(o["fint"]).isoformat(timespec="minutes"),
        "temp": _num(o.get("ta")),
        "humedad": _num(o.get("hr"), 0),
        "viento_kmh": None if vv is None else round(vv * 3.6),
        "racha_kmh": None if vmax is None else round(vmax * 3.6),
        "viento_dir": _punto(o.get("dv")),
        "presion": _num(o.get("pres_nmar") or o.get("pres"), 0),
        "min_hoy": _num(min(mins)) if mins else None,
        "max_hoy": _num(max(maxs)) if maxs else None,
        "lluvia_hoy": _num(sum(lluvia)) if lluvia else 0.0,
    }, cercanas[:8]


# ---------------------------------------------------------------- Open-Meteo
def open_meteo(cfg):
    q = urllib.parse.urlencode({
        "latitude": cfg["lat"], "longitude": cfg["lon"], "timezone": "Europe/Madrid", "forecast_days": 4,
        "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_gusts_10m,wind_direction_10m,"
                   "weather_code,is_day,precipitation,pressure_msl",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum",
    })
    d = _json(_pedir(f"{OPEN_METEO}?{q}"))
    c, dia = d.get("current", {}), d.get("daily", {})
    prevision = []
    for i, fecha in enumerate(dia.get("time", [])):
        codigo = (dia.get("weather_code") or [None] * 9)[i]
        prevision.append({"fecha": fecha, "cielo": codigo, "cielo_texto": CIELO.get(codigo, ""),
                          "max": _num((dia.get("temperature_2m_max") or [None] * 9)[i], 0),
                          "min": _num((dia.get("temperature_2m_min") or [None] * 9)[i], 0),
                          "prob_lluvia": (dia.get("precipitation_probability_max") or [None] * 9)[i]})
    actual = {
        "fuente": "open-meteo", "estacion": None,
        "observado": (c.get("time") or datetime.now().isoformat(timespec="minutes")),
        "temp": _num(c.get("temperature_2m")), "humedad": _num(c.get("relative_humidity_2m"), 0),
        "viento_kmh": _num(c.get("wind_speed_10m"), 0), "racha_kmh": _num(c.get("wind_gusts_10m"), 0),
        "viento_dir": _punto(c.get("wind_direction_10m")), "presion": _num(c.get("pressure_msl"), 0),
        "min_hoy": prevision[0]["min"] if prevision else None, "max_hoy": prevision[0]["max"] if prevision else None,
        "lluvia_hoy": _num((dia.get("precipitation_sum") or [None])[0]),
    }
    return actual, {"cielo": c.get("weather_code"), "es_dia": bool(c.get("is_day", 1))}, prevision


# ---------------------------------------------------------------- servicio
class Tiempo:
    def __init__(self, carpeta: Path, cfg: dict, al_cambiar=lambda: None):
        self.ruta = carpeta / "tiempo.json"
        self.cfg = cfg
        self.al_cambiar = al_cambiar
        self.ahora = threading.Event()
        self.cercanas = []
        try:
            self.datos = json.loads(self.ruta.read_text(encoding="utf-8"))
        except Exception:
            self.datos = {}

    def conf(self) -> dict:
        c = {**DEFECTO, **(self.cfg.get("tiempo") or {})}
        c["cada_min"] = max(10, min(120, int(c.get("cada_min") or 15)))
        return c

    def actualizar(self):
        cfg = self.conf()
        error, obs, cercanas = "", None, self.cercanas
        try:
            om_actual, cielo, prevision = open_meteo(cfg)
        except Exception as e:
            om_actual, cielo, prevision = None, {"cielo": None, "es_dia": True}, []
            error = f"Open-Meteo: {e}"
        avisos = []
        if cfg["fuente"] == "meteoclimatic" and cfg["meteoclimatic"]:
            try:
                obs = observacion_meteoclimatic(cfg)
            except Exception as e:
                avisos.append(f"Meteoclimatic: {e}")
                log.warning("Tiempo: no se pudo leer Meteoclimatic (%s); se usa otra fuente", e)
        if obs is None and cfg["fuente"] in ("meteoclimatic", "aemet") and cfg["aemet_api_key"]:
            try:
                obs, cercanas = observacion_aemet(cfg)
            except Exception as e:
                avisos.append(f"{e}")
                log.warning("Tiempo: no se pudo leer AEMET (%s); se usa Open-Meteo", e)
        if avisos:
            error = " · ".join(avisos + ([error] if error else []))
        if obs is None:
            obs = om_actual
        if obs is None:
            raise RuntimeError(error or "Sin datos del tiempo")
        self.cercanas = cercanas
        nuevo = {**obs, **cielo, "cielo_texto": CIELO.get(cielo.get("cielo"), ""), "prevision": prevision[1:4],
                 "actualizado": datetime.now().isoformat(timespec="seconds"), "error": error}
        anterior = {k: v for k, v in self.datos.items() if k != "actualizado"}
        self.datos = nuevo
        tmp = self.ruta.with_suffix(".tmp")
        tmp.write_text(json.dumps(nuevo, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.ruta)
        if {k: v for k, v in nuevo.items() if k != "actualizado"} != anterior:
            self.al_cambiar()

    def para_pantalla(self) -> dict:
        return {k: v for k, v in self.datos.items() if k not in ("error",)}

    def hilo(self):
        while True:
            try:
                self.actualizar()
            except Exception as e:
                self.datos = {**self.datos, "error": str(e)}
                log.warning("Tiempo: %s", e)
            self.ahora.wait(self.conf()["cada_min"] * 60)
            self.ahora.clear()

    # --- configuración desde el panel
    def cambiar(self, d: dict, guardar_config) -> dict:
        actual = dict(self.cfg.get("tiempo") or {})
        if d.get("fuente") is not None:
            if d["fuente"] not in FUENTES:
                raise ValueError("Fuente no válida")
            actual["fuente"] = d["fuente"]
        if d.get("meteoclimatic") is not None:
            codigo = str(d["meteoclimatic"]).strip().upper()
            if codigo and not RE_METEOCLIMATIC.match(codigo):
                raise ValueError("Código de Meteoclimatic no válido (por ejemplo ESMAD2800000028935E)")
            actual["meteoclimatic"] = codigo
        if d.get("borrar_clave"):
            actual["aemet_api_key"] = ""
        elif d.get("aemet_api_key"):
            clave = str(d["aemet_api_key"]).strip()
            if not RE_CLAVE.match(clave):
                raise ValueError("La clave de AEMET no parece válida (cópiala entera, sin espacios)")
            actual["aemet_api_key"] = clave
        if "estacion" in d:
            est = str(d["estacion"]).strip().upper()
            if est not in ("AUTO", "") and not RE_IDEMA.match(est):
                raise ValueError("Indicativo de estación no válido")
            actual["estacion"] = "auto" if est in ("AUTO", "") else est
        for k, lo, hi in (("lat", 27.0, 44.5), ("lon", -18.5, 5.0)):
            if k in d:
                try:
                    v = float(d[k])
                except (TypeError, ValueError):
                    raise ValueError("Coordenadas no válidas")
                if not lo <= v <= hi:
                    raise ValueError("Las coordenadas deben estar en España")
                actual[k] = round(v, 5)
        self.cfg["tiempo"] = actual
        guardar_config({"tiempo": actual})
        self.ahora.set()
        return self.resumen()

    def resumen(self) -> dict:
        c = self.conf()
        return {"fuente": c["fuente"], "meteoclimatic": c["meteoclimatic"],
                "clave_guardada": bool(c["aemet_api_key"]), "estacion": c["estacion"], "lat": c["lat"], "lon": c["lon"],
                "cada_min": c["cada_min"], "cercanas": self.cercanas, "datos": self.datos}
