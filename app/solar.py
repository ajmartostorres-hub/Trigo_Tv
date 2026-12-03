"""
Producción fotovoltaica para TrigoTV.

Lee cada pocos minutos la producción de la instalación solar del centro y la guarda en
datos/solar.json, con la curva de hoy para dibujarla en las pantallas.

Fuentes preparadas (se elige en Administración → Fotovoltaica):
- "ejemplo":   datos simulados para ver cómo queda (en pantalla pone «DATOS DE EJEMPLO»).
- "fronius":   inversores Fronius, API local Solar API v1 (sin clave):
               http://IP-del-inversor/solar_api/v1/GetPowerFlowRealtimeData.fcgi
- "solarweb":  Fronius Solar.web (la página web de Fronius), con la Solar.web Query API oficial:
               identificador de la instalación (PvSystemId) + AccessKeyId + AccessKeyValue. Necesita internet.
               Vale para cualquier instalación Fronius que se vea en Solar.web.
- "solaredge": API de monitorización de SolarEdge (identificador de la planta + clave).
- "json":      cualquier dirección que devuelva JSON (Shelly, Home Assistant, otros inversores…):
               se indica en qué campo está cada dato, p. ej. «Body.Data.Site.P_PV». Admite cabeceras
               (por ejemplo «Authorization: Bearer …») para plataformas en la nube que piden clave.

Las claves no se guardan en config.json (que va en las copias de seguridad), sino en el almacén de claves
del sistema, igual que la contraseña del correo de avisos.
"""
import json
import logging
import math
import os
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

log = logging.getLogger("kiosko")
UA = "TrigoTV (tablon informativo del IES Felipe Trigo)"
FUENTES = ("ejemplo", "fronius", "solarweb", "solaredge", "json")
SOLARWEB_API = os.environ.get("TRIGOTV_SOLARWEB_API", "https://api.solarweb.com/swqapi")
SECRETO_CLAVE = "solar_clave"            # AccessKeyValue de Solar.web o clave de SolarEdge
SECRETO_CABECERAS = "solar_cabeceras"    # cabeceras de la fuente JSON (suelen llevar la clave)
CAMPOS = ("potencia", "energia_hoy", "energia_total", "consumo")
UNIDADES = ("W", "kW", "Wh", "kWh", "MWh")
DEFECTO = {
    "activo": False, "fuente": "ejemplo", "url": "", "api_key": "", "site_id": "", "key_id": "",
    "campos": {"potencia": "", "energia_hoy": "", "energia_total": "", "consumo": ""},
    "unidades": {"potencia": "W", "energia_hoy": "Wh", "energia_total": "Wh", "consumo": "W"},
    "potencia_pico_kwp": 0, "co2_kg_kwh": 0, "cada_min": 5, "nombre": "Instalación fotovoltaica del centro",
}
MAX_RESPUESTA = 1_000_000
RE_RUTA = re.compile(r"^[A-Za-z0-9_\-\.\[\]]{0,200}$")


def _pedir(url, espera=20, cabeceras=None) -> bytes:
    if not re.match(r"^https?://", url or "", re.I):
        raise ValueError("La dirección debe empezar por http:// o https://")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json", **(cabeceras or {})})
    with urllib.request.urlopen(req, timeout=espera) as r:
        datos = r.read(MAX_RESPUESTA + 1)
    if len(datos) > MAX_RESPUESTA:
        raise RuntimeError("La respuesta es demasiado grande")
    return datos


def _json(b: bytes):
    try:
        return json.loads(b.decode("utf-8"))
    except UnicodeDecodeError:
        return json.loads(b.decode("latin-1"))


def leer_ruta(obj, ruta: str):
    """«Body.Data.Site.P_PV» o «emeters[0].power» → valor (o None)."""
    if not ruta:
        return None
    actual = obj
    for trozo in re.findall(r"[^.\[\]]+|\[\d+\]", ruta):
        if trozo.startswith("["):
            i = int(trozo[1:-1])
            actual = actual[i] if isinstance(actual, list) and i < len(actual) else None
        else:
            actual = actual.get(trozo) if isinstance(actual, dict) else None
        if actual is None:
            return None
    return actual


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).strip().replace(",", "."))
    except (TypeError, ValueError):
        return None


A_W = {"W": 1, "kW": 1000}
A_WH = {"Wh": 1, "kWh": 1000, "MWh": 1_000_000}


# ---------------------------------------------------------------- fuentes
def lectura_ejemplo(cfg, ahora: datetime):
    """Curva de un día despejado de noviembre en Madrid (aprox. 8:15–18:00), para ver el diseño."""
    kwp = cfg["potencia_pico_kwp"] or 20
    h = ahora.hour + ahora.minute / 60
    salida, puesta = 8.25, 18.0
    f = math.sin(math.pi * (h - salida) / (puesta - salida)) if salida < h < puesta else 0
    potencia = max(0.0, kwp * 1000 * 0.62 * f ** 1.4)
    return {"potencia_w": round(potencia), "energia_hoy_wh": None, "energia_total_wh": kwp * 1_350_000 * 2.5,
            "consumo_w": round(9000 + 6000 * math.sin(math.pi * max(0, min(1, (h - 8) / 7))))}


def lectura_fronius(cfg, ahora):
    base = cfg["url"].strip().rstrip("/")
    if not base:
        raise ValueError("Falta la dirección del inversor (por ejemplo http://192.168.1.60)")
    if not re.match(r"^https?://", base, re.I):
        base = "http://" + base
    url = base if "solar_api" in base else base + "/solar_api/v1/GetPowerFlowRealtimeData.fcgi"
    d = _json(_pedir(url))
    sitio = leer_ruta(d, "Body.Data.Site") or {}
    pv, carga = _num(sitio.get("P_PV")), _num(sitio.get("P_Load"))
    return {"potencia_w": max(0.0, pv or 0.0),
            "energia_hoy_wh": _num(sitio.get("E_Day")), "energia_total_wh": _num(sitio.get("E_Total")),
            "consumo_w": None if carga is None else abs(carga)}        # Fronius da el consumo en negativo


def leer_cabeceras(texto: str) -> dict:
    """«Nombre: valor» por línea → dict (para la fuente JSON)."""
    r = {}
    for linea in (texto or "").splitlines():
        if not linea.strip():
            continue
        nombre, dos, valor = linea.partition(":")
        if not dos or not re.match(r"^[A-Za-z0-9\-_]{1,60}$", nombre.strip()) or any(c in valor for c in "\r\n"):
            raise ValueError(f"Cabecera no válida: «{linea.strip()[:40]}» (formato: Nombre: valor)")
        r[nombre.strip()] = valor.strip()
    return r


# ---------------------------------------------------------------- Fronius Solar.web (Query API)
_sw_cache = {}          # energía de hoy y total: se pide cada 30 min (cada consulta gasta datos del plan)


def _sw(cfg, ruta, consulta=None):
    if not (cfg["key_id"] and cfg["api_key"]):
        raise ValueError("Faltan la AccessKeyId y la AccessKeyValue de Solar.web")
    base = (cfg["url"].strip().rstrip("/") or SOLARWEB_API)
    url = base + ruta + ("?" + urllib.parse.urlencode(consulta) if consulta else "")
    try:
        return _json(_pedir(url, cabeceras={"AccessKeyId": cfg["key_id"], "AccessKeyValue": cfg["api_key"]}))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise RuntimeError("Solar.web no acepta la clave (AccessKeyId / AccessKeyValue) o no da permiso para esa instalación")
        if e.code == 404:
            raise RuntimeError("Solar.web no encuentra esa instalación: revisa el identificador (PvSystemId)")
        if e.code == 429:
            raise RuntimeError("Solar.web pide esperar: demasiadas consultas (sube el intervalo)")
        raise RuntimeError(f"Solar.web respondió {e.code}")
    except urllib.error.URLError as e:
        raise RuntimeError(f"No se puede conectar con Solar.web ({e.reason}). ¿Tiene internet este ordenador?")


def _canales(obj, nombre):
    """Todos los valores numéricos de un canal («PowerPV»…) en la respuesta, esté donde esté."""
    vals = []
    if isinstance(obj, dict):
        if obj.get("channelName") == nombre and _num(obj.get("value")) is not None:
            vals.append(_num(obj["value"]))
        for v in obj.values():
            vals += _canales(v, nombre)
    elif isinstance(obj, list):
        for v in obj:
            vals += _canales(v, nombre)
    return vals


def _primero(obj, *nombres):
    for n in nombres:
        v = _canales(obj, n)
        if v:
            return v[0]
    return None


def instalaciones_solarweb(cfg) -> list:
    """Las instalaciones a las que da acceso la clave: [{id, nombre}]."""
    d = _sw(cfg, "/pvsystems", {"limit": 100})
    vistos, r = set(), []

    def buscar(o):
        if isinstance(o, dict):
            pid = o.get("pvSystemId")
            if pid and pid not in vistos:
                vistos.add(pid)
                r.append({"id": str(pid), "nombre": str(o.get("name") or o.get("pvSystemName") or ""),
                          "kwp": _num(o.get("peakPower"))})
            for v in o.values():
                buscar(v)
        elif isinstance(o, list):
            for v in o:
                buscar(v)
    buscar(d)
    return r


def lectura_solarweb(cfg, ahora):
    if not cfg["site_id"]:
        raise ValueError("Falta el identificador de la instalación (PvSystemId). Pulsa «Buscar mis instalaciones»")
    sid = urllib.parse.quote(cfg["site_id"])
    flujo = _sw(cfg, f"/pvsystems/{sid}/flowdata")
    en_linea = leer_ruta(flujo, "status.isOnline")
    pv = _primero(flujo, "PowerPV", "PowerOutput")          # sin contador inteligente, Fronius da PowerOutput
    if pv is None and en_linea is False:
        pv = 0.0                                             # de noche el inversor se apaga y no envía datos
    if pv is None:
        raise RuntimeError("Solar.web no da la potencia de esa instalación (ni PowerPV ni PowerOutput)")
    carga = _primero(flujo, "PowerLoad")
    # energía de hoy y total: cada 30 min (o si ha cambiado el día)
    clave = (cfg["site_id"], ahora.date().isoformat())
    c = _sw_cache.get(clave)
    if not c or (ahora - c["cuando"]).total_seconds() > 1800:
        hoy = ahora.date().isoformat()
        c = {"cuando": ahora, "hoy": None, "total": None}
        for k, consulta in (("hoy", {"from": hoy, "to": hoy, "channel": "EnergyProductionTotal"}),
                            ("total", {"period": "total", "channel": "EnergyProductionTotal"})):
            try:
                vals = _canales(_sw(cfg, f"/pvsystems/{sid}/aggrdata", consulta), "EnergyProductionTotal")
                c[k] = sum(vals) if vals else None
            except Exception as e:                           # si no lo da, la energía de hoy se calcula con la curva
                log.info("Solar.web: sin %s (%s)", "energía de hoy" if k == "hoy" else "energía total", e)
        _sw_cache.clear()
        _sw_cache[clave] = c
    return {"potencia_w": max(0.0, abs(pv)), "energia_hoy_wh": c["hoy"], "energia_total_wh": c["total"],
            "consumo_w": None if carga is None else abs(carga)}      # Fronius da el consumo en negativo


def lectura_solaredge(cfg, ahora):
    if not (cfg["site_id"] and cfg["api_key"]):
        raise ValueError("Faltan el identificador de la planta y la clave de SolarEdge")
    url = (f"https://monitoringapi.solaredge.com/site/{urllib.parse.quote(cfg['site_id'])}/overview"
           f"?api_key={urllib.parse.quote(cfg['api_key'])}")
    try:
        d = _json(_pedir(url)).get("overview", {})
    except urllib.error.HTTPError as e:
        raise RuntimeError("SolarEdge no acepta la clave o el identificador" if e.code in (401, 403) else f"SolarEdge respondió {e.code}")
    return {"potencia_w": _num(leer_ruta(d, "currentPower.power")),
            "energia_hoy_wh": _num(leer_ruta(d, "lastDayData.energy")),
            "energia_total_wh": _num(leer_ruta(d, "lifeTimeData.energy")), "consumo_w": None}


def lectura_json(cfg, ahora):
    d = _json(_pedir(cfg["url"], cabeceras=leer_cabeceras(cfg.get("cabeceras", ""))))
    r = {}
    for campo in CAMPOS:
        v = _num(leer_ruta(d, cfg["campos"].get(campo, "")))
        u = cfg["unidades"].get(campo, "W")
        factor = A_W.get(u) if campo in ("potencia", "consumo") else A_WH.get(u)
        clave = {"potencia": "potencia_w", "energia_hoy": "energia_hoy_wh", "energia_total": "energia_total_wh", "consumo": "consumo_w"}[campo]
        r[clave] = None if v is None else v * (factor or 1)
    if r["potencia_w"] is None:
        raise RuntimeError("No se encuentra la potencia en el campo indicado («%s»)" % cfg["campos"].get("potencia", ""))
    return r


LECTORES = {"ejemplo": lectura_ejemplo, "fronius": lectura_fronius, "solarweb": lectura_solarweb,
            "solaredge": lectura_solaredge, "json": lectura_json}


# ---------------------------------------------------------------- servicio
class Solar:
    def __init__(self, carpeta: Path, cfg: dict, al_cambiar=lambda: None, almacen=lambda: None, guardar_config=None):
        """almacen() → objeto con _secreto/_guardar_secreto (el de los avisos: almacén de claves del sistema)."""
        self.ruta = carpeta / "solar.json"
        self.cfg = cfg
        self.al_cambiar = al_cambiar
        self.almacen = almacen
        self.guardar_config = guardar_config
        self.ahora = threading.Event()
        try:
            self.datos = json.loads(self.ruta.read_text(encoding="utf-8"))
        except Exception:
            self.datos = {}

    # --- claves fuera de config.json
    def _secreto(self, nombre) -> str:
        a = self.almacen()
        return a._secreto(nombre) if a else ""

    def _guardar_secreto(self, nombre, valor):
        a = self.almacen()
        if not a:
            raise ValueError("El almacén de claves todavía no está listo: espera unos segundos y vuelve a guardar")
        a._guardar_secreto(nombre, valor)

    def mover_clave_antigua(self):
        """Las versiones anteriores guardaban la clave de SolarEdge en config.json: se pasa al almacén."""
        vieja = (self.cfg.get("solar") or {}).get("api_key")
        if vieja and self.almacen():
            try:
                self._guardar_secreto(SECRETO_CLAVE, vieja)
                self.cfg["solar"]["api_key"] = ""
                if self.guardar_config:
                    self.guardar_config({"solar": self.cfg["solar"]})
                log.info("Fotovoltaica: clave movida de config.json al almacén de claves")
            except Exception as e:
                log.warning("Fotovoltaica: no se pudo mover la clave al almacén (%s)", e)

    def conf(self) -> dict:
        c = json.loads(json.dumps({**DEFECTO, **(self.cfg.get("solar") or {})}))
        c["api_key"] = self._secreto(SECRETO_CLAVE) or c.get("api_key") or ""
        c["cabeceras"] = self._secreto(SECRETO_CABECERAS)
        c["campos"] = {**DEFECTO["campos"], **(c.get("campos") or {})}
        c["unidades"] = {**DEFECTO["unidades"], **(c.get("unidades") or {})}
        c["cada_min"] = max(1, min(60, int(c.get("cada_min") or 5)))
        return c

    def leer(self, c=None):
        c = c or self.conf()
        return LECTORES[c["fuente"]](c, datetime.now())

    def actualizar(self):
        c = self.conf()
        if not c["activo"]:
            if self.datos.get("activo"):
                self.datos = {"activo": False}
                self._guardar()
                self.al_cambiar()
            return
        ahora = datetime.now()
        hoy = ahora.date().isoformat()
        curva = self.datos.get("curva", []) if self.datos.get("fecha") == hoy and self.datos.get("fuente") == c["fuente"] else []
        if c["fuente"] == "ejemplo" and not curva:          # el ejemplo trae ya dibujada la mañana
            for m in range(8 * 60, ahora.hour * 60 + ahora.minute, 10):
                t = ahora.replace(hour=m // 60, minute=m % 60)
                curva.append([t.strftime("%H:%M"), lectura_ejemplo(c, t)["potencia_w"]])
        try:
            l = self.leer(c)
            error = ""
        except Exception as e:
            log.warning("Fotovoltaica: %s", e)
            self.datos = {**self.datos, "error": str(e), "activo": True}
            self._guardar()
            return
        p = l.get("potencia_w")
        if p is not None:
            curva.append([ahora.strftime("%H:%M"), round(p)])
            curva = curva[-400:]
        # si la fuente no da la energía de hoy, se calcula con la curva (potencia × tiempo)
        e_hoy = l.get("energia_hoy_wh")
        if e_hoy is None and len(curva) > 1:
            e_hoy = 0.0
            for (h1, p1), (h2, p2) in zip(curva, curva[1:]):
                t1 = int(h1[:2]) * 60 + int(h1[3:]); t2 = int(h2[:2]) * 60 + int(h2[3:])
                if 0 < t2 - t1 <= 30:
                    e_hoy += (p1 + p2) / 2 * (t2 - t1) / 60
        kwh_hoy = None if e_hoy is None else round(e_hoy / 1000, 1)
        nuevo = {
            "activo": True, "fuente": c["fuente"], "ejemplo": c["fuente"] == "ejemplo", "nombre": c["nombre"],
            "fecha": hoy, "actualizado": ahora.isoformat(timespec="seconds"),
            "potencia_kw": None if p is None else round(p / 1000, 2),
            "pico_kwp": c["potencia_pico_kwp"] or None,
            "energia_hoy_kwh": kwh_hoy,
            "energia_total_mwh": None if l.get("energia_total_wh") is None else round(l["energia_total_wh"] / 1e6, 2),
            "consumo_kw": None if l.get("consumo_w") is None else round(l["consumo_w"] / 1000, 2),
            "co2_hoy_kg": round(kwh_hoy * c["co2_kg_kwh"], 1) if kwh_hoy is not None and c["co2_kg_kwh"] else None,
            "co2_total_t": (round(l["energia_total_wh"] / 1000 * c["co2_kg_kwh"] / 1000, 1)
                            if l.get("energia_total_wh") is not None and c["co2_kg_kwh"] else None),
            "curva": curva, "error": error,
        }
        self.datos = nuevo
        self._guardar()
        self.al_cambiar()

    def _guardar(self):
        tmp = self.ruta.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.datos, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.ruta)

    def para_pantalla(self) -> dict:
        return {k: v for k, v in self.datos.items() if k != "error"}

    def hilo(self):
        while True:
            try:
                self.actualizar()
            except Exception as e:
                log.warning("Fotovoltaica: %s", e)
            self.ahora.wait(self.conf()["cada_min"] * 60)
            self.ahora.clear()

    # --- panel de administración
    def cambiar(self, d: dict, guardar_config) -> dict:
        actual = self.conf()
        if "activo" in d:
            actual["activo"] = bool(d["activo"])
        if d.get("fuente") is not None:
            if d["fuente"] not in FUENTES:
                raise ValueError("Fuente no válida")
            actual["fuente"] = d["fuente"]
        if "url" in d:
            url = str(d["url"]).strip()[:500]
            if url and not re.match(r"^(https?://)?[\w.\-:\[\]]+(/.*)?$", url):
                raise ValueError("Dirección no válida")
            actual["url"] = url
        if "site_id" in d:
            sid = str(d["site_id"]).strip()
            if sid and not re.match(r"^[0-9A-Za-z\-]{1,60}$", sid):
                raise ValueError("Identificador de la instalación no válido")
            actual["site_id"] = sid
        if "key_id" in d:
            kid = str(d["key_id"]).strip()
            if kid and not re.match(r"^[A-Za-z0-9\-_]{4,100}$", kid):
                raise ValueError("AccessKeyId no válida")
            actual["key_id"] = kid
        if d.get("api_key"):
            clave = str(d["api_key"]).strip()
            if not re.match(r"^[A-Za-z0-9._\-]{8,300}$", clave):
                raise ValueError("Clave no válida")
            self._guardar_secreto(SECRETO_CLAVE, clave)
        if d.get("borrar_clave"):
            self._guardar_secreto(SECRETO_CLAVE, "")
        if d.get("cabeceras") is not None and str(d["cabeceras"]).strip():
            texto = str(d["cabeceras"]).strip()[:2000]
            leer_cabeceras(texto)                                  # que esté bien escrito
            self._guardar_secreto(SECRETO_CABECERAS, texto)
        if d.get("borrar_cabeceras"):
            self._guardar_secreto(SECRETO_CABECERAS, "")
        actual["api_key"] = ""                                     # nunca en config.json
        actual.pop("cabeceras", None)
        for campo in CAMPOS:
            ruta = (d.get("campos") or {}).get(campo)
            if ruta is not None:
                if not RE_RUTA.match(str(ruta).strip()):
                    raise ValueError(f"Campo no válido: {ruta}")
                actual["campos"][campo] = str(ruta).strip()
            u = (d.get("unidades") or {}).get(campo)
            if u is not None:
                if u not in UNIDADES:
                    raise ValueError("Unidad no válida")
                actual["unidades"][campo] = u
        for k, lo, hi in (("potencia_pico_kwp", 0, 100000), ("co2_kg_kwh", 0, 2)):
            if k in d:
                try:
                    v = float(str(d[k]).replace(",", ".") or 0)
                except ValueError:
                    raise ValueError("Número no válido")
                if not lo <= v <= hi:
                    raise ValueError("Valor fuera de rango")
                actual[k] = round(v, 3)
        if "nombre" in d:
            actual["nombre"] = str(d["nombre"]).strip()[:80] or DEFECTO["nombre"]
        actual.pop("cada_min", None)
        self.cfg["solar"] = actual
        guardar_config({"solar": actual})
        self.ahora.set()
        return self.resumen()

    def probar(self, d: dict) -> dict:
        """Lee una vez con la configuración guardada y devuelve lo que entiende + el principio de la respuesta."""
        c = self.conf()
        crudo = ""
        try:
            if c["fuente"] == "json" and c["url"]:
                crudo = _pedir(c["url"], cabeceras=leer_cabeceras(c["cabeceras"])).decode("utf-8", "replace")[:3000]
            elif c["fuente"] == "solarweb" and c["site_id"]:
                crudo = json.dumps(_sw(c, f"/pvsystems/{urllib.parse.quote(c['site_id'])}/flowdata"),
                                   ensure_ascii=False, indent=1)[:3000]
            lectura = self.leer(c)
            return {"ok": True, "lectura": lectura, "crudo": crudo}
        except Exception as e:
            return {"ok": False, "error": str(e), "crudo": crudo}

    def instalaciones(self) -> list:
        return instalaciones_solarweb(self.conf())

    def resumen(self) -> dict:
        c = self.conf()
        return {**{k: v for k, v in c.items() if k not in ("api_key", "cabeceras")}, "clave_guardada": bool(c["api_key"]),
                "cabeceras_guardadas": bool(c["cabeceras"]), "datos": self.datos}
