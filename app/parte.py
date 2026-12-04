"""
Parte de guardias digital (sustituye a la hoja «Guardias de aula» en papel).

- Profesores: código (206A, 1054…), nombre y un PIN de 4 a 8 letras o cifras (p. ej. 4821 o 017A) para firmar en la tablet.
- Cuadrante semanal fijo: quién tiene guardia en cada franja de cada día (L, M, X, J, V).
- Parte de cada día (datos/partes/AAAA-MM-DD.json), que se crea solo a partir del cuadrante:
    · firmas de los profesores de guardia (con la hora),
    · ausencias que apunta jefatura (profesor ausente, grupo y aula en cada franja),
    · «profesor que acude» a cada grupo, que se apunta él mismo en la tablet con su PIN.
- Hoja imprimible con el mismo formato que la de papel y exportación a CSV.
"""
import collections
import csv
import hashlib
import hmac
import html
import io
import json
import re
import secrets
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

DIAS = ["L", "M", "X", "J", "V"]
NOMBRE_DIA = {"L": "Lunes", "M": "Martes", "X": "Miércoles", "J": "Jueves", "V": "Viernes", "S": "Sábado", "D": "Domingo"}
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
RE_CODIGO = re.compile(r"^[0-9A-Z]{1,8}$")
RE_CORREO_PROF = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")


def _sin_tildes(t: str) -> str:
    import unicodedata
    return " ".join("".join(c for c in unicodedata.normalize("NFD", str(t or "").lower()) if unicodedata.category(c) != "Mn").split())
RE_PIN = re.compile(r"^[0-9A-Z]{4,8}$")      # PIN alfanumérico: 4 a 8 letras o cifras (sin distinguir mayúsculas)


def pin_limpio(pin) -> str:
    """«017a», « 017A » → «017A». Las letras no distinguen mayúsculas; los espacios no cuentan."""
    return re.sub(r"\s+", "", str(pin or "")).upper()
RE_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MAX_FALLOS, BLOQUEO_SEG = 5, 600
FIRMA_ANTES, FIRMA_DESPUES = 10, 15        # minutos: se puede firmar desde 10 min antes de empezar hasta 15 después de acabar
AJUSTES = {"inicio_curso": "", "caras_tablet": True, "caras_pantalla": True, "firma_libre": False,
           "aviso_minutos": 5, "sonido_tablet": True,
           "reparto_auto": False}          # reparto automático de los grupos sin profesor según la cuota de cada uno
CARAS = ("feliz", "neutra", "enfadada")


def ahora() -> datetime:
    """Hora actual (función aparte para poder simularla en las pruebas)."""
    return datetime.now()


def hoy() -> str:
    return ahora().date().isoformat()


def _min(hm: str) -> int:
    h, m = hm.split(":")
    return int(h) * 60 + int(m)


def inicio_curso_por_defecto(fecha: str) -> str:
    d = date.fromisoformat(fecha)
    return f"{d.year if d.month >= 9 else d.year - 1}-09-01"


def _hash_pin(pin: str, sal: bytes = None) -> str:
    sal = sal or secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", pin_limpio(pin).encode(), sal, 120_000)
    return sal.hex() + "$" + h.hex()


def _pin_ok(pin: str, guardado: str) -> bool:
    try:
        sal, h = guardado.split("$")
        return hmac.compare_digest(_hash_pin(pin, bytes.fromhex(sal)).split("$")[1], h)
    except Exception:
        return False


def _clave_pin(carpeta: Path) -> bytes:
    """Clave secreta del servidor para la huella del PIN (no va en profesores.json: si ese archivo se filtra,
    las huellas no sirven para adivinar los PIN)."""
    ruta = carpeta / "pin_clave.bin"
    try:
        k = ruta.read_bytes()
        if len(k) >= 32:
            return k
    except OSError:
        pass
    k = secrets.token_bytes(32)
    ruta.write_bytes(k)
    return k


def _guardar(ruta: Path, datos):
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(ruta)


def _leer(ruta: Path, defecto):
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except Exception:
        return defecto


def codigo_limpio(c) -> str:
    return re.sub(r"\s+", "", str(c or "")).upper()


# ------------------------------------------------------------ lectura de listas de profesores (CSV / Excel)
PARTICULAS = {"de", "del", "la", "las", "los", "y", "e", "da", "van", "von"}


def _sin_tildes(t: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", str(t or "")) if unicodedata.category(c) != "Mn").lower().strip()


def bonito(nombre: str) -> str:
    """«GÓMEZ RUIZ, ELENA» → «Elena Gómez Ruiz»; respeta lo que ya viene bien escrito."""
    n = " ".join(str(nombre or "").replace("\u00a0", " ").split()).strip(" ;,")
    if "," in n:                                     # «Apellidos, Nombre»
        ap, _, no = n.partition(",")
        n = f"{no.strip()} {ap.strip()}".strip()
    palabras = []
    for k, w in enumerate(n.split()):
        if k and w.lower() in PARTICULAS and (w.isupper() or w.islower()):
            palabras.append(w.lower())
        elif w.isupper() or w.islower():             # «MATA» o «mata» → «Mata»; «MA-Marx» se deja como está
            palabras.append("-".join(x[:1].upper() + x[1:].lower() for x in w.split("-")))
        else:
            palabras.append(w)
    n = " ".join(palabras)
    return n[:80]


def nombres_de_filas(filas) -> tuple:
    """Filas de un CSV/Excel → ([(codigo o None, nombre)], avisos). Reconoce columnas por su título:
    «Nombre», «Apellidos», «Primer/Segundo apellido», «Nombre completo», «Profesor», «Código»…
    Sin títulos: una columna = nombre completo; dos = apellidos y nombre (o código y nombre)."""
    filas = [["" if c is None else " ".join(str(c).split()) for c in f] for f in filas if any(str(c or "").strip() for c in f)]
    if not filas:
        raise ValueError("El archivo está vacío")
    roles = {}
    cab_idx = None
    for i, f in enumerate(filas[:6]):
        r = {}
        for j, c in enumerate(f):
            t = _sin_tildes(c)
            if not t:
                continue
            if t in ("codigo", "cod", "cod.", "codigo profesor", "id") and "codigo" not in r:
                r["codigo"] = j
            elif t in ("pin", "pin firma", "codigo pin", "clave", "pin de firma") and "pin" not in r:
                r["pin"] = j
            elif ("apellidos" in t and "nombre" in t) or t in ("nombre completo", "profesor", "profesora", "docente", "profesorado", "nombre y apellidos"):
                r.setdefault("completo", j)
            elif t in ("primer apellido", "apellido 1", "apellido1", "1er apellido", "apellido") :
                r.setdefault("ap1", j)
            elif t in ("segundo apellido", "apellido 2", "apellido2", "2o apellido", "2º apellido"):
                r.setdefault("ap2", j)
            elif t == "apellidos":
                r.setdefault("apellidos", j)
            elif t == "nombre":
                r.setdefault("nombre", j)
        if "completo" in r or "nombre" in r:
            roles, cab_idx = r, i
            break
    datos = filas[cab_idx + 1:] if cab_idx is not None else filas
    out, avisos = [], []
    val = lambda f, k: f[roles[k]].strip() if k in roles and roles[k] < len(f) else ""
    for f in datos:
        codigo, pin = None, None
        if roles:
            if "completo" in roles:
                nombre = val(f, "completo")
            else:
                apellidos = val(f, "apellidos") or " ".join(x for x in (val(f, "ap1"), val(f, "ap2")) if x)
                nombre = f"{val(f, 'nombre')} {apellidos}".strip()
            codigo = val(f, "codigo") or None
            pin = re.sub(r"\.0$", "", val(f, "pin")) or None      # Excel puede guardar 4821 como 4821.0
        else:
            celdas = [c for c in f if c.strip()]
            if len(celdas) >= 2 and re.fullmatch(r"[0-9A-Za-z]{1,8}", celdas[0]) and re.search(r"\d", celdas[0]):
                codigo, nombre = celdas[0], celdas[1]
            elif len(celdas) >= 2:
                a, b = celdas[0], celdas[1]                 # lo habitual en los listados: apellidos | nombre
                nombre = f"{b} {a}" if len(a.split()) >= len(b.split()) else f"{a} {b}"
            else:
                nombre = celdas[0] if celdas else ""
        nombre = bonito(nombre)
        if len(nombre) < 3 or not re.search(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]", nombre):
            continue
        pin = pin_limpio(pin) or None
        if pin and not RE_PIN.match(pin):
            if pin.isdigit() and len(pin) < 4:
                pin = pin.zfill(4)                            # Excel quita los ceros de delante: 0427 → 427
            else:
                avisos.append(f"PIN no válido para {nombre} (debe tener de 4 a 8 letras o cifras): no se ha cambiado")
                pin = None
        out.append((codigo_limpio(codigo) if codigo else None, nombre, pin))
    if not out:
        avisos.append("No se ha encontrado ningún nombre. Pon en la primera fila los títulos «Nombre» y «Apellidos» (o «Nombre completo»).")
    return out, avisos


DIAS_TEXTO = {"l": "L", "lun": "L", "lunes": "L", "m": "M", "mar": "M", "martes": "M", "x": "X", "mi": "X", "mie": "X",
              "miercoles": "X", "j": "J", "jue": "J", "jueves": "J", "v": "V", "vie": "V", "viernes": "V"}


def dia_de(texto) -> str:
    return DIAS_TEXTO.get(_sin_tildes(texto).strip(" .:"), "")


def franja_de(texto, franjas):
    """«1ª», «1», «1ª hora», «Recreo», «08:15», «08:15-09:10»… → nombre de la franja (o None)."""
    t = _sin_tildes(texto).replace("hora", "").strip(" .:-")
    if not t:
        return None
    for f in franjas:
        if _sin_tildes(f["nombre"]).strip() == t:
            return f["nombre"]
    m = re.search(r"(\d{1,2})[:.h](\d{2})", str(texto))
    if m:
        hm = f"{int(m.group(1)):02d}:{m.group(2)}"
        for f in franjas:
            if f["inicio"] == hm:
                return f["nombre"]
        for f in franjas:
            if f["inicio"] <= hm < f["fin"]:
                return f["nombre"]
    m = re.match(r"^(\d{1,2})\s*(?:a|o|ª|º)?$", t)
    if m:
        for f in franjas:
            if re.match(rf"^{m.group(1)}\D*$", f["nombre"].strip()):
                return f["nombre"]
    return None


def partir_nombres(celda: str) -> list:
    """Separa los nombres de una celda por ; / | o saltos de línea (la coma se mira después)."""
    return [x.strip() for x in re.split(r"[;/|\n]+", str(celda or "")) if x.strip()]


LUGAR_BIBLIOTECA = "Biblioteca"
RE_MARCA_BIB = re.compile(r"\s*[\(\[]\s*(?:bibl?\.?|biblioteca|bib)\s*[\)\]]\s*$|\s*[-–]\s*biblioteca\s*$", re.I)


def marca_biblioteca(texto):
    """«Ana Pérez (Biblioteca)» / «Ana Pérez (B)» / «Ana Pérez - Biblioteca» → ("Ana Pérez", True)."""
    t = str(texto or "")
    m = RE_MARCA_BIB.search(t) or re.search(r"\s*\(\s*b\s*\)\s*$", t, re.I)
    return (t[:m.start()].strip(), True) if m else (t.strip(), False)


def letra_dia(fecha: str) -> str:
    return "LMXJVSD"[date.fromisoformat(fecha).weekday()]


class Parte:
    def __init__(self, carpeta: Path, franjas, al_cambiar=lambda: None):
        self.carpeta = carpeta
        self.dir = carpeta / "partes"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.ruta_prof = carpeta / "profesores.json"
        self.ruta_cuad = carpeta / "cuadrante.json"
        self.franjas = franjas                      # función → lista de franjas actual [{nombre, inicio, fin}]
        self.al_cambiar = al_cambiar
        self.lock = threading.RLock()
        self.profesores = _leer(self.ruta_prof, {})
        self.cuadrante = _leer(self.ruta_cuad, {})
        self.fallos = {}                            # clave → [nº de fallos, bloqueado hasta]
        self._clave = _clave_pin(carpeta)
        self._kid = hashlib.sha256(self._clave).hexdigest()[:8] + ":"   # las huellas hechas con otra clave no valen
        self.ruta_aj = carpeta / "parte_ajustes.json"
        self.ajustes = {**AJUSTES, **_leer(self.ruta_aj, {})}
        self.ajustes["sonido"] = self._sonido(self.ajustes.get("sonido"), self.ajustes)
        self._cache_stats = None                     # (clave, resultado)
        self.rechazos = collections.deque(maxlen=30)  # últimos intentos rechazados en la tablet (para jefatura)

    # ------------------------------------------------------------ ajustes
    @staticmethod
    def _sonido(s, a) -> dict:
        """Sonido de la tablet: pitido, voz con el grupo sin profesor y «extreme» (dice quién ha firmado y no ha ido)."""
        import perfiles
        return perfiles.limpiar_sonido(s, {**perfiles.SONIDO_DEFECTO, "pitido": a.get("sonido_tablet", True) is not False})

    def guardar_ajustes(self, nuevos: dict):
        a = dict(self.ajustes)
        if "inicio_curso" in nuevos:
            v = str(nuevos["inicio_curso"] or "").strip()
            if v and not RE_FECHA.match(v):
                raise ValueError("Fecha de inicio de curso no válida")
            a["inicio_curso"] = v
        for k in ("caras_tablet", "caras_pantalla", "firma_libre", "sonido_tablet", "reparto_auto"):
            if k in nuevos:
                a[k] = bool(nuevos[k])
        if "aviso_minutos" in nuevos:
            try:
                m = int(nuevos["aviso_minutos"])
            except (TypeError, ValueError):
                raise ValueError("Minutos de aviso no válidos")
            if not 0 <= m <= 30:
                raise ValueError("El aviso tiene que ser entre 0 y 30 minutos después de empezar la hora")
            a["aviso_minutos"] = m
        if "sonido_tablet" in nuevos and "sonido" not in nuevos:
            a["sonido"] = {**a.get("sonido", {}), "pitido": bool(nuevos["sonido_tablet"])}
        if "sonido" in nuevos:
            a["sonido"] = self._sonido(nuevos["sonido"], a)
        a["sonido_tablet"] = a["sonido"]["pitido"]          # lo que usaban las versiones anteriores
        with self.lock:
            self.ajustes = a
            _guardar(self.ruta_aj, a)
            self._cache_stats = None
        self.al_cambiar()
        self._repartir_seguro()
        return a

    # ------------------------------------------------------------ diagnóstico de PIN (jefatura)
    def anotar_rechazo(self, ip, codigo, accion, motivo):
        self.rechazos.appendleft({"hora": ahora().strftime("%d/%m %H:%M:%S"), "ip": ip, "accion": accion,
                                  "profesor": self.nombre(codigo_limpio(codigo)) if codigo else "?", "motivo": str(motivo)})

    def bloqueos(self) -> list:
        t = time.time()
        return [{"clave": (self.nombre(k[2:]) if k.startswith("c:") else "tablet " + k[3:]), "min": int((h - t) // 60) + 1}
                for k, (n, h) in self.fallos.items() if h > t]

    def desbloquear(self):
        self.fallos.clear()

    def probar_pin(self, codigo, pin) -> str:
        """Comprueba un PIN sin contar fallos ni bloquear (solo para jefatura)."""
        codigo, pin = codigo_limpio(codigo), pin_limpio(pin)
        p = self.profesores.get(codigo)
        if not p:
            return "Ese profesor no está en la lista."
        if not p.get("pin"):
            return f"{p['nombre']} no tiene PIN: ponle uno (Editar) o vuelve a subir la lista con la columna PIN."
        if not RE_PIN.match(pin):
            return "Escribe un PIN de 4 a 8 letras o cifras para comprobarlo."
        if _pin_ok(pin, p["pin"]):
            b = [x for x in self.bloqueos() if x["clave"] == p["nombre"]]
            return f"✓ El PIN {pin} es el de {p['nombre']}." + (f" Pero está bloqueado {b[0]['min']} min por fallos: pulsa «Quitar bloqueos»." if b else "")
        return f"✗ El PIN {pin} NO es el de {p['nombre']}. Ponle de nuevo el PIN (Editar) o vuelve a subir la lista con la columna PIN."

    def inicio_curso(self) -> str:
        return self.ajustes.get("inicio_curso") or inicio_curso_por_defecto(hoy())

    # ------------------------------------------------------------ profesores
    def nombre(self, codigo):
        p = self.profesores.get(codigo)
        return p["nombre"] if p else codigo

    # --- PIN: hash lento (PBKDF2) para comprobarlo + huella rápida (HMAC con la clave del servidor) para
    #     encontrar al profesor solo con su PIN (tablet de huelga) y para que no haya dos PIN iguales.
    def _huella(self, pin: str) -> str:
        return self._kid + hmac.new(self._clave, pin_limpio(pin).encode(), hashlib.sha256).hexdigest()[:32]

    def _con_huella(self, p: dict) -> bool:
        """Tiene huella válida (hecha con la clave de este servidor). Si se copió profesores.json de otro
        ordenador sin pin_clave.bin, las huellas viejas se ignoran y se rehacen al usar el PIN."""
        return str(p.get("pid") or "").startswith(self._kid)

    def _poner_pin(self, datos: dict, pin: str):
        datos["pin"], datos["pid"] = _hash_pin(str(pin)), self._huella(pin)

    def dueno_pin(self, pin, excepto=None):
        """Código del profesor que ya tiene ese PIN (solo entre los que tienen huella), o None."""
        h = self._huella(pin)
        return next((c for c, p in self.profesores.items() if c != excepto and p.get("pid") == h), None)

    def lista_profesores(self):
        sus = self.sustituciones()
        def fila(c, p):
            f = {"codigo": c, "nombre": p["nombre"], "tiene_pin": bool(p.get("pin")), "correo": p.get("correo", "")}
            s = p.get("sustituye")
            if s and s.get("titular") in self.profesores:
                f["sustituye"] = {**s, "titular_nombre": self.nombre(s["titular"]),
                                  "vigente": sus.get(s["titular"]) == c,
                                  "estado": "vigente" if sus.get(s["titular"]) == c else ("pasada" if s.get("hasta") and s["hasta"] < hoy() else "futura")}
            if c in sus:
                f["sustituido_por"] = {"codigo": sus[c], "nombre": self.nombre(sus[c])}
            return f
        return sorted((fila(c, p) for c, p in self.profesores.items()), key=lambda x: x["nombre"].lower())

    def guardar_profesor(self, codigo, nombre, pin=None, codigo_anterior=None, correo=None):
        codigo, nombre = codigo_limpio(codigo), " ".join(str(nombre or "").split())[:80]
        if correo is not None:
            correo = str(correo).strip().lower()[:120]
            if correo and not RE_CORREO_PROF.match(correo):
                raise ValueError("El correo no es válido (por ejemplo nombre.apellido@educa.madrid.org)")
        if not codigo:                                   # sin código: el de antes al editar, o uno nuevo
            codigo = codigo_limpio(codigo_anterior) if codigo_anterior else self.codigo_libre()
        if not RE_CODIGO.match(codigo):
            raise ValueError("El código del profesor solo puede tener letras y números (por ejemplo 206A)")
        if not nombre:
            raise ValueError("Falta el nombre del profesor")
        with self.lock:
            anterior = codigo_limpio(codigo_anterior) if codigo_anterior else codigo
            if anterior != codigo and codigo in self.profesores:
                raise ValueError(f"Ya existe un profesor con el código {codigo}")
            if pin:                                    # se comprueba ANTES de tocar la lista
                pin = pin_limpio(pin)
                if not RE_PIN.match(pin):
                    raise ValueError("El PIN debe tener de 4 a 8 letras o cifras (sin espacios ni tildes)")
                otro = self.dueno_pin(pin, excepto=anterior)
                if otro:
                    raise ValueError(f"Ese PIN ya lo tiene {self.nombre(otro)}: cada profesor necesita un PIN distinto. Elige otro")
            datos = self.profesores.pop(anterior, {}) if anterior in self.profesores else {}
            datos["nombre"] = nombre
            if correo is not None:
                if correo:
                    datos["correo"] = correo
                else:
                    datos.pop("correo", None)
            if pin:
                self._poner_pin(datos, pin)
            self.profesores[codigo] = datos
            if anterior != codigo:                    # se renombra también en el cuadrante
                for d in DIAS:
                    for fr, lista in (self.cuadrante.get(d) or {}).items():
                        self.cuadrante[d][fr] = [codigo if c == anterior else c for c in lista]
                for porfr in (self.cuadrante.get("lugar") or {}).values():
                    for lug in porfr.values():
                        if anterior in lug:
                            lug[codigo] = lug.pop(anterior)
                _guardar(self.ruta_cuad, self.cuadrante)
                for p in self.profesores.values():   # y en las sustituciones
                    if (p.get("sustituye") or {}).get("titular") == anterior:
                        p["sustituye"]["titular"] = codigo
            _guardar(self.ruta_prof, self.profesores)

    # --- sustituciones: el sustituto hereda el horario y las guardias del titular entre dos fechas
    def sustituciones(self, fecha=None) -> dict:
        """{titular: sustituto} de las sustituciones vigentes ese día."""
        fecha = fecha or hoy()
        out = {}
        for c, p in self.profesores.items():
            s = p.get("sustituye") or {}
            t = s.get("titular")
            if t and t in self.profesores and t != c and s.get("desde", "") <= fecha and (not s.get("hasta") or fecha <= s["hasta"]):
                out[t] = c
        return out

    def titular_de(self, codigo, fecha=None):
        """A quién sustituye ese día (o None)."""
        return next((t for t, c in self.sustituciones(fecha).items() if c == codigo), None)

    def sustituto_de(self, codigo, fecha=None):
        """Quién le sustituye ese día (o None)."""
        return self.sustituciones(fecha).get(codigo)

    def poner_sustituto(self, titular, sustituto=None, nombre="", pin=None, codigo_nuevo="", desde="", hasta=""):
        """Pone un sustituto a «titular». El sustituto es un profesor de la lista (o se crea con su nombre, su código si lo
        tiene y su propia clave). Devuelve el código del sustituto."""
        titular = codigo_limpio(titular)
        if titular not in self.profesores:
            raise ValueError("Elige al profesor al que se sustituye")
        desde = desde or hoy()
        if not RE_FECHA.match(desde) or (hasta and not RE_FECHA.match(hasta)):
            raise ValueError("Revisa las fechas de la sustitución")
        if hasta and hasta < desde:
            raise ValueError("La fecha de fin no puede ser anterior a la de inicio")
        sustituto = codigo_limpio(sustituto) if sustituto else ""
        if not sustituto:                                   # sustituto nuevo
            if not " ".join(str(nombre or "").split()):
                raise ValueError("Escribe el nombre del sustituto o elígelo de la lista")
            sustituto = codigo_limpio(codigo_nuevo) or self.codigo_libre()
            if sustituto in self.profesores:
                raise ValueError(f"Ya existe un profesor con el código {sustituto}")
            self.guardar_profesor(sustituto, nombre, pin or None)
        elif sustituto not in self.profesores:
            raise ValueError("Ese sustituto no está en la lista de profesores")
        elif pin:
            self.guardar_profesor(sustituto, self.profesores[sustituto]["nombre"], pin)
        if sustituto == titular:
            raise ValueError("Un profesor no puede sustituirse a sí mismo")
        with self.lock:
            for c, p in self.profesores.items():           # dos sustitutos del mismo titular a la vez, no
                s = p.get("sustituye") or {}
                if c != sustituto and s.get("titular") == titular and \
                        (not s.get("hasta") or s["hasta"] >= desde) and (not hasta or s.get("desde", "") <= hasta):
                    raise ValueError(f"{self.nombre(titular)} ya tiene de sustituto a {self.nombre(c)} en esas fechas. "
                                     "Termina antes esa sustitución")
            if self.profesores[titular].get("sustituye"):
                raise ValueError(f"{self.nombre(titular)} es a su vez sustituto de otro profesor")
            self.profesores[sustituto]["sustituye"] = {"titular": titular, "desde": desde, "hasta": hasta or ""}
            _guardar(self.ruta_prof, self.profesores)
        self.al_cambiar()
        self._repartir_seguro()
        return sustituto

    def quitar_sustituto(self, sustituto, terminar=True):
        """Termina la sustitución: con «terminar», hasta ayer (el historial se queda); si no había empezado, se borra."""
        sustituto = codigo_limpio(sustituto)
        with self.lock:
            p = self.profesores.get(sustituto) or {}
            s = p.get("sustituye")
            if not s:
                raise ValueError("Ese profesor no está sustituyendo a nadie")
            ayer = (date.fromisoformat(hoy()) - timedelta(days=1)).isoformat()
            if terminar and s.get("desde", "") <= ayer:
                s["hasta"] = ayer if not s.get("hasta") or s["hasta"] > ayer else s["hasta"]
                s["terminada"] = True
            else:
                p.pop("sustituye", None)
            _guardar(self.ruta_prof, self.profesores)
        self.al_cambiar()

    def pin_es_codigo(self, codigos=None) -> dict:
        """Pone a cada profesor su propio código como clave (017A, 0173…). Se salta los códigos que no valen como clave
        o que ya son la clave de otro."""
        puestos, saltados = 0, []
        with self.lock:
            for c, p in self.profesores.items():
                if codigos and c not in codigos:
                    continue
                if not RE_PIN.match(c):
                    saltados.append(f"{p['nombre']} (código {c}: tiene que tener de 4 a 8 letras o cifras)")
                    continue
                otro = self.dueno_pin(c, excepto=c)
                if otro:
                    saltados.append(f"{p['nombre']} (su código es la clave de {self.nombre(otro)})")
                    continue
                self._poner_pin(p, c)
                puestos += 1
            _guardar(self.ruta_prof, self.profesores)
        return {"puestos": puestos, "saltados": saltados}

    def borrar_profesor(self, codigo):
        with self.lock:
            self.profesores.pop(codigo_limpio(codigo), None)
            _guardar(self.ruta_prof, self.profesores)

    def nuevos_pins(self, codigos=None, solo_sin_pin=False) -> dict:
        """Genera PIN aleatorios de 4 cifras. Se devuelven una sola vez (no se guardan en claro)."""
        out = {}
        with self.lock:
            cambian = [c for c, p in self.profesores.items()
                       if not (codigos and c not in codigos) and not (solo_sin_pin and p.get("pin"))]
            usadas = {p["pid"] for c, p in self.profesores.items() if self._con_huella(p) and c not in cambian}
            for c in cambian:
                p = self.profesores[c]
                for _ in range(1000):                    # nunca dos profesores con el mismo PIN
                    pin = f"{secrets.randbelow(10000):04d}"
                    if self._huella(pin) not in usadas:
                        break
                self._poner_pin(p, pin)
                usadas.add(p["pid"])
                out[c] = {"nombre": p["nombre"], "pin": pin}
            _guardar(self.ruta_prof, self.profesores)
        return out

    def codigo_libre(self) -> str:
        n = 1
        while f"P{n:03d}" in self.profesores:
            n += 1
        return f"P{n:03d}"

    def poner_correos(self, texto: str) -> dict:
        """Líneas «nombre o código ; correo» (también con coma o tabulador, o «correo ; nombre»). Para los avisos por Teams o correo."""
        por_nombre, por_palabras = {}, {}
        palabras = lambda t: " ".join(sorted(re.findall(r"\w+", _sin_tildes(t))))
        for c, p in self.profesores.items():
            n = _sin_tildes(p["nombre"])
            por_nombre[n] = c
            por_palabras[palabras(p["nombre"])] = c                         # mismo nombre en otro orden o en columnas
            if "," in p["nombre"]:                                          # «Apellidos, Nombre»
                a, _, b = p["nombre"].partition(",")
                por_nombre[_sin_tildes(b + " " + a)] = c
        puestos, no, sin = 0, [], 0
        with self.lock:
            for linea in str(texto).splitlines():
                mc = re.search(r"[^\s,;<>]+@[^\s,;<>]+\.[^\s,;<>]+", linea)
                correo = mc.group(0).lower() if mc else ""
                quien = re.sub(r"\s+", " ", (linea[:mc.start()] + " " + linea[mc.end():]) if mc else linea).strip(" \t;,<>")
                if not linea.strip():
                    continue
                if not correo:                     # cabecera de la tabla o profesor sin correo
                    sin += 1
                    continue
                if not quien:
                    no.append(linea.strip()[:80])
                    continue
                c = codigo_limpio(quien) if codigo_limpio(quien) in self.profesores else None
                if not c:
                    q = _sin_tildes(quien)
                    if "," in quien:
                        a, _, b = quien.partition(",")
                        q2 = _sin_tildes(b + " " + a)
                        c = por_nombre.get(q) or por_nombre.get(q2)
                    else:
                        c = por_nombre.get(q)
                    c = c or por_palabras.get(palabras(quien))
                if not c:
                    no.append(quien[:80])
                    continue
                self.profesores[c]["correo"] = correo
                puestos += 1
            if puestos:
                _guardar(self.ruta_prof, self.profesores)
        return {"puestos": puestos, "no_encontrados": no[:50], "lineas_sin_correo": sin,
                "con_correo": sum(1 for p in self.profesores.values() if p.get("correo"))}

    def cuantos_con_correo(self) -> tuple:
        return sum(1 for p in self.profesores.values() if p.get("correo")), len(self.profesores)

    def correos_de_archivo(self, contenido: bytes, nombre: str) -> dict:
        """CSV o Excel con el nombre (o código) y el correo de cada profesor, en las columnas que sean."""
        import guardias
        lineas = []
        for fila in guardias.leer_filas(contenido, nombre):
            celdas = [" ".join(str(x).split()) for x in fila if x is not None and str(x).strip()]
            correo = next((x for x in celdas if RE_CORREO_PROF.match(x.strip())), "")
            codigo = next((codigo_limpio(x) for x in celdas if codigo_limpio(x) in self.profesores), "")
            resto = " ".join(x for x in celdas if x != correo and not RE_CORREO_PROF.match(x))
            if correo:
                lineas.append(f"{codigo or resto}; {correo}")
            elif celdas:
                lineas.append(" ".join(celdas))
        return self.poner_correos("\n".join(lineas))

    def correo_de(self, codigo) -> str:
        return (self.profesores.get(codigo) or {}).get("correo", "")

    def avisos_personales(self, minutos_firma=5, sin_firmar=True, grupo_solo=True) -> list:
        """Avisos privados al profesorado de guardia de la hora en curso que aún no se han enviado:
        - sin_firmar: lleva «minutos_firma» de su guardia y no ha firmado (ni está ausente).
        - grupo_solo: un grupo sigue sin profesor pasados los minutos de aviso → a quien ha firmado y está libre;
          si nadie de esa hora ha firmado y está libre, a todos los de guardia que no estén con un grupo.
        Cada aviso lleva su «clave» para no repetirlo (se guardan en el parte del día)."""
        fecha = hoy()
        if not self._ruta(fecha).exists():
            return []
        d = self.dia(fecha)
        hechos = set(d.get("avisos_personales", []))
        m = ahora().hour * 60 + ahora().minute
        out = []
        for f in self.franjas():
            fr = f["nombre"]
            if not (_min(f["inicio"]) <= m < _min(f["fin"])):
                continue
            firmas = d["firmas"].get(fr, {})
            ocupados = {h["cubre"] for h in d["huecos"] if h["franja"] == fr and h["cubre"]}
            de_guardia = [c for c in d["guardias"].get(fr, []) if not self.ausente_en(d, c, fr)]
            if sin_firmar and m >= _min(f["inicio"]) + int(minutos_firma):
                for c in de_guardia:
                    k = f"sf|{fr}|{c}"
                    if c not in firmas and c not in ocupados and k not in hechos:
                        out.append({"tipo": "sin_firmar", "claves": [k], "codigo": c, "nombre": self.nombre(c), "correo": self.correo_de(c),
                                    "franja": fr, "inicio": f["inicio"], "fin": f["fin"],
                                    "lugar": self.lugar_cuadrante(letra_dia(fecha), fr, c, fecha)})
            if grupo_solo and self._alerta(fecha, f):
                solos = [h for h in d["huecos"] if h["franja"] == fr and not h["cubre"]]
                if not solos:
                    continue
                libres = [c for c in de_guardia if c in firmas and c not in ocupados]
                destino = libres or [c for c in de_guardia if c not in ocupados]
                for c in destino:
                    nuevos = [h for h in solos if f"gs|{fr}|{c}|{h['id']}" not in hechos]
                    if nuevos:
                        out.append({"tipo": "grupo_solo", "claves": [f"gs|{fr}|{c}|{h['id']}" for h in nuevos], "codigo": c,
                                    "nombre": self.nombre(c), "correo": self.correo_de(c), "firmado": c in firmas,
                                    "franja": fr, "inicio": f["inicio"], "fin": f["fin"],
                                    "grupos": [{"grupo": h["grupo"], "aula": h["aula"], "falta": self.nombre(h["ausente"])} for h in nuevos]})
        return out

    def marcar_personales(self, claves):
        fecha = hoy()
        with self.lock:
            d = self.dia(fecha)
            d["avisos_personales"] = sorted(set(d.get("avisos_personales", [])) | set(claves))
            _guardar(self._ruta(fecha), d)

    def importar_profesores(self, texto: str) -> int:
        """Líneas «Iván Mata» (se le pone un código solo), «206A; Iván Mata», «206A - Iván Mata» o «206A,Iván Mata»."""
        n = 0
        existentes = {" ".join(p["nombre"].lower().split()) for p in self.profesores.values()}
        for linea in texto.splitlines():
            linea = linea.strip()
            if not linea or linea.lower() in ("nombre", "profesor", "profesores"):
                continue
            m = re.match(r"^([0-9A-Za-z]{1,8})\s*[;,\t\-–]\s*(.+?)$", linea)
            if m and re.search(r"\d", m.group(1)) and m.group(1).lower() not in ("codigo", "código"):
                codigo, nombre = m.group(1), m.group(2)
            else:
                nombre = re.sub(r"^[;,\t]+|[;,\t]+$", "", linea)
                if " ".join(nombre.lower().split()) in existentes:
                    continue                          # ya está: no se duplica
                codigo = self.codigo_libre()
            self.guardar_profesor(codigo, nombre)
            existentes.add(" ".join(nombre.lower().split()))
            n += 1
        return n

    def importar_archivo(self, contenido: bytes, nombre_archivo: str) -> dict:
        """Añade los profesores que falten. Si el archivo trae columna PIN, se pone ese PIN (también a los que ya
        estaban). El archivo no se guarda: el PIN queda solo cifrado."""
        from guardias import leer_filas
        lista, avisos = nombres_de_filas(leer_filas(contenido, nombre_archivo))
        por_nombre = {_sin_tildes(p["nombre"]): c for c, p in self.profesores.items()}
        nuevos, repetidos, con_pin = [], 0, 0
        with self.lock:
            for codigo, nombre, pin in lista:
                existente = codigo if codigo and codigo in self.profesores else por_nombre.get(_sin_tildes(nombre))
                if existente:
                    repetidos += 1
                    if pin:
                        self._poner_pin(self.profesores[existente], pin)
                        con_pin += 1
                    continue
                if codigo and not RE_CODIGO.match(codigo):
                    codigo = None
                codigo = codigo or self.codigo_libre()
                if pin and self.dueno_pin(pin):
                    self.guardar_profesor(codigo, nombre)      # se añade sin PIN; se avisa abajo
                    self._poner_pin(self.profesores[codigo], pin)
                else:
                    self.guardar_profesor(codigo, nombre, pin)
                por_nombre[_sin_tildes(nombre)] = codigo
                nuevos.append(nombre)
                con_pin += bool(pin)
            _guardar(self.ruta_prof, self.profesores)
        for grupo in self.pins_repetidos():
            avisos.append("Tienen el mismo PIN: " + ", ".join(grupo) +
                          ". En la tablet de huelga se entra solo con el PIN, así que dales uno distinto (Nuevo PIN).")
        return {"nuevos": nuevos, "repetidos": repetidos, "con_pin": con_pin, "avisos": avisos}

    def importar_de_pdf(self, lista: list) -> dict:
        """lista = [{codigo, nombre}] sacada del PDF de Peñalara. Añade a los que falten con su código como PIN.
        A los que ya estaban no se les toca nada (ni el nombre ni el PIN, que puede que ya hayan cambiado)."""
        por_nombre = {_sin_tildes(p["nombre"]): c for c, p in self.profesores.items()}
        nuevos, ya, sin_pin = [], 0, []
        en_pdf = set()
        with self.lock:
            for x in lista:
                codigo, nombre = codigo_limpio(x.get("codigo")), " ".join(str(x.get("nombre") or "").split())
                if not nombre:
                    continue
                existente = codigo if codigo in self.profesores else por_nombre.get(_sin_tildes(nombre))
                if existente:
                    en_pdf.add(existente)
                    ya += 1
                    continue
                if not codigo or not RE_CODIGO.match(codigo):
                    codigo = self.codigo_libre()
                pin = codigo if RE_PIN.match(codigo) and not self.dueno_pin(codigo) else None
                self.guardar_profesor(codigo, nombre, pin)
                if not pin:
                    sin_pin.append(f"{nombre} ({codigo})")
                por_nombre[_sin_tildes(nombre)] = codigo
                en_pdf.add(codigo)
                nuevos.append(nombre)
            _guardar(self.ruta_prof, self.profesores)
        fuera = sorted(p["nombre"] for c, p in self.profesores.items() if c not in en_pdf and not p.get("sustituye"))
        return {"nuevos": nuevos, "ya_estaban": ya, "sin_pin": sin_pin, "no_estan_en_pdf": fuera}

    def pins_repetidos(self) -> list:
        """Grupos de profesores que comparten PIN (solo se puede saber entre los que tienen huella)."""
        grupos = {}
        for c, p in self.profesores.items():
            if self._con_huella(p):
                grupos.setdefault(p["pid"], []).append(p["nombre"])
        return [sorted(g) for g in grupos.values() if len(g) > 1]

    def sin_huella(self) -> int:
        return sum(1 for p in self.profesores.values() if p.get("pin") and not self._con_huella(p))

    def buscar_profesor(self, texto: str):
        """Código del profesor por su código, su nombre («Carlos García López») o «García López, Carlos»."""
        t = str(texto or "").strip()
        if codigo_limpio(t) in self.profesores:
            return codigo_limpio(t)
        for cand in (bonito(t), t):
            clave = _sin_tildes(cand)
            for c, p in self.profesores.items():
                if _sin_tildes(p["nombre"]) == clave:
                    return c
        return None

    def importar_cuadrante(self, contenido: bytes, nombre_archivo: str) -> dict:
        """Carga el cuadrante semanal desde CSV/Excel y SUSTITUYE al anterior. Dos formatos:
        - tabla: una fila por hora y una columna por día (Lunes…Viernes); en cada celda, los profesores de guardia.
        - lista: columnas «Día», «Hora» y «Profesor» (o «Código»), una fila por guardia."""
        from guardias import leer_filas
        filas = [["" if c is None else str(c).strip() for c in f] for f in leer_filas(contenido, nombre_archivo)]
        filas = [f for f in filas if any(f)]
        franjas = self.franjas()
        nuevo, desconocidos, avisos, n = {d: {} for d in DIAS}, [], [], 0
        lugares = {}

        def poner(dia, fr, texto):
            nonlocal n
            nombres = []
            for t in partir_nombres(texto):         # «García López, Carlos» es un nombre; «Carlos García, Ana Gil», dos
                nombres.extend([t] if "," not in t or self.buscar_profesor(t) else [x.strip() for x in t.split(",") if x.strip()])
            for nombre in nombres:
                nombre, bib = marca_biblioteca(nombre)
                c = self.buscar_profesor(nombre)
                if c and bib:
                    lugares.setdefault(dia, {}).setdefault(fr, {})[c] = LUGAR_BIBLIOTECA
                if not c:
                    if nombre not in desconocidos:
                        desconocidos.append(nombre)
                    continue
                lista = nuevo[dia].setdefault(fr, [])
                if c not in lista:
                    lista.append(c)
                    n += 1

        cab = None
        for i, f in enumerate(filas[:6]):
            if sum(1 for c in f if dia_de(c)) >= 3:
                cab = ("tabla", i)
                break
            ts = [_sin_tildes(c) for c in f]
            if any(t in ("dia", "día") for t in ts) and any(t in ("profesor", "profesora", "nombre", "nombre completo", "codigo",
                                                                    "profesor de guardia", "docente", "apellidos") for t in ts):
                cab = ("lista", i)
                break
        if not cab:
            raise ValueError("No se reconoce el cuadrante: pon en la primera fila «Hora; Lunes; Martes; Miércoles; Jueves; Viernes» "
                             "(o las columnas «Día; Hora; Profesor»). Puedes descargar la plantilla.")
        tipo, i = cab
        if tipo == "tabla":
            columnas = {j: dia_de(c) for j, c in enumerate(filas[i]) if dia_de(c)}
            col_hora = next((j for j in range(len(filas[i])) if j not in columnas), 0)
            for f in filas[i + 1:]:
                fr = franja_de(f[col_hora] if col_hora < len(f) else "", franjas)
                if not fr:
                    if any(f):
                        avisos.append(f"Hora no reconocida: «{f[col_hora] if col_hora < len(f) else ''}» (revisa las horas en la pestaña Guardias)")
                    continue
                for j, d in columnas.items():
                    if j < len(f) and f[j]:
                        poner(d, fr, f[j])
        else:
            ts = [_sin_tildes(c) for c in filas[i]]
            cd = next(j for j, t in enumerate(ts) if t in ("dia", "día"))
            ch = next((j for j, t in enumerate(ts) if t.startswith("hora") or t == "franja"), None)
            cp = next((j for j, t in enumerate(ts) if t in ("profesor", "profesora", "nombre completo", "profesor de guardia", "docente")), None)
            cn = next((j for j, t in enumerate(ts) if t == "nombre"), None)
            ca = next((j for j, t in enumerate(ts) if t == "apellidos"), None)
            cc = next((j for j, t in enumerate(ts) if t in ("codigo", "cod")), None)
            if cp is None and cc is None and cn is None:
                raise ValueError("Falta la columna «Profesor» (o «Nombre» y «Apellidos», o «Código»)")
            if ch is None:
                avisos.append("El archivo no tiene columna «Hora»: cada profesor queda de guardia TODAS las horas de su día. "
                              "Si las guardias son por horas, añade una columna «Hora» (1ª, 2ª, Recreo…).")
            celda = lambda f, j: f[j].strip() if j is not None and j < len(f) else ""
            for f in filas[i + 1:]:
                d = dia_de(celda(f, cd))
                if ch is None:
                    horas = [x["nombre"] for x in franjas] if d else []
                else:
                    fr = franja_de(celda(f, ch), franjas)
                    horas = [fr] if fr else []
                if not d or not horas:
                    avisos.append("Fila sin día u hora reconocibles: " + " · ".join(x for x in f if x)[:80])
                    continue
                quien = celda(f, cc) if celda(f, cc) and self.buscar_profesor(celda(f, cc)) else \
                    celda(f, cp) or f"{celda(f, cn)} {celda(f, ca)}".strip()
                for fr in horas:
                    poner(d, fr, quien)
        if not n:
            raise ValueError("No se ha podido asignar ninguna guardia: ¿los nombres coinciden con la lista de profesores?")
        nuevo = {d: v for d, v in nuevo.items() if v}
        if lugares:
            nuevo["lugar"] = lugares
        with self.lock:
            self.cuadrante = nuevo
            _guardar(self.ruta_cuad, nuevo)
        self.al_cambiar()
        return {"guardias": n, "desconocidos": desconocidos, "avisos": avisos[:20], "cuadrante": nuevo}

    def plantilla_cuadrante_csv(self) -> bytes:
        """Tabla horas × días con el cuadrante actual (por nombres), lista para rellenar en Excel."""
        b = io.StringIO()
        w = csv.writer(b, delimiter=";")
        w.writerow(["Hora"] + [NOMBRE_DIA[d] for d in DIAS])
        for f in self.franjas():
            w.writerow([f"{f['nombre']} ({f['inicio']}-{f['fin']})"] +
                       ["; ".join(self.nombre(c) + (" (Biblioteca)" if self.lugar_cuadrante(d, f["nombre"], c) else "")
                                  for c in (self.cuadrante.get(d) or {}).get(f["nombre"], [])) for d in DIAS])
        return b.getvalue().encode("utf-8-sig")

    # ------------------------------------------------------------ cuadrante semanal
    def guardar_cuadrante(self, cuad: dict) -> list:
        """{"L": {"1ª": ["206A", "1054"], …}, …}. Devuelve los códigos que no son de ningún profesor."""
        nombres = {f["nombre"] for f in self.franjas()}
        limpio, desconocidos = {}, set()
        for dia in DIAS:
            limpio[dia] = {}
            for fr, lista in (cuad.get(dia) or {}).items():
                if fr not in nombres:
                    continue
                if isinstance(lista, str):
                    lista = re.split(r"[\s,;]+", lista)
                cods = []
                for c in lista:
                    c = codigo_limpio(c)
                    if not c:
                        continue
                    if not RE_CODIGO.match(c):
                        raise ValueError(f"Código no válido en {NOMBRE_DIA[dia]} {fr}: {c}")
                    if c not in self.profesores:
                        desconocidos.add(c)
                    if c not in cods:
                        cods.append(c)
                if cods:
                    limpio[dia][fr] = cods
        lug_in, lug = cuad.get("lugar") or {}, {}
        for dia, porfr in (lug_in.items() if isinstance(lug_in, dict) else []):
            for fr, porcod in (porfr.items() if isinstance(porfr, dict) else []):
                for c, v in (porcod.items() if isinstance(porcod, dict) else []):
                    c = codigo_limpio(c)
                    if v and c in (limpio.get(dia) or {}).get(fr, []):
                        lug.setdefault(dia, {}).setdefault(fr, {})[c] = LUGAR_BIBLIOTECA
        if lug:
            limpio["lugar"] = lug
        with self.lock:
            self.cuadrante = limpio
            _guardar(self.ruta_cuad, limpio)
        self.al_cambiar()
        return sorted(desconocidos)

    def lugar_cuadrante(self, dia, fr, codigo, fecha=None) -> str:
        """«Biblioteca» si esa guardia del cuadrante es de biblioteca; "" si es de aula (lo normal)."""
        lug = ((self.cuadrante.get("lugar") or {}).get(dia) or {}).get(fr, {})
        if codigo not in lug and fecha:
            codigo = self.titular_de(codigo, fecha) or codigo
        return lug.get(codigo, "")

    def hay_cuadrante(self) -> bool:
        return any(self.cuadrante.get(d) for d in DIAS)

    # ------------------------------------------------------------ parte del día
    def _ruta(self, fecha):
        if not RE_FECHA.match(fecha or ""):
            raise ValueError("Fecha no válida")
        return self.dir / f"{fecha}.json"

    def dia(self, fecha: str) -> dict:
        """El parte de ese día. Los profesores de guardia salen siempre del cuadrante ACTUAL (más quien
        haya firmado como sustituto), salvo en las horas que jefatura haya cambiado a mano para ese día."""
        ruta = self._ruta(fecha)
        d = _leer(ruta, None)
        sus = self.sustituciones(fecha)               # el sustituto hace las guardias del titular
        base = {}
        for fr, lista in (self.cuadrante.get(letra_dia(fecha)) or {}).items():
            base[fr] = []
            for c in lista:
                c = sus.get(c, c)
                if c not in base[fr]:
                    base[fr].append(c)
        if d is None:
            return {"fecha": fecha, "guardias": base, "manual": [], "firmas": {}, "jefatura": [], "ausentes": [], "huecos": [], "registro": []}
        d.setdefault("jefatura", [])
        if fecha < hoy():
            return d                                  # día pasado: queda tal cual se guardó (historial)
        manual = set(d.setdefault("manual", []))
        for fr in set(base) | set(d.get("guardias", {})):
            if fr in manual:
                continue
            firmantes = [c for c in d.get("firmas", {}).get(fr, {}) if c not in base.get(fr, [])]
            d.setdefault("guardias", {})[fr] = base.get(fr, []) + firmantes
            if not d["guardias"][fr]:
                del d["guardias"][fr]
        return d

    def _modificar(self, fecha, cambio, texto_registro):
        with self.lock:
            d = self.dia(fecha)
            resultado = cambio(d)
            if callable(texto_registro):
                texto_registro = texto_registro(resultado)
            d["registro"].append([ahora().strftime("%H:%M:%S"), texto_registro])
            _guardar(self._ruta(fecha), d)
            self._cache_stats = None
        self.al_cambiar()
        return resultado

    # --- jefatura
    def anadir_ausencia(self, fecha, codigo, nota, filas, autor):
        codigo = codigo_limpio(codigo)
        if not RE_CODIGO.match(codigo):
            raise ValueError("Elige el profesor ausente")
        nombres = {f["nombre"] for f in self.franjas()}
        nota = str(nota or "").strip()[:80]
        huecos, horas = [], []
        for f in filas or []:
            fr = f.get("franja")
            if fr not in nombres:
                continue
            horas.append(fr)
            if not any(str(f.get(k) or "").strip() for k in ("grupo", "aula", "tarea")):
                continue                              # hora marcada sin grupo: solo cuenta como ausencia (su guardia, etc.)
            huecos.append({"id": secrets.token_hex(4), "franja": fr, "ausente": codigo,
                           "grupo": str(f.get("grupo") or "").strip()[:30], "aula": str(f.get("aula") or "").strip()[:30],
                           "tarea": str(f.get("tarea") or "").strip()[:120], "cubre": None, "hora": None})

        def cambio(d):
            previo = next((a for a in d["ausentes"] if a["codigo"] == codigo), None)
            if not previo:
                d["ausentes"].append({"codigo": codigo, "nota": nota, "franjas": horas})   # sin horas = todo el día
            else:
                previo.pop("huelga", None)            # jefatura la apunta a mano: deja de ser «de huelga automática»
                if nota:
                    previo["nota"] = nota
                antes = previo.get("franjas")
                if antes and horas:                   # se suman las horas; si alguna es «todo el día», queda todo el día
                    previo["franjas"] = antes + [h for h in horas if h not in antes]
                else:
                    previo["franjas"] = []
            d["huecos"].extend(huecos)
        r = self._modificar(fecha, cambio, f"{autor}: ausencia de {self.nombre(codigo)} ({len(huecos)} grupos)")
        self._repartir_seguro()
        return r

    # --- huelga: ausencias automáticas hora a hora (las pone y las quita huelgas.py)
    def marcar_huelga(self, fecha, codigo, franja, clases, autor="Huelga (automático)") -> bool:
        """Apunta a «codigo» ausente en esa hora por huelga, con sus grupos. No toca a quien ya está ausente por otra causa."""
        hecho = {"ok": False}

        def cambio(d):
            a = next((a for a in d["ausentes"] if a["codigo"] == codigo), None)
            if a and (not a.get("huelga") or not a.get("franjas")):
                return                                   # ya estaba ausente por otra causa (baja, permiso…) o todo el día
            if not a:
                a = {"codigo": codigo, "nota": "Huelga (sin firma)", "franjas": [], "huelga": True}
                d["ausentes"].append(a)
            if franja not in a["franjas"]:
                a["franjas"].append(franja)
            ya = {(h["franja"], h["grupo"]) for h in d["huecos"] if h["ausente"] == codigo}
            for c in clases:
                if (franja, c.get("grupo", "")) in ya:
                    continue
                d["huecos"].append({"id": secrets.token_hex(4), "franja": franja, "ausente": codigo,
                                    "grupo": str(c.get("grupo") or "")[:30], "aula": str(c.get("aula") or "")[:30],
                                    "tarea": "", "cubre": None, "hora": None, "huelga": True})
            hecho["ok"] = True
        self._modificar(fecha, cambio, f"{autor}: {self.nombre(codigo)} no ha firmado la huelga: ausente en {franja}")
        self._repartir_seguro()
        return hecho["ok"]

    def quitar_huelga(self, fecha, codigo, franja, autor="Huelga (automático)") -> bool:
        """Ha firmado que no secunda la huelga: se quita su ausencia de esa hora (si nadie de guardia ha ido ya a su grupo)."""
        hecho = {"ok": False}

        def cambio(d):
            a = next((a for a in d["ausentes"] if a["codigo"] == codigo and a.get("huelga")), None)
            if not a or franja not in a.get("franjas", []):
                return
            huecos = [h for h in d["huecos"] if h["ausente"] == codigo and h["franja"] == franja]
            if any(h.get("cubre") for h in huecos):
                return                                   # ya hay alguien de guardia con su grupo: se deja
            d["huecos"] = [h for h in d["huecos"] if h not in huecos]
            a["franjas"].remove(franja)
            if not a["franjas"]:
                d["ausentes"].remove(a)
            hecho["ok"] = True
        self._modificar(fecha, cambio, f"{autor}: {self.nombre(codigo)} ha firmado: ya no está ausente en {franja}")
        return hecho["ok"]

    def borrar_ausente(self, fecha, codigo, autor):
        codigo = codigo_limpio(codigo)

        def cambio(d):
            d["ausentes"] = [a for a in d["ausentes"] if a["codigo"] != codigo]
            d["huecos"] = [h for h in d["huecos"] if h["ausente"] != codigo]
        return self._modificar(fecha, cambio, f"{autor}: quita la ausencia de {self.nombre(codigo)}")

    def editar_hueco(self, fecha, hid, datos, autor):
        def cambio(d):
            h = next((h for h in d["huecos"] if h["id"] == hid), None)
            if not h:
                raise ValueError("Ese grupo ya no está en el parte")
            if datos.get("borrar"):
                d["huecos"].remove(h)
                return
            for k in ("grupo", "aula", "tarea"):
                if k in datos:
                    h[k] = str(datos[k] or "").strip()[:120 if k == "tarea" else 30]
            if "cubre" in datos:
                c = codigo_limpio(datos["cubre"])
                if c and c == h["ausente"]:
                    raise ValueError("El profesor ausente no puede cubrir su propio grupo")
                h["cubre"] = c or None
                h["hora"] = ahora().strftime("%H:%M") if c else None
                h["auto"], h["manual"] = False, True       # lo ha decidido jefatura: el reparto ya no lo toca
        return self._modificar(fecha, cambio, f"{autor}: modifica un grupo del parte")

    def cambiar_guardias(self, fecha, franja, codigos, autor):
        cods = [codigo_limpio(c) for c in (re.split(r"[\s,;]+", codigos) if isinstance(codigos, str) else codigos)]
        cods = [c for c in cods if c]
        for c in cods:
            if not RE_CODIGO.match(c):
                raise ValueError(f"Código no válido: {c}")

        def cambio(d):
            d["guardias"][franja] = cods
            if franja not in d.setdefault("manual", []):
                d["manual"].append(franja)              # esa hora ya no sigue al cuadrante (solo ese día)
        return self._modificar(fecha, cambio, f"{autor}: cambia los profesores de guardia de {franja}")

    # --- tablet (con PIN)
    def comprobar_pin(self, codigo, pin, ip):
        ahora = time.time()
        for clave in (f"c:{codigo}", f"ip:{ip}"):
            n, hasta = self.fallos.get(clave, [0, 0])
            if hasta > ahora:
                raise PermissionError(f"Demasiados intentos. Espera {int((hasta - ahora) // 60) + 1} min.")
        p = self.profesores.get(codigo)
        if p and p.get("pin") and _pin_ok(str(pin or ""), p["pin"]):
            self.fallos.pop(f"c:{codigo}", None)
            if not self._con_huella(p):                 # PIN de antes de las huellas: se le pone ahora
                with self.lock:
                    p["pid"] = self._huella(str(pin))
                    _guardar(self.ruta_prof, self.profesores)
            return
        for clave, maximo in ((f"c:{codigo}", MAX_FALLOS), (f"ip:{ip}", MAX_FALLOS * 4)):
            n = self.fallos.get(clave, [0, 0])[0] + 1
            self.fallos[clave] = [0, ahora + BLOQUEO_SEG] if n >= maximo else [n, 0]
        if not p:
            raise PermissionError("Ese código de profesor no existe")
        if not p.get("pin"):
            raise PermissionError("Ese profesor aún no tiene PIN: pídeselo a jefatura de estudios")
        raise PermissionError("PIN incorrecto")

    def identificar_pin(self, pin, ip) -> str:
        """Tablet de huelga: el profesor entra SOLO con su PIN (sin buscar su nombre). Devuelve su código."""
        ahora_t = time.time()
        n, hasta = self.fallos.get(f"ip:{ip}", [0, 0])
        if hasta > ahora_t:
            raise PermissionError(f"Demasiados PIN incorrectos en esta tablet. Espera {int((hasta - ahora_t) // 60) + 1} min "
                                  "o pide a jefatura que quite el bloqueo.")
        pin = pin_limpio(pin)
        encontrados = []
        if RE_PIN.match(pin):
            h = self._huella(pin)
            encontrados = [c for c, p in self.profesores.items() if p.get("pid") == h]
            # PIN puestos antes de existir la huella: se comprueban uno a uno (más lento) y se les pone la huella
            for c, p in list(self.profesores.items()):
                if p.get("pin") and not self._con_huella(p) and _pin_ok(pin, p["pin"]):
                    encontrados.append(c)
                    with self.lock:
                        p["pid"] = h
            if encontrados:
                with self.lock:
                    _guardar(self.ruta_prof, self.profesores)
        if len(encontrados) > 1:
            raise PermissionError("Ese PIN lo tienen varios profesores. Pide a jefatura de estudios un PIN nuevo.")
        if not encontrados:
            n += 1
            self.fallos[f"ip:{ip}"] = [0, ahora_t + BLOQUEO_SEG] if n >= MAX_FALLOS * 4 else [n, 0]
            raise PermissionError("PIN incorrecto")
        codigo = encontrados[0]
        n, hasta = self.fallos.get(f"c:{codigo}", [0, 0])
        if hasta > ahora_t:
            raise PermissionError(f"Tu PIN está bloqueado por intentos fallidos. Espera {int((hasta - ahora_t) // 60) + 1} min.")
        return codigo

    # --- reglas comunes
    @staticmethod
    def ausente_en(d, codigo, franja) -> bool:
        for a in d.get("ausentes", []):
            if a["codigo"] == codigo and (not a.get("franjas") or franja in a["franjas"]):
                return True
        return False

    def _franja(self, nombre):
        f = next((f for f in self.franjas() if f["nombre"] == nombre), None)
        if not f:
            raise ValueError("Esa hora ya no existe en el horario")
        return f

    def _ventana(self, f):
        """Solo se firma (y se va a un grupo) en su hora: desde 10 min antes de empezar hasta 15 min después de acabar."""
        if self.ajustes.get("firma_libre"):
            return                                    # modo pruebas: se puede firmar a cualquier hora
        m = ahora().hour * 60 + ahora().minute
        ini, fin = _min(f["inicio"]) - FIRMA_ANTES, _min(f["fin"]) + FIRMA_DESPUES
        if m < ini:
            raise ValueError(f"Todavía no se puede firmar la {f['nombre']}: se firma a partir de las {ini // 60:02d}:{ini % 60:02d}")
        if m > fin:
            raise ValueError(f"La {f['nombre']} ya ha terminado. Si se te olvidó firmar, díselo a jefatura de estudios")

    def firmar(self, franja, codigo, pin, ip):
        codigo, fecha = codigo_limpio(codigo), hoy()
        f = self._franja(franja)
        self._ventana(f)
        self.comprobar_pin(codigo, pin, ip)
        hecho = {}

        def cambio(d):
            if self.ausente_en(d, codigo, franja):
                raise ValueError("Consta que faltas a esa hora. Si has venido, díselo a jefatura para que quite la ausencia")
            previa = d["firmas"].get(franja, {}).get(codigo)
            if previa:
                hecho["ya"] = previa
                return
            d["firmas"].setdefault(franja, {})[codigo] = ahora().strftime("%H:%M")
            if codigo not in d["guardias"].setdefault(franja, []):
                d["guardias"][franja].append(codigo)          # sustituto que no estaba en el cuadrante
        self._modificar(fecha, cambio, f"{self.nombre(codigo)} firma la guardia de {franja}")
        self._repartir_seguro()                                   # si hay grupos sin profesor, puede tocarle uno
        return f"Ya habías firmado a las {hecho['ya']}" if hecho else None

    def acudir(self, hid, codigo, pin, ip, soltar=False):
        """«Voy yo»: solo puede apuntarse a un grupo quien ya ha firmado su guardia en esa hora."""
        codigo, fecha = codigo_limpio(codigo), hoy()
        d0 = self.dia(fecha)
        h0 = next((h for h in d0["huecos"] if h["id"] == hid), None)
        if not h0:
            raise ValueError("Ese grupo ya no está en el parte")
        if not soltar:
            self._ventana(self._franja(h0["franja"]))
        self.comprobar_pin(codigo, pin, ip)

        def cambio(d):
            h = next((h for h in d["huecos"] if h["id"] == hid), None)
            if not h:
                raise ValueError("Ese grupo ya no está en el parte")
            fr = h["franja"]
            if soltar:
                if h["cubre"] != codigo:
                    raise ValueError("Solo puede dejar el grupo quien se apuntó")
                if h.get("auto"):                       # el reparto no se lo vuelve a dar
                    h.setdefault("rechazos", []).append(codigo)
                h["cubre"], h["hora"], h["auto"] = None, None, False
                return
            if h["cubre"] == codigo:
                return
            if h["cubre"]:
                raise ValueError(f"Ese grupo ya lo atiende {self.nombre(h['cubre'])}")
            if h["ausente"] == codigo:
                raise ValueError("No puedes cubrir tu propio grupo: consta que faltas")
            if codigo not in d["firmas"].get(fr, {}):
                raise ValueError(f"Primero tienes que firmar tu guardia de {fr} (botón «Firmar» junto a tu nombre, "
                                 "o «No estoy en la lista» si sustituyes a alguien)")
            otro = next((x for x in d["huecos"] if x["franja"] == fr and x["cubre"] == codigo), None)
            if otro:
                raise ValueError(f"Ya estás con {otro['grupo'] or 'otro grupo'} en esta hora. Déjalo antes de ir a otro "
                                 "(si tienes que atender a dos grupos, que te lo apunte jefatura)")
            h["cubre"], h["hora"] = codigo, ahora().strftime("%H:%M")
        accion = "deja" if soltar else "va a"
        self._modificar(fecha, cambio, f"{self.nombre(codigo)} {accion} {h0['grupo'] or 'un grupo'} ({h0['franja']})")
        if soltar:
            self._repartir_seguro()

    # --- reparto automático de los grupos sin profesor
    def cuota(self, codigo, st=None) -> float:
        """Cuánto le falta (negativo) o le sobra (positivo) respecto a su parte justa desde el inicio de curso:
        grupos a los que ha ido − grupos que le tocaban. Es lo mismo que miden las caritas."""
        x = (st or self.estadisticas()).get(codigo, {})
        return round(x.get("cubiertos", 0) - x.get("esperado", 0.0), 2)

    def _repartir_seguro(self):
        try:
            self.repartir()
        except Exception:
            pass                                         # el reparto nunca debe impedir apuntar una ausencia o firmar

    def repartir(self) -> int:
        """Si jefatura lo ha activado: en la hora en curso (desde que empieza), cada grupo sin profesor se le
        asigna al profesor de guardia que YA HA FIRMADO, está libre y va más por debajo de su cuota. Desempate: el que
        menos grupos lleva en el curso y, si siguen igual, uno distinto cada vez (no siempre el mismo por orden alfabético).
        Quien deja un grupo asignado así no lo vuelve a recibir. Jefatura y el «Voy yo» siguen funcionando igual."""
        if not self.ajustes.get("reparto_auto"):
            return 0
        fecha = hoy()
        m = ahora().hour * 60 + ahora().minute
        # solo con la hora ya empezada: así se reparte entre TODOS los que han firmado antes, no al primero que llega
        actual = [f for f in self.franjas() if _min(f["inicio"]) <= m < _min(f["fin"])]
        if not actual:
            return 0
        st = self.estadisticas()
        d = self.dia(fecha)
        plan = []                                        # (id del grupo, profesor)
        for f in actual:
            fr = f["nombre"]
            libres = [h for h in d["huecos"] if h["franja"] == fr and not h["cubre"] and not h.get("manual")]
            if not libres:
                continue
            ocupados = {h["cubre"] for h in d["huecos"] if h["franja"] == fr and h["cubre"]}
            firmados = [c for c in d["firmas"].get(fr, {}) if c not in ocupados and not self.ausente_en(d, c, fr)]
            for h in libres:
                cand = [c for c in firmados if c != h["ausente"] and c not in h.get("rechazos", [])]
                if not cand:
                    continue
                elegido = min(cand, key=lambda c: (self.cuota(c, st), st.get(c, {}).get("cubiertos", 0),
                                                   hashlib.sha256(f"{fecha}|{fr}|{c}".encode()).hexdigest()))
                firmados.remove(elegido)
                plan.append((h["id"], fr, elegido))
        if not plan:
            return 0
        hechos = []

        def cambio(d):
            for hid, fr, c in plan:
                h = next((x for x in d["huecos"] if x["id"] == hid), None)
                if not h or h["cubre"] or any(x["cubre"] == c and x["franja"] == fr for x in d["huecos"]):
                    continue                             # entretanto alguien ha pulsado «Voy yo»
                h["cubre"], h["hora"], h["auto"] = c, ahora().strftime("%H:%M"), True
                hechos.append(f"{self.nombre(c)} → {h['grupo'] or 'grupo'} ({fr}, cuota {self.cuota(c, st):+.1f})")
        self._modificar(fecha, cambio, lambda _: "Reparto automático: " + "; ".join(hechos) if hechos else "Reparto automático: nada que cambiar")
        return len(hechos)

    # --- jefatura: firmar o quitar la firma a mano (olvidos, errores)
    def marcar_firma(self, fecha, franja, codigo, firmar, autor):
        codigo = codigo_limpio(codigo)
        if not RE_CODIGO.match(codigo):
            raise ValueError("Profesor no válido")

        def cambio(d):
            fs = d["firmas"].setdefault(franja, {})
            clave = f"{franja}|{codigo}"
            if firmar:
                fs[codigo] = fs.get(codigo) or (ahora().strftime("%H:%M") if fecha == hoy() else "—")
                if clave not in d["jefatura"]:
                    d["jefatura"].append(clave)
                if codigo not in d["guardias"].setdefault(franja, []):
                    d["guardias"][franja].append(codigo)
            else:
                fs.pop(codigo, None)
                if clave in d["jefatura"]:
                    d["jefatura"].remove(clave)
        accion = "marca como firmada" if firmar else "quita la firma de"
        r = self._modificar(fecha, cambio, f"{autor}: {accion} la guardia de {self.nombre(codigo)} en {franja}")
        self._repartir_seguro()
        return r

    # ------------------------------------------------------------ caras: cuántas guardias hace cada uno
    def estadisticas(self) -> dict:
        """Por profesor, desde el inicio de curso hasta ahora (con caché). Ver calcular()."""
        fecha_hoy, m_ahora = hoy(), ahora().hour * 60 + ahora().minute
        fin_de = {f["nombre"]: _min(f["fin"]) for f in self.franjas()}
        clave = (fecha_hoy, self.inicio_curso(), sum(1 for v in fin_de.values() if v <= m_ahora), len(self.profesores))
        if self._cache_stats and self._cache_stats[0] == clave:
            return self._cache_stats[1]
        st = self.calcular(self.inicio_curso(), fecha_hoy)["profesores"]
        self._cache_stats = (clave, st)
        return st

    def calcular(self, desde: str, hasta: str) -> dict:
        """Recuento del periodo [desde, hasta]. Por profesor:
        · asignadas / firmadas: horas de guardia que le tocaban (sin contar en las que faltaba) y cuántas firmó;
        · oportunidades: de esas, en cuántas había grupos sin profesor;
        · esperado: su parte justa de esos grupos (grupos de la hora ÷ profesores de guardia presentes);
        · cubiertos: grupos a los que fue.
        Y los totales del periodo (días, horas, firmas, ausencias, grupos cubiertos y sin cubrir).
        Solo cuentan los días en que se usó el parte (alguien firmó) y, hoy, las horas que ya han terminado."""
        fecha_hoy, m_ahora = hoy(), ahora().hour * 60 + ahora().minute
        franjas = self.franjas()
        fin_de = {f["nombre"]: _min(f["fin"]) for f in franjas}
        orden = {f["nombre"]: i for i, f in enumerate(franjas)}
        st = {}
        tot = {"dias": 0, "horas": 0, "firmadas": 0, "ausencias": 0, "grupos": 0, "cubiertos": 0, "sin_cubrir": 0}
        sin_cubrir, ausencias = [], {}

        def s(c):
            return st.setdefault(c, {"asignadas": 0, "firmadas": 0, "oportunidades": 0, "esperado": 0.0, "cubiertos": 0})
        for ruta in sorted(self.dir.glob("*.json")):
            fecha = ruta.stem
            if not RE_FECHA.match(fecha) or fecha < desde or fecha > hasta or fecha > fecha_hoy:
                continue
            d = self.dia(fecha)
            if not any(d.get("firmas", {}).values()):
                continue                              # ese día no se usó el parte (festivo, pruebas…)
            tot["dias"] += 1
            for a in d.get("ausentes", []):
                ausencias[a["codigo"]] = ausencias.get(a["codigo"], 0) + 1
                tot["ausencias"] += 1
            for fr in sorted(set(d.get("guardias", {})) | {h["franja"] for h in d.get("huecos", [])}, key=lambda x: orden.get(x, 99)):
                terminada = fecha < fecha_hoy or fin_de.get(fr, 0) <= m_ahora
                huecos = [h for h in d["huecos"] if h["franja"] == fr]
                presentes = [c for c in d.get("guardias", {}).get(fr, []) if not self.ausente_en(d, c, fr)]
                firmas = d.get("firmas", {}).get(fr, {})
                cubren = [h["cubre"] for h in huecos if h["cubre"]]
                for c in presentes:
                    if not terminada and c not in cubren:
                        continue                      # hora en curso: aún puede ir
                    x = s(c)
                    x["asignadas"] += 1
                    x["firmadas"] += c in firmas
                    tot["horas"] += 1
                    tot["firmadas"] += c in firmas
                    if huecos:
                        x["oportunidades"] += 1
                        x["esperado"] += len(huecos) / len(presentes)
                for c in cubren:
                    s(c)["cubiertos"] += 1
                if terminada:
                    tot["grupos"] += len(huecos)
                    tot["cubiertos"] += len(cubren)
                    for h in huecos:
                        if not h["cubre"]:
                            tot["sin_cubrir"] += 1
                            sin_cubrir.append({"fecha": fecha, "franja": fr, "grupo": h["grupo"], "aula": h["aula"],
                                               "ausente": self.nombre(h["ausente"])})
        for c, x in st.items():
            x["esperado"] = round(x["esperado"], 1)
            x["cara"] = self.cara(x)
        return {"desde": desde, "hasta": min(hasta, fecha_hoy), "profesores": st, "totales": tot,
                "sin_cubrir": sin_cubrir, "ausencias": ausencias}

    # ------------------------------------------------------------ avisos de grupos sin cubrir
    def _alerta(self, fecha, f) -> bool:
        """La hora ya lleva «aviso_minutos» empezada (y no ha acabado): sus grupos sin profesor se avisan."""
        if fecha != hoy():
            return False
        m = ahora().hour * 60 + ahora().minute
        return _min(f["inicio"]) + int(self.ajustes.get("aviso_minutos", 5)) <= m < _min(f["fin"])

    def pendientes_de_aviso(self) -> list:
        """Grupos sin profesor de la hora en curso que aún no se han avisado: [{franja, inicio, fin, huecos:[…]}]."""
        fecha = hoy()
        if not self._ruta(fecha).exists():
            return []
        d = self.dia(fecha)
        avisados = set(d.get("avisados", []))
        out = []
        for f in self.franjas():
            if not self._alerta(fecha, f):
                continue
            hs = [h for h in d["huecos"] if h["franja"] == f["nombre"] and not h["cubre"] and h["id"] not in avisados]
            if hs:
                out.append({**f, "huecos": [{**h, "ausente_nombre": self.nombre(h["ausente"])} for h in hs],
                            "guardias": [self.nombre(c) for c in d["guardias"].get(f["nombre"], [])
                                         if not self.ausente_en(d, c, f["nombre"])]})
        return out

    def marcar_avisados(self, ids):
        fecha = hoy()
        with self.lock:
            d = self.dia(fecha)
            d["avisados"] = sorted(set(d.get("avisados", [])) | set(ids))
            _guardar(self._ruta(fecha), d)          # sin registro ni aviso a pantallas: es interno

    @staticmethod
    def cara(x) -> str:
        """feliz: va a su parte de los grupos o más · enfadada: no ha ido a ninguno pudiendo ·
        neutra: va a pocos, o aún no ha tenido ocasión."""
        cub, esp = x.get("cubiertos", 0), x.get("esperado", 0)
        if cub >= 1 and cub >= esp * 0.9:
            return "feliz"
        if cub == 0 and esp >= 1:
            return "enfadada"
        return "neutra"

    def resumen(self) -> dict:
        st = self.estadisticas()
        vacio = {"asignadas": 0, "firmadas": 0, "oportunidades": 0, "esperado": 0.0, "cubiertos": 0, "cara": "neutra"}
        filas = [{"codigo": c, "nombre": p["nombre"], **st.get(c, vacio)} for c, p in self.profesores.items()]
        filas.sort(key=lambda x: (x["asignadas"] == 0, CARAS.index(x["cara"]), -x["cubiertos"], x["nombre"].lower()))
        return {"desde": self.inicio_curso(), "hasta": hoy(), "profesores": filas, "ajustes": self.ajustes}

    # ------------------------------------------------------------ vistas
    def estado_guardia(self, d, fecha, f, codigo) -> str:
        """firmado (tick verde) · sin_firmar (X roja) · ausente · pendiente (la hora aún no ha llegado)."""
        if codigo in d["firmas"].get(f["nombre"], {}):
            return "firmado"
        if self.ausente_en(d, codigo, f["nombre"]):
            return "ausente"
        fecha_hoy = hoy()
        if fecha > fecha_hoy or (fecha == fecha_hoy and ahora().hour * 60 + ahora().minute < _min(f["inicio"]) - FIRMA_ANTES):
            return "pendiente"
        return "sin_firmar"

    def vista(self, fecha, con_registro=False) -> dict:
        d = self.dia(fecha)
        st = self.estadisticas()
        franjas, fecha_hoy, m = [], hoy(), ahora().hour * 60 + ahora().minute
        for f in self.franjas():
            fr = f["nombre"]
            firmas = d["firmas"].get(fr, {})
            abre, cierra = _min(f["inicio"]) - FIRMA_ANTES, _min(f["fin"]) + FIRMA_DESPUES
            ventana = ("antes" if fecha > fecha_hoy or (fecha == fecha_hoy and m < abre) else
                       "cerrada" if fecha < fecha_hoy or m > cierra else "abierta")
            if self.ajustes.get("firma_libre") and fecha == fecha_hoy:
                ventana = "abierta"
            franjas.append({
                **f, "ventana": ventana, "abre": f"{abre // 60:02d}:{abre % 60:02d}",
                "guardias": [{"codigo": c, "nombre": self.nombre(c), "firma": firmas.get(c), "conocido": c in self.profesores,
                              "lugar": self.lugar_cuadrante(letra_dia(fecha), fr, c, fecha),
                              "estado": self.estado_guardia(d, fecha, f, c), "jefatura": f"{fr}|{c}" in d["jefatura"],
                              "cara": st.get(c, {}).get("cara", "neutra"),
                              "cuenta": {k: st.get(c, {}).get(k, 0) for k in ("cubiertos", "esperado", "asignadas", "firmadas")}}
                             for c in d["guardias"].get(fr, [])],
                "huecos": [{**h, "ausente_nombre": self.nombre(h["ausente"]), "cubre_nombre": self.nombre(h["cubre"]) if h["cubre"] else None,
                            "alerta": not h["cubre"] and self._alerta(fecha, f)}
                           for h in d["huecos"] if h["franja"] == fr],
            })
        r = {"fecha": fecha, "dia": NOMBRE_DIA[letra_dia(fecha)], "franjas": franjas, "ajustes": self.ajustes,
             "ausentes": [{**a, "franjas": a.get("franjas", []), "nombre": self.nombre(a["codigo"])} for a in d["ausentes"]]}
        if con_registro:
            r["registro"] = d.get("registro", [])[-200:]
        return r

    def para_pantalla(self, fecha, mostrar_ausente=False) -> dict:
        """Mismo formato que las guardias del archivo diario, para el panel de guardias de las pantallas."""
        v, filas = self.vista(fecha), []
        caras = self.ajustes.get("caras_pantalla", True)
        for f in v["franjas"]:
            ocupados = {h["cubre"] for h in f["huecos"] if h["cubre"]}
            gu = {g["codigo"]: g for g in f["guardias"]}
            for h in f["huecos"]:
                g = gu.get(h["cubre"]) or {}
                filas.append({"franja": f["nombre"], "inicio": f["inicio"], "fin": f["fin"],
                              "profesor": h["cubre_nombre"] or "", "lugar": h["aula"], "grupo": h["grupo"],
                              "estado": "firmado" if h["cubre"] else "por_asignar", "alerta": h["alerta"],
                              **({"cara": g.get("cara", "neutra")} if caras and h["cubre"] else {}),
                              **({"ausente": h["ausente_nombre"]} if mostrar_ausente else {})})
            for g in f["guardias"]:
                if g["codigo"] not in ocupados and g["estado"] != "ausente":
                    est = "Firmado " + g["firma"] if g["firma"] else "Sin firmar" if g["estado"] == "sin_firmar" else "De guardia"
                    filas.append({"franja": f["nombre"], "inicio": f["inicio"], "fin": f["fin"], "profesor": g["nombre"],
                                  "lugar": (f"📚 {g['lugar']} · " if g.get("lugar") else "") + est,
                                  "grupo": "", "estado": g["estado"], **({"cara": g["cara"]} if caras else {})})
        return {"fecha": fecha, "filas": filas, "origen": "parte"}

    def hoja_html(self, fecha, centro="IES Felipe Trigo") -> str:
        """Hoja imprimible con el mismo formato que la de papel."""
        v, e = self.vista(fecha), html.escape
        d = date.fromisoformat(fecha)
        titulo = f"Guardias de aula. {v['dia']} día {d.day} de {MESES[d.month - 1]} de {d.year}"
        aus = "".join(f"<div>{e(a['nombre'])}{' (' + e(a['nota']) + ')' if a['nota'] else ''}</div>" for a in v["ausentes"]) \
            or "<div class='vacio'>Sin ausencias apuntadas</div>"
        bloques = []
        for f in v["franjas"]:
            if not f["guardias"] and not f["huecos"]:
                continue
            n = max(len(f["guardias"]), len(f["huecos"]), 3)
            filas = []
            for i in range(n):
                g = f["guardias"][i] if i < len(f["guardias"]) else None
                h = f["huecos"][i] if i < len(f["huecos"]) else None
                filas.append(
                    "<tr>"
                    f"<td>{e(g['nombre']) if g else ''}{' <small>(Biblioteca)</small>' if g and g.get('lugar') else ''}</td>"
                    f"<td class='firma'>{('✓ ' + e(g['firma'])) if g and g['firma'] else ('ausente' if g and g['estado'] == 'ausente' else ('✗' if g and g['estado'] == 'sin_firmar' else ''))}</td>"
                    f"<td class='sep'>{e(h['ausente_nombre'] + (' (' + h['grupo'] + ')' if h['grupo'] else '')) if h else ''}</td>"
                    f"<td>{e(h['aula']) if h else ''}</td>"
                    f"<td>{e((h['cubre_nombre'] + ' · ' + h['hora'])) if h and h['cubre'] else ''}</td>"
                    "</tr>")
            bloques.append(
                f"<table><thead><tr><th>{e(f['nombre'])} · {e(f['inicio'])} a {e(f['fin'])}</th><th>Firma</th>"
                f"<th class='sep'>Profesor/es ausente/s</th><th>Aula/ed</th><th>Profesor que acude</th></tr></thead>"
                f"<tbody>{''.join(filas)}</tbody></table>")
        return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><title>{e(titulo)}</title>
<style>
 body {{ font-family: "Times New Roman", Georgia, serif; margin: 14mm; color: #000; }}
 h1 {{ font-style: italic; font-size: 20pt; text-align: center; margin: 0 0 8px; }}
 .cab {{ display: flex; justify-content: space-between; font: 9pt Arial, sans-serif; color: #333; margin-bottom: 10px; }}
 .ausentes {{ border: 1.5px solid #000; background: #eee; padding: 8px 12px; margin-bottom: 8px; font-size: 13pt; min-height: 50px; }}
 .vacio {{ color: #666; font-style: italic; }}
 table {{ width: 100%; border-collapse: collapse; margin-bottom: 6px; page-break-inside: avoid; }}
 th, td {{ border: 1px solid #000; padding: 3px 6px; font-size: 11pt; text-align: left; height: 18px; }}
 th {{ background: #ddd; font-weight: bold; }}
 th:first-child, td:first-child {{ width: 30%; }} td.firma {{ width: 14%; font-family: Arial, sans-serif; font-size: 9pt; }}
 .sep {{ border-left: 2.5px solid #000; }}
 .pie {{ font: 8pt Arial, sans-serif; color: #555; margin-top: 8px; }}
 @media print {{ .no-imprimir {{ display: none; }} body {{ margin: 8mm; }} }}
 .no-imprimir {{ font: 11pt Arial, sans-serif; margin-bottom: 12px; }}
 .no-imprimir button {{ font: inherit; padding: 6px 14px; }}
</style></head><body>
<div class="no-imprimir"><button onclick="window.print()">Imprimir / guardar en PDF</button></div>
<div class="cab"><span>{e(centro)}</span><span>Parte digital de guardias (TrigoTV)</span></div>
<h1>{e(titulo)}</h1>
<div class="ausentes">{aus}</div>
{''.join(bloques) or '<p class="vacio">No hay guardias para este día.</p>'}
<div class="pie">Las firmas son registros con hora hechos en TrigoTV por cada profesor con su PIN. Generado el {ahora():%d/%m/%Y a las %H:%M}.</div>
</body></html>"""

    def exportar_csv(self, desde: str, hasta: str) -> bytes:
        ini, fin = date.fromisoformat(desde), date.fromisoformat(hasta)
        if fin < ini or (fin - ini).days > 400:
            raise ValueError("Elige un periodo de como mucho un año")
        b = io.StringIO()
        w = csv.writer(b, delimiter=";")
        w.writerow(["Fecha", "Franja", "Tipo", "Profesor", "Hora", "Grupo", "Aula", "Ausente", "Cubierto"])
        d = ini
        while d <= fin:
            f = d.isoformat()
            if (self.dir / f"{f}.json").exists():
                for fr in self.vista(f)["franjas"]:
                    for g in fr["guardias"]:
                        w.writerow([f, fr["nombre"], "guardia", g["nombre"], g["firma"] or ("ausente" if g["estado"] == "ausente" else "sin firmar"), "", "", "", ""])
                    for h in fr["huecos"]:
                        w.writerow([f, fr["nombre"], "grupo", h["cubre_nombre"] or "", h["hora"] or "",
                                    h["grupo"], h["aula"], h["ausente_nombre"], "sí" if h["cubre"] else "SIN CUBRIR"])
            d += timedelta(days=1)
        return b.getvalue().encode("utf-8-sig")


def plantilla_cuadrante(franjas) -> bytes:
    b = io.StringIO()
    w = csv.writer(b, delimiter=";")
    w.writerow(["Franja"] + [NOMBRE_DIA[d] for d in DIAS])
    for f in franjas:
        w.writerow([f["nombre"]] + [""] * 5)
    return b.getvalue().encode("utf-8-sig")
