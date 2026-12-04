"""
Perfiles de pantalla: cada ordenador con su televisor muestra una cosa distinta.

- tipo «parte»   → la pantalla de jefatura: el parte de guardias del día a pantalla completa. Se personaliza con
  «vista_parte»: título, cabecera, dónde va «Faltan hoy», el resto del día, tamaño de letra, avisos y una cinta.
- tipo «pantalla» → el tablón normal, eligiendo qué se ve: guardias, eventos, noticias, tiempo, fotovoltaica.
  Puede llevar un «diseño por huecos»: se elige una plantilla (2 columnas, 1 grande + lateral, 2×2…) y qué va
  en cada hueco, cómo es la cabecera, la franja de guardias y una cinta de titulares abajo. Sin diseño, se ve
  como siempre (eventos y noticias en dos columnas).
- «sonido»: lo que suena cuando un grupo sigue sin profesor pasados los minutos de aviso (pitido, voz que dice el
  grupo, y modo «extreme» que dice el nombre de quien ha firmado la guardia y no ha ido). Solo en pantallas que ya
  muestran el parte o las guardias: la del hall nunca dice nombres.

Cómo sabe el servidor qué perfil es cada ordenador:
- Si la IP del ordenador está en la lista «ips» de un perfil, ESE es su perfil siempre (aunque en la dirección
  ponga otro) y no necesita iniciar sesión. Así un ordenador del hall nunca recibe datos de profesores.
- Si no, vale el perfil que diga la dirección: http://IP:8080/?pantalla=hall
- Sin perfil: el tablón general de siempre.
"""
import ipaddress
import json
import re
import threading
from pathlib import Path

TIPOS = ("pantalla", "parte")
RE_ID = re.compile(r"^[a-z0-9-]{1,24}$")
DEFECTO = [
    {"id": "jefatura", "nombre": "Jefatura", "tipo": "parte", "ips": [], "sonido": {"pitido": True, "voz": True}},
    {"id": "hall", "nombre": "Hall", "tipo": "pantalla", "ips": [],
     "guardias": False, "ausentes": False, "eventos": True, "noticias": True, "tiempo": "alternar", "solar": "alternar"},
    {"id": "sala", "nombre": "Sala de profesores", "tipo": "pantalla", "ips": [],
     "guardias": True, "ausentes": False, "eventos": True, "noticias": True, "tiempo": "cabecera", "solar": "oculto"},
]
CAMPOS_PANTALLA = {"guardias": False, "ausentes": False, "eventos": True, "noticias": True, "tiempo": "alternar", "solar": "alternar"}

# ---------------------------------------------------------------- diseño por huecos
PLANTILLAS = {            # id: (nº de huecos, proporción por defecto)
    "una": (1, 50), "dos-columnas": (2, 50), "dos-filas": (2, 50), "grande-lateral": (3, 64),
    "lateral-grande": (3, 64), "grande-abajo": (3, 60), "tres-columnas": (3, 50), "cuadricula": (4, 50),
    "grande-tres": (4, 64),
}
CONTENIDOS = ("eventos", "noticias", "tiempo", "solar", "reloj", "guardias", "texto")
UNICOS = ("eventos", "noticias", "tiempo", "solar", "reloj", "guardias")      # cada uno, en un solo hueco
ESTILOS = {"noticias": ("lista", "carrusel"), "eventos": ("lista", "compacta")}
CABECERAS = ("completa", "compacta", "oculta")
BANDAS = ("no", "arriba", "abajo")
CINTAS = ("no", "noticias", "eventos", "texto")
VELOCIDADES = ("lenta", "normal", "rapida")
NOMBRES_CONTENIDO = {"eventos": "Eventos", "noticias": "Noticias", "tiempo": "El tiempo", "solar": "Fotovoltaica",
                     "reloj": "Reloj", "guardias": "Guardias", "texto": "Texto"}
DISENO_DEFECTO = {
    "plantilla": "grande-lateral", "proporcion": 64, "cabecera": "completa", "cabecera_tiempo": False,
    "guardias_banda": "no", "cinta": "no", "cinta_texto": "", "cinta_velocidad": "normal",
    "huecos": [{"contenido": "noticias", "estilo": "carrusel", "alternar": []},
               {"contenido": "tiempo"}, {"contenido": "eventos", "estilo": "lista"}],
}


# ---------------------------------------------------------------- sonido de guardias
REPETIR = (0, 2, 3, 5, 10)                    # minutos entre avisos mientras el grupo siga solo (0 = una vez)
SONIDO_DEFECTO = {"pitido": False, "voz": False, "extreme": False, "repetir": 3}


def limpiar_sonido(s, defecto=None) -> dict:
    """pitido: dos tonos · voz: «2º ESO B, aula 12, sigue sin profesor» · extreme: además, el nombre de quien ha
    firmado la guardia de esa hora y no está con ningún grupo."""
    base = dict(defecto or SONIDO_DEFECTO)
    s = s if isinstance(s, dict) else {}
    out = {k: bool(s.get(k, base[k])) for k in ("pitido", "voz", "extreme")}
    try:
        r = int(s.get("repetir", base["repetir"]))
    except (TypeError, ValueError):
        r = base["repetir"]
    out["repetir"] = r if r in REPETIR else 3
    return out


def suena(perfil) -> bool:
    """Solo pueden sonar (y decir nombres) las pantallas que ya muestran el parte o las guardias."""
    return bool(perfil) and (perfil["tipo"] == "parte" or bool(perfil.get("guardias")))


# ---------------------------------------------------------------- aspecto propio de cada pantalla y tablet
# "" = como el resto del centro (Configuración › Aspecto). Así cada pantalla puede tener su tema, claro u oscuro,
# su color de acento y su tamaño de letra sin tocar las demás.
TEMAS_ASPECTO = ("noche", "trigo", "verde", "contraste")
RE_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
ASPECTO_DEFECTO = {"tema": "", "modo": "", "acento": "", "letra": 0, "titulo": ""}


def limpiar_aspecto(a) -> dict:
    a = a if isinstance(a, dict) else {}
    try:
        letra = int(a.get("letra") or 0)
    except (TypeError, ValueError):
        letra = 0
    return {"tema": a.get("tema") if a.get("tema") in TEMAS_ASPECTO else "",
            "modo": a.get("modo") if a.get("modo") in ("oscuro", "claro") else "",
            "acento": a["acento"].lower() if isinstance(a.get("acento"), str) and RE_HEX.match(a["acento"]) else "",
            "letra": max(70, min(160, letra)) if letra else 0,
            "titulo": _texto(a.get("titulo"), 60)}


def colores_con_aspecto(aspecto, base: dict) -> dict:
    """{modo, colores} de una pantalla: los del centro cambiados por su aspecto propio."""
    import contenido
    asp = limpiar_aspecto(aspecto)
    modo = asp["modo"] or base.get("modo", "oscuro")
    if asp["tema"] or (asp["modo"] and asp["modo"] != base.get("modo")):
        tema = asp["tema"] or (base.get("tema") if base.get("tema") in contenido.TEMAS else base.get("tema_base", "noche"))
        colores = dict(contenido.TEMAS.get(tema, contenido.TEMAS["noche"])[modo])
    else:
        colores = dict(base.get("colores") or {})
    if asp["acento"]:
        colores["acento"] = asp["acento"]
    return {"modo": modo, "colores": colores}


# las tablets también se personalizan (no son «pantallas»: no van por IP, se preparan con su QR)
TABLETS_DEFECTO = {
    "guardias": {"titulo": "Parte de guardias", "letra": "normal", "mensaje": "", "aspecto": {}},
    "huelga": {"titulo": "Firma de huelga", "letra": "normal", "mensaje": "", "aspecto": {}},
}
LETRAS_TABLET = ("normal", "grande", "muy-grande")


def limpiar_tablets(t) -> dict:
    t = t if isinstance(t, dict) else {}
    out = {}
    for k, d in TABLETS_DEFECTO.items():
        v = t.get(k) if isinstance(t.get(k), dict) else {}
        out[k] = {"titulo": _texto(v.get("titulo"), 50) or d["titulo"],
                  "letra": v.get("letra") if v.get("letra") in LETRAS_TABLET else "normal",
                  "mensaje": _texto(v.get("mensaje"), 200),
                  "aspecto": limpiar_aspecto(v.get("aspecto"))}
    return out


# ---------------------------------------------------------------- pantalla de jefatura (tipo «parte»)
VISTA_PARTE_DEFECTO = {"titulo": "Jefatura · Parte de guardias", "cabecera": "completa", "faltan": "izquierda",
                       "orden": "guardias-grupos", "resto_dia": True, "tamano": "normal", "banda_alerta": True,
                       "huelga": True, "cinta": "", "cinta_velocidad": "normal"}
FALTAN = ("izquierda", "derecha", "oculto")
ORDENES = ("guardias-grupos", "grupos-guardias")
TAMANOS = ("normal", "grande", "muy-grande")


def limpiar_vista_parte(v) -> dict:
    v = v if isinstance(v, dict) else {}
    d = VISTA_PARTE_DEFECTO
    return {"titulo": _texto(v.get("titulo"), 60) or d["titulo"],
            "cabecera": v.get("cabecera") if v.get("cabecera") in CABECERAS else d["cabecera"],
            "faltan": v.get("faltan") if v.get("faltan") in FALTAN else d["faltan"],
            "orden": v.get("orden") if v.get("orden") in ORDENES else d["orden"],
            "resto_dia": bool(v.get("resto_dia", d["resto_dia"])),
            "tamano": v.get("tamano") if v.get("tamano") in TAMANOS else d["tamano"],
            "banda_alerta": bool(v.get("banda_alerta", d["banda_alerta"])),
            "huelga": bool(v.get("huelga", d["huelga"])),
            "cinta": _texto(v.get("cinta"), 300),
            "cinta_velocidad": v.get("cinta_velocidad") if v.get("cinta_velocidad") in VELOCIDADES else d["cinta_velocidad"]}


def _texto(v, n):
    return " ".join(str(v or "").split())[:n]


def limpiar_diseno(d, nombre="la pantalla"):
    """Diseño válido o ValueError con un mensaje claro. None = sin diseño (como siempre)."""
    if not d:
        return None
    if not isinstance(d, dict):
        raise ValueError("Diseño no válido")
    plantilla = d.get("plantilla") if d.get("plantilla") in PLANTILLAS else DISENO_DEFECTO["plantilla"]
    n, prop = PLANTILLAS[plantilla]
    try:
        prop = max(30, min(75, int(d.get("proporcion", prop))))
    except (TypeError, ValueError):
        pass
    huecos, vistos = [], set()
    origen = d.get("huecos") if isinstance(d.get("huecos"), list) else []
    for i in range(n):
        h = origen[i] if i < len(origen) and isinstance(origen[i], dict) else {}
        c = h.get("contenido")
        if c not in CONTENIDOS:
            raise ValueError(f"En «{nombre}», elige qué va en el hueco {i + 1}")
        if c in UNICOS:
            if c in vistos:
                raise ValueError(f"En «{nombre}», «{NOMBRES_CONTENIDO[c]}» está en dos huecos: cada cosa solo puede ir en uno")
            vistos.add(c)
        x = {"contenido": c, "titulo_visible": h.get("titulo_visible", True) is not False}
        if c in ESTILOS:
            x["estilo"] = h.get("estilo") if h.get("estilo") in ESTILOS[c] else ESTILOS[c][0]
        if c == "noticias":
            x["alternar"] = [k for k in ("tiempo", "solar") if k in (h.get("alternar") or [])]
        if c == "texto":
            x["titulo"] = _texto(h.get("titulo"), 60)
            x["texto"] = str(h.get("texto") or "").strip()[:600]
            if not (x["titulo"] or x["texto"]):
                raise ValueError(f"En «{nombre}», el hueco {i + 1} es de texto: escribe el título o el texto")
        huecos.append(x)
    for x in huecos:                             # lo que ya tiene su hueco no se alterna con las noticias
        if x["contenido"] == "noticias":
            x["alternar"] = [k for k in x["alternar"] if k not in vistos]
    out = {"plantilla": plantilla, "proporcion": prop, "huecos": huecos,
           "cabecera": d.get("cabecera") if d.get("cabecera") in CABECERAS else "completa",
           "cabecera_tiempo": bool(d.get("cabecera_tiempo")) and "tiempo" not in vistos,
           "guardias_banda": d.get("guardias_banda") if d.get("guardias_banda") in BANDAS else "no",
           "cinta": d.get("cinta") if d.get("cinta") in CINTAS else "no",
           "cinta_texto": _texto(d.get("cinta_texto"), 300),
           "cinta_velocidad": d.get("cinta_velocidad") if d.get("cinta_velocidad") in VELOCIDADES else "normal"}
    if "guardias" in vistos:
        out["guardias_banda"] = "no"             # ya está en un hueco
    if out["cinta"] == "texto" and not out["cinta_texto"]:
        raise ValueError(f"En «{nombre}», la cinta de abajo es de texto: escribe el texto (o quita la cinta)")
    return out


def lo_que_muestra(d) -> dict:
    """Con un diseño, qué datos necesita la pantalla (así no recibe nada que no muestre)."""
    cont = {h["contenido"] for h in d["huecos"]}
    alt = next((h["alternar"] for h in d["huecos"] if h["contenido"] == "noticias"), [])
    tiempo = ("ambos" if "tiempo" in alt and d["cabecera_tiempo"] else "alternar" if "tiempo" in alt
              else "cabecera" if d["cabecera_tiempo"] else "oculto")
    return {"eventos": "eventos" in cont or d["cinta"] == "eventos",
            "noticias": "noticias" in cont or d["cinta"] == "noticias",
            "guardias": "guardias" in cont or d["guardias_banda"] != "no",
            "tiempo": tiempo, "solar": "alternar" if "solar" in alt else "oculto"}


def _limpiar(p: dict) -> dict:
    pid = str(p.get("id") or "").strip().lower()
    if not RE_ID.match(pid):
        raise ValueError("El identificador de la pantalla solo puede tener minúsculas, números y guiones (por ejemplo «hall»)")
    nombre = " ".join(str(p.get("nombre") or "").split())[:40]
    if not nombre:
        raise ValueError("Falta el nombre de la pantalla")
    tipo = p.get("tipo") if p.get("tipo") in TIPOS else "pantalla"
    ips = []
    for x in (re.split(r"[\s,;]+", p["ips"]) if isinstance(p.get("ips"), str) else (p.get("ips") or [])):
        x = str(x).strip()
        if not x:
            continue
        try:
            ipaddress.ip_network(x, strict=False)
        except ValueError:
            raise ValueError(f"«{x}» no es una IP válida (por ejemplo 10.229.140.150)")
        ips.append(x)
    out = {"id": pid, "nombre": nombre, "tipo": tipo, "ips": ips[:10]}
    if tipo == "pantalla":
        diseno = limpiar_diseno(p.get("diseno"), nombre)
        if diseno:
            out["diseno"] = diseno
            p = {**p, **lo_que_muestra(diseno)}
        for k, v in CAMPOS_PANTALLA.items():
            val = p.get(k, v)
            if k == "tiempo":
                out[k] = val if val in ("alternar", "cabecera", "ambos", "oculto") else v
            elif k == "solar":
                out[k] = val if val in ("alternar", "oculto") else v
            else:
                out[k] = bool(val)
        if not out.get("diseno") and not (out["eventos"] or out["noticias"]):
            raise ValueError(f"La pantalla «{nombre}» tiene que mostrar al menos eventos o noticias")
    else:
        out["vista_parte"] = limpiar_vista_parte(p.get("vista_parte"))
    if suena(out):
        out["sonido"] = limpiar_sonido(p.get("sonido"))
    asp = limpiar_aspecto(p.get("aspecto"))
    if asp != ASPECTO_DEFECTO:
        out["aspecto"] = asp
    return out


class Perfiles:
    def __init__(self, ruta: Path):
        self.ruta = ruta
        self.lock = threading.Lock()
        try:
            self.lista = [_limpiar(p) for p in json.loads(ruta.read_text(encoding="utf-8"))]
        except Exception:
            self.lista = [_limpiar(p) for p in DEFECTO]
        self.ruta_tablets = ruta.with_name("tablets.json")
        try:
            self.tablets = limpiar_tablets(json.loads(self.ruta_tablets.read_text(encoding="utf-8")))
        except Exception:
            self.tablets = limpiar_tablets(None)

    def guardar_tablets(self, t):
        nuevas = limpiar_tablets(t)
        with self.lock:
            self.tablets = nuevas
            tmp = self.ruta_tablets.with_suffix(".tmp")
            tmp.write_text(json.dumps(nuevas, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(self.ruta_tablets)
        return nuevas

    def tema(self, pedido: str, perfil, base: dict) -> dict:
        """Colores para /datos/tema.json: los de la tablet o pantalla que lo pide (o los del centro)."""
        if pedido in ("tablet-guardias", "tablet-huelga"):
            return colores_con_aspecto(self.tablets[pedido.split("-")[1]]["aspecto"], base)
        return colores_con_aspecto((perfil or {}).get("aspecto"), base)

    def guardar(self, lista):
        nueva = [_limpiar(p) for p in lista or []]
        ids = [p["id"] for p in nueva]
        if len(ids) != len(set(ids)):
            raise ValueError("Hay dos pantallas con el mismo identificador")
        vistas = {}
        for p in nueva:
            for ip in p["ips"]:
                if ip in vistas:
                    raise ValueError(f"La IP {ip} está a la vez en «{vistas[ip]}» y en «{p['nombre']}»")
                vistas[ip] = p["nombre"]
        with self.lock:
            self.lista = nueva
            tmp = self.ruta.with_suffix(".tmp")
            tmp.write_text(json.dumps(nueva, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(self.ruta)
        return nueva

    def cambiar_sonidos(self, sonidos: dict):
        """Solo el sonido de cada pantalla (desde «Sonido de guardias»), sin tocar lo demás."""
        if not isinstance(sonidos, dict):
            raise ValueError("Datos de sonido no válidos")
        nueva = []
        for p in self.lista:
            if p["id"] in sonidos and suena(p):
                p = {**p, "sonido": limpiar_sonido(sonidos[p["id"]])}
            nueva.append(p)
        return self.guardar(nueva)

    def obtener(self, pid):
        return next((p for p in self.lista if p["id"] == pid), None)

    def por_ip(self, ip: str):
        try:
            dir_ip = ipaddress.ip_address(ip)
        except ValueError:
            return None
        for p in self.lista:
            for red in p["ips"]:
                if dir_ip in ipaddress.ip_network(red, strict=False):
                    return p
        return None

    def resolver(self, ip: str, pedido: str, rol):
        """El perfil de esta petición. La IP manda; si no, el que se pide (solo si no está atado a otras IP,
        salvo para administradores, que pueden ver cualquiera como vista previa)."""
        fijo = self.por_ip(ip)
        if fijo and rol != "admin":
            return fijo
        p = self.obtener(str(pedido or "").lower())
        if p and (not p["ips"] or rol == "admin"):
            return p
        return fijo

    @staticmethod
    def permite(perfil, que: str) -> bool:
        """que: guardias | parte | eventos | noticias. Sin perfil: todo (el tablón general de siempre)."""
        if perfil is None:
            return True
        if perfil["tipo"] == "parte":
            return que in ("parte", "guardias")
        if que == "parte":
            return False
        return bool(perfil.get(que, False))

    @staticmethod
    def apariencia(perfil, base: dict) -> dict:
        """La apariencia general con lo que cambia este perfil."""
        a = dict(base)
        a.pop("sonido", None)
        if perfil and perfil.get("aspecto"):
            asp = perfil["aspecto"]
            a.update(colores_con_aspecto(asp, base))
            if asp["letra"]:
                a["tamano_letra"] = asp["letra"]
            if asp["titulo"]:
                a["nombre"] = asp["titulo"]
            if asp["tema"] or asp["modo"]:                     # los colores por sección eran para el tema del centro
                a["secciones"] = {k: {"fondo": "", "acento": ""} for k in (base.get("secciones") or {})}
        if perfil and suena(perfil):
            a["sonido"] = perfil.get("sonido") or limpiar_sonido(None)
        if perfil and perfil["tipo"] == "parte":
            a["perfil"] = {"id": perfil["id"], "nombre": perfil["nombre"]}
            a["vista_parte"] = perfil.get("vista_parte") or limpiar_vista_parte(None)
            return a
        if not perfil or perfil["tipo"] != "pantalla":
            return a
        if not perfil["guardias"]:
            a["guardias_posicion"] = "oculta"
        elif a.get("guardias_posicion") == "oculta":
            a["guardias_posicion"] = "abajo"
        a["guardias_ausente"] = bool(perfil["ausentes"])
        if perfil["eventos"] and not perfil["noticias"]:
            a["distribucion"] = "solo-eventos"
        elif perfil["noticias"] and not perfil["eventos"]:
            a["distribucion"] = "solo-noticias"
        elif a.get("distribucion") in ("solo-eventos", "solo-noticias"):
            a["distribucion"] = "eventos-noticias"
        a["tiempo_mostrar"] = perfil["tiempo"]
        a["solar_mostrar"] = perfil["solar"]
        a["perfil"] = {"id": perfil["id"], "nombre": perfil["nombre"]}
        d = perfil.get("diseno")
        if d:
            a["diseno"] = d
            a["guardias_posicion"] = d["guardias_banda"] if d["guardias_banda"] != "no" else "oculta"
            for h in d["huecos"]:
                if h["contenido"] == "noticias":
                    a["noticias_modo"] = h["estilo"]
                if h["contenido"] == "guardias":
                    a["guardias_posicion"] = "hueco"
        return a


def lanzador_bat(nombre: str, url: str) -> bytes:
    """Archivo .bat para el ordenador de esa pantalla: abre el navegador a pantalla completa con su dirección."""
    texto = f"""@echo off
rem ================================================================
rem  TrigoTV - pantalla «{nombre}»
rem  Abre {url} a pantalla completa.
rem  Para que arranque sola al encender el ordenador: pulsa Windows+R,
rem  escribe  shell:startup  y copia este archivo en esa carpeta.
rem  Para salir de la pantalla completa: Alt+F4.
rem ================================================================
set "URL={url}"
rem espera a que haya red (y a que el ordenador de TrigoTV este encendido)
timeout /t 20 /nobreak >nul
set "CHROME=%ProgramFiles%\\Google\\Chrome\\Application\\chrome.exe"
if not exist "%CHROME%" set "CHROME=%ProgramFiles(x86)%\\Google\\Chrome\\Application\\chrome.exe"
if not exist "%CHROME%" set "CHROME=%LocalAppData%\\Google\\Chrome\\Application\\chrome.exe"
set "PERFIL=%LocalAppData%\\TrigoTV-pantalla"
if exist "%CHROME%" (
  start "" "%CHROME%" --kiosk --user-data-dir="%PERFIL%" --no-first-run --noerrdialogs --disable-session-crashed-bubble --disable-infobars --autoplay-policy=no-user-gesture-required "%URL%"
) else (
  start "" msedge --kiosk "%URL%" --edge-kiosk-type=fullscreen --user-data-dir="%PERFIL%" --no-first-run --autoplay-policy=no-user-gesture-required
)
"""
    return texto.replace("\n", "\r\n").encode("cp1252", "replace")
