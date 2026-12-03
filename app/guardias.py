"""
Guardias del profesorado.

Se sube un único archivo con las guardias del día (Excel .xlsx o .csv) y la
pantalla muestra, según la hora, qué profesores están de guardia.

El lector es flexible: reconoce las columnas por su nombre y admite
  · horas ("08:30", "8.30", "08:30-09:25") o franjas ("1ª", "2ª hora", "Recreo"),
    que se traducen a horas con el horario de franjas editable;
  · celdas de hora combinadas o vacías (se repite la de la fila anterior);
  · varios profesores en una celda, separados por ";", "/" o en líneas distintas
    (la coma NO separa, para respetar "Apellidos, Nombre");
  · formato de tabla: una columna de hora y una columna por zona
    (Planta 1, Planta 2, Patio…) con los profesores dentro.

Privacidad: si el archivo trae quién falta (columna "ausente", "falta"…),
se guarda aparte y NO se envía a las pantallas salvo que se active a propósito.
"""
import csv
import io
import json
import re
import threading
import unicodedata
from datetime import date, datetime, time as dtime, timedelta
from pathlib import Path

FRANJAS_DEFECTO = [
    {"nombre": "1ª", "inicio": "08:30", "fin": "09:25"},
    {"nombre": "2ª", "inicio": "09:25", "fin": "10:20"},
    {"nombre": "3ª", "inicio": "10:20", "fin": "11:15"},
    {"nombre": "Recreo", "inicio": "11:15", "fin": "11:45"},
    {"nombre": "4ª", "inicio": "11:45", "fin": "12:40"},
    {"nombre": "5ª", "inicio": "12:40", "fin": "13:35"},
    {"nombre": "6ª", "inicio": "13:35", "fin": "14:30"},
    {"nombre": "7ª", "inicio": "14:30", "fin": "15:25"},
]
MAX_ARCHIVO = 5 * 1024 * 1024
RE_HORA = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")

# palabras clave de cada columna (sin tildes, en minúsculas). El orden importa:
# "ausente" se mira antes que "profesor" para que "profesor ausente" no se confunda.
CLAVES = [
    ("ausente", ["ausente", "ausencia", "falta", "sustituye a", "en lugar de"]),
    ("inicio", ["hora inicio", "hora de inicio", "inicio", "desde", "entrada", "comienzo"]),
    ("fin", ["hora fin", "hora de fin", "hora final", "fin", "hasta", "salida", "final"]),
    ("franja", ["franja", "tramo", "sesion", "periodo", "hora", "horas", "modulo"]),
    ("profesor", ["profesor de guardia", "profesorado de guardia", "guardia", "profesor", "profesora",
                  "profesores", "profesorado", "docente", "sustituto", "cubre", "nombre"]),
    ("lugar", ["lugar", "zona", "aula", "espacio", "planta", "pasillo", "ubicacion", "dependencia", "edificio"]),
    ("grupo", ["grupo", "curso", "clase", "unidad"]),
    ("obs", ["observ", "tarea", "nota", "comentario", "instruccion", "materia", "asignatura"]),
]
ORDINALES = {"primera": "1", "segunda": "2", "tercera": "3", "cuarta": "4", "quinta": "5", "sexta": "6",
             "septima": "7", "octava": "8", "novena": "9"}


# ----------------------------------------------------------------------
def normalizar(t) -> str:
    t = unicodedata.normalize("NFD", str(t or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t.lower()).strip()


def clave_franja(t) -> str:
    """'1ª hora', '1a', 'Primera', '1' → '1';  'Recreo' → 'recreo'."""
    n = normalizar(t)
    n = re.sub(r"\b(hora|horas|sesion|franja|tramo|periodo|modulo)\b", "", n).strip()
    n = ORDINALES.get(n, n)
    m = re.match(r"^(\d{1,2})\s*(a|o|ª|º)?\.?$", n)
    return m.group(1) if m else n


def hora_txt(v):
    """Convierte cualquier forma de hora a 'HH:MM' (o None)."""
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        v = v.time()
    if isinstance(v, dtime):
        return f"{v.hour:02d}:{v.minute:02d}"
    if isinstance(v, (int, float)) and 0 <= v < 1:            # fracción de día (Excel)
        minutos = round(v * 24 * 60)
        return f"{minutos // 60:02d}:{minutos % 60:02d}"
    m = re.search(r"(\d{1,2})\s*[:.h]\s*(\d{2})", str(v))
    if m and int(m.group(1)) < 24 and int(m.group(2)) < 60:
        return f"{int(m.group(1)):02d}:{m.group(2)}"
    return None


def rango_txt(v):
    """'08:30-09:25', '8.30 a 9.25' → ('08:30', '09:25')."""
    m = re.search(r"(\d{1,2}\s*[:.h]\s*\d{2})\s*(?:-|–|—|a|al|hasta)\s*(\d{1,2}\s*[:.h]\s*\d{2})", str(v or ""))
    if m:
        return hora_txt(m.group(1)), hora_txt(m.group(2))
    return None


def separar_profesores(v) -> list:
    partes = re.split(r"[;\n/|]+", str(v or ""))
    return [re.sub(r"\s+", " ", p).strip(" -·•") for p in partes if p and p.strip(" -·•")]


def fecha_en_texto(t):
    t = str(t or "")
    m = re.search(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\b", t)
    if m:
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
        except ValueError:
            pass
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", t)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
        except ValueError:
            pass
    return None


# ----------------------------------------------------------------------
def leer_filas(contenido: bytes, nombre: str) -> list:
    """Devuelve la primera hoja/tabla como lista de filas (listas de valores)."""
    ext = Path(nombre or "").suffix.lower()
    if ext in (".xlsx", ".xlsm") or contenido[:2] == b"PK":
        try:
            import openpyxl
        except ImportError:
            raise ValueError("Para leer archivos Excel hace falta el paquete openpyxl. Guarda el archivo como .csv o instálalo.")
        try:
            libro = openpyxl.load_workbook(io.BytesIO(contenido), data_only=True, read_only=True)
        except Exception:
            raise ValueError("No se pudo abrir el archivo Excel. ¿Está dañado o protegido con contraseña?")
        hoja = libro.active
        filas = [list(f) for f in hoja.iter_rows(values_only=True)]
        libro.close()
        return filas
    if ext == ".xls":
        raise ValueError("El formato .xls antiguo no está admitido: guárdalo como .xlsx o .csv")
    try:
        texto = contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = contenido.decode("cp1252", errors="replace")
    muestra = texto[:4000]
    delim = max([";", ",", "\t"], key=muestra.count)
    return [fila for fila in csv.reader(io.StringIO(texto), delimiter=delim)]


def interpretar(filas: list, franjas: list) -> dict:
    """Convierte las filas leídas en guardias. Devuelve {"filas": [...], "avisos": [...], "fecha": ...}."""
    avisos, fecha = [], None
    filas = [["" if c is None else c for c in f] for f in filas]
    filas = [f for f in filas if any(str(c).strip() for c in f)]
    if not filas:
        raise ValueError("El archivo está vacío")

    # --- cabecera: la primera de las 10 primeras filas con al menos dos columnas reconocidas
    def roles_de(fila):
        roles, usados = {}, set()
        for i, celda in enumerate(fila):
            n = normalizar(celda)
            if not n or isinstance(celda, (int, float, datetime, dtime)):
                continue
            for rol, palabras in CLAVES:
                if any(n == p or n.startswith(p + " ") or n.startswith(p) and len(p) > 5 or f" {p}" in f" {n}" for p in palabras):
                    if rol == "profesor":
                        roles.setdefault("profesor", []).append(i)
                    elif rol not in usados:
                        roles[rol] = i
                        usados.add(rol)
                    break
        return roles

    cab, roles = None, {}
    for k, f in enumerate(filas[:10]):
        r = roles_de(f)
        if len(r) >= 2:
            cab, roles = k, r
            break
        fecha = fecha or next((fecha_en_texto(c) for c in f if fecha_en_texto(c)), None)
    if cab is None:
        raise ValueError("No se reconocen las columnas. La primera fila debe tener títulos como "
                         "«Hora», «Profesor», «Lugar» o «Grupo» (descarga la plantilla de ejemplo).")
    cabecera = filas[cab]
    cuerpo = filas[cab + 1:]
    por_nombre = {clave_franja(f["nombre"]): f for f in franjas}

    def horas_de(fila, previa):
        """(inicio, fin, etiqueta) de una fila; si no hay, la de la fila anterior (celdas combinadas)."""
        ini = hora_txt(fila[roles["inicio"]]) if "inicio" in roles and roles["inicio"] < len(fila) else None
        fin = hora_txt(fila[roles["fin"]]) if "fin" in roles and roles["fin"] < len(fila) else None
        etiqueta = ""
        if "franja" in roles and roles["franja"] < len(fila):
            v = fila[roles["franja"]]
            if str(v).strip():
                r = rango_txt(v)
                if r:
                    ini, fin = ini or r[0], fin or r[1]
                else:
                    f = por_nombre.get(clave_franja(v))
                    if f:
                        ini, fin, etiqueta = ini or f["inicio"], fin or f["fin"], f["nombre"]
                    elif hora_txt(v):
                        ini = ini or hora_txt(v)
                    else:
                        etiqueta = str(v).strip()
        if ini and not fin:                         # solo hora de inicio: su franja, o 55 minutos
            f = next((x for x in franjas if x["inicio"] == ini), None)
            fin = f["fin"] if f else (datetime.strptime(ini, "%H:%M") + timedelta(minutes=55)).strftime("%H:%M")
        if not ini:
            return previa if previa and not etiqueta else (None, None, etiqueta)
        if not etiqueta:
            f = next((x for x in franjas if x["inicio"] == ini), None)
            etiqueta = f["nombre"] if f else ""
        return ini, fin, etiqueta

    resultado = []
    tiene_profesor = "profesor" in roles
    columnas_zona = []
    if not tiene_profesor:
        # formato tabla: cada columna (salvo hora/franja/obs) es una zona con profesores dentro
        fijas = {roles.get(k) for k in ("inicio", "fin", "franja", "obs", "ausente", "grupo")}
        columnas_zona = [(i, str(c).strip()) for i, c in enumerate(cabecera) if i not in fijas and str(c).strip()]
        if not columnas_zona or not ({"inicio", "franja"} & roles.keys()):
            raise ValueError("No se encuentra la columna de profesores. Pon un título como «Profesor de guardia».")

    previa = None
    for num, fila in enumerate(cuerpo, start=cab + 2):
        fila = list(fila) + [""] * (len(cabecera) - len(fila))
        ini, fin, etiqueta = horas_de(fila, previa)
        if not ini:
            if any(str(c).strip() for c in fila):
                avisos.append(f"Fila {num}: no se entiende la hora o franja «{etiqueta or '(vacía)'}»: se ignora")
            continue
        previa = (ini, fin, etiqueta)
        comun = {
            "inicio": ini, "fin": fin or ini, "franja": etiqueta,
            "grupo": str(fila[roles["grupo"]]).strip() if "grupo" in roles else "",
            "obs": str(fila[roles["obs"]]).strip() if "obs" in roles else "",
            "ausente": str(fila[roles["ausente"]]).strip() if "ausente" in roles else "",
        }
        if tiene_profesor:
            profesores = [p for i in roles["profesor"] for p in separar_profesores(fila[i])]
            lugar = str(fila[roles["lugar"]]).strip() if "lugar" in roles else ""
            if not profesores and not (comun["grupo"] or comun["ausente"]):
                continue
            for p in profesores or [""]:
                resultado.append({**comun, "profesor": p, "lugar": lugar})
        else:
            for i, zona in columnas_zona:
                for p in separar_profesores(fila[i]):
                    resultado.append({**comun, "profesor": p, "lugar": zona})

    if not resultado:
        raise ValueError("No se ha encontrado ninguna guardia en el archivo")
    for r in resultado:
        if r["fin"] <= r["inicio"]:
            avisos.append(f"«{r['profesor']}» ({r['inicio']}): la hora de fin no es posterior a la de inicio")
    resultado.sort(key=lambda r: (r["inicio"], r["lugar"], r["profesor"]))
    return {"filas": resultado, "avisos": avisos[:30], "fecha": fecha,
            "columnas": {k: (cabecera[v] if isinstance(v, int) else [cabecera[i] for i in v]) for k, v in roles.items()},
            "formato": "lista" if tiene_profesor else "tabla por zonas"}


# ----------------------------------------------------------------------
def es_recreo(nombre) -> bool:
    n = normalizar(nombre)
    return any(p in n for p in ("recreo", "patio", "descanso"))


def turno_de(inicio: str) -> str:
    """Turno que se supone si la franja no lo dice: tarde (T) a partir de las 15:00."""
    return "T" if inicio >= "15:00" else "M"


def validar_franjas(lista) -> list:
    """Cada franja: {nombre, inicio, fin, turno: "M"|"T", tipo: "clase"|"recreo"}. Los nombres no se pueden repetir
    (con dos turnos: «1ª» y «1ª T») y las franjas no se pueden pisar, porque la tablet y las pantallas tienen que saber
    sin dudas qué hora es en cada momento."""
    if not isinstance(lista, list) or not lista:
        raise ValueError("Añade al menos una sesión")
    if len(lista) > 24:
        raise ValueError("Como mucho 24 sesiones en total")
    out, vistos = [], {}
    for f in lista:
        if not isinstance(f, dict):
            raise ValueError("Sesión no válida")
        nombre = " ".join(str(f.get("nombre", "")).split())[:20]
        ini, fin = str(f.get("inicio", "")).strip(), str(f.get("fin", "")).strip()
        if not nombre:
            raise ValueError("Cada sesión necesita un nombre (por ejemplo «1ª» o «Recreo»)")
        if not (RE_HORA.match(ini) and RE_HORA.match(fin)):
            raise ValueError(f"Revisa las horas de «{nombre}»: tienen que ser como 08:30")
        if fin <= ini:
            raise ValueError(f"En «{nombre}» la hora de fin ({fin}) tiene que ser posterior a la de inicio ({ini})")
        clave = normalizar(nombre)
        if clave in vistos:
            raise ValueError(f"Hay dos sesiones con el nombre «{nombre}». Si el centro tiene turno de tarde, "
                             "ponles otro nombre (por ejemplo «1ª T») para no confundirlas")
        vistos[clave] = True
        turno = str(f.get("turno") or "").upper()[:1]
        turno = turno if turno in ("M", "T") else turno_de(ini)
        tipo = f.get("tipo")
        tipo = tipo if tipo in ("clase", "recreo") else ("recreo" if es_recreo(nombre) else "clase")
        out.append({"nombre": nombre, "inicio": ini, "fin": fin, "turno": turno, "tipo": tipo})
    out.sort(key=lambda f: (f["inicio"], f["fin"]))
    for a, b in zip(out, out[1:]):
        if b["inicio"] < a["fin"]:
            raise ValueError(f"«{a['nombre']}» ({a['inicio']}–{a['fin']}) y «{b['nombre']}» ({b['inicio']}–{b['fin']}) se pisan. "
                             "Cada momento del día solo puede ser de una sesión")
    return out


def _sin_validar(lista):
    out = []
    for f in lista if isinstance(lista, list) else []:
        try:
            ini = str(f["inicio"])
            out.append({"nombre": str(f["nombre"])[:20], "inicio": ini, "fin": str(f["fin"]),
                        "turno": f.get("turno") if f.get("turno") in ("M", "T") else turno_de(ini),
                        "tipo": f.get("tipo") if f.get("tipo") in ("clase", "recreo") else ("recreo" if es_recreo(f["nombre"]) else "clase")})
        except Exception:
            pass
    return sorted(out, key=lambda f: f["inicio"]) or [dict(f) for f in FRANJAS_DEFECTO]


def _guardar(ruta: Path, datos):
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(ruta)


class Guardias:
    def __init__(self, carpeta: Path):
        self.ruta = carpeta / "guardias.json"
        self.ruta_franjas = carpeta / "franjas.json"
        self.ruta_original = carpeta / "guardias_original.bin"     # para recalcular si cambian las franjas
        self._lock = threading.Lock()
        try:
            bruto = json.loads(self.ruta_franjas.read_text(encoding="utf-8"))
        except Exception:
            bruto = [dict(f) for f in FRANJAS_DEFECTO]
        try:
            self.franjas = validar_franjas(bruto)
        except ValueError:                       # franjas antiguas que se pisan o repiten nombre: se cargan tal cual
            self.franjas = _sin_validar(bruto)
        try:
            self.datos = json.loads(self.ruta.read_text(encoding="utf-8"))
        except Exception:
            self.datos = None

    def cargar(self, contenido: bytes, nombre: str, fecha: str, autor: str) -> dict:
        if len(contenido) > MAX_ARCHIVO:
            raise ValueError("El archivo es demasiado grande (máx. 5 MB)")
        r = interpretar(leer_filas(contenido, nombre), self.franjas)
        fecha_ok = fecha if re.match(r"^\d{4}-\d{2}-\d{2}$", fecha or "") else (r["fecha"] or date.today().isoformat())
        datos = {"fecha": fecha_ok, "archivo": Path(nombre or "guardias").name[:120], "subido_por": autor,
                 "subido": datetime.now().isoformat(timespec="seconds"), "formato": r["formato"],
                 "columnas": r["columnas"], "avisos": r["avisos"], "filas": r["filas"],
                 "fecha_en_archivo": r["fecha"]}
        with self._lock:
            self.datos = datos
            _guardar(self.ruta, datos)
            self.ruta_original.write_bytes(contenido)
        return datos

    def borrar(self):
        with self._lock:
            self.datos = None
            self.ruta.unlink(missing_ok=True)
            self.ruta_original.unlink(missing_ok=True)

    def cambiar_franjas(self, lista, autor=""):
        """Guarda el horario de franjas y, si hay un archivo cargado, lo vuelve a interpretar con él."""
        with self._lock:
            self.franjas = validar_franjas(lista)
            _guardar(self.ruta_franjas, self.franjas)
        if self.datos and self.ruta_original.exists():
            try:
                previo = self.datos
                self.cargar(self.ruta_original.read_bytes(), previo["archivo"], previo["fecha"], previo.get("subido_por", autor))
            except ValueError:
                pass
        return self.franjas

    def para_pantalla(self, mostrar_ausente=False) -> dict:
        d = self.datos
        if not d:
            return {"fecha": None, "filas": []}
        filas = [{k: v for k, v in f.items() if k != "ausente" or mostrar_ausente} for f in d["filas"]]
        return {"fecha": d["fecha"], "filas": filas}


def plantilla_csv() -> bytes:
    filas = [
        ["Hora", "Profesor de guardia", "Lugar", "Grupo", "Observaciones"],
        ["1ª", "García López, Ana", "Planta 1", "", ""],
        ["1ª", "Martín Ruiz, Pedro", "Planta 2", "2º ESO B", "Ficha de repaso en la mesa"],
        ["2ª", "Sánchez Gil, Laura; Romero Díaz, Juan", "Planta baja", "", ""],
        ["Recreo", "Fernández Mora, Carlos", "Patio", "", ""],
        ["11:45-12:40", "Navarro Pastor, Elena", "Biblioteca", "", ""],
    ]
    b = io.StringIO()
    csv.writer(b, delimiter=";").writerows(filas)
    return b.getvalue().encode("utf-8-sig")
