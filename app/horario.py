"""
Horario del profesorado, leído del PDF «Horario semanal: Profesores» de Peñalara GHC (el que usa el centro).

Cada página es el horario de una plaza, con una cabecera como
    «0173-D-Santiago Martinez Costas - Educación Física-Catedraticos de Enseñanza Secundaria»
    «1115-V-Javier Vaquerizo Vaquerizo/ Juan José Juarez - Organización y Procesos…»   (horario compartido)
y debajo la cuadrícula: una columna por día (Lunes…Viernes) y una fila por sesión con sus horas («8:15 9:10»).

Cómo se lee:
1. De quién es: por el código del principio (0173) si coincide con el de la lista de TrigoTV; si no, por el nombre.
   Si la plaza la comparten dos personas («A/ B»), el horario se pone a las dos.
2. Las filas se unen a las sesiones del centro (paso 1 de la puesta en marcha) POR SUS HORAS, así que vale igual
   para el turno de mañana, el de tarde o para quien trabaja en los dos. Si una fila del PDF no coincide con
   ninguna sesión, se avisa (seguramente falta añadir sesiones de tarde).
3. Cada casilla es un rectángulo de color, que puede ocupar varias filas (una clase de dos o tres horas):
   - con un grupo de alumnos (1AFDM02, 2ELEB01-A, 12SSCS06_SP…; los de la leyenda «Grupos de alumnos» de la página)
     → clase, con su materia y su aula («Aula B103»);
   - «GUARDIA» → guardia, con el sitio (Biblioteca -B-…);
   - lo demás (REUNIÓN, «SEC-FP - …», tutorías…) → otra tarea.
"""
import io
import json
import re
import threading
import unicodedata
from datetime import datetime
from pathlib import Path

DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes"]
MAX_PDF = 40 * 1024 * 1024
RE_HORA = re.compile(r"(\d{1,2})\s*[:.h]\s*(\d{2})")
RE_ORDINAL = re.compile(r"^\s*(\d{1,2})\s*(?:ª|º|°|a\b|o\b|\.)?(?!\s*[:.h]\s*\d)")
NO_NOMBRE = {"de", "del", "la", "las", "los", "el", "y", "san", "da", "dos"}
# grupos de Peñalara/Raíces: curso + ciclo + número + turno, con sufijos: 1AFDM02, 2AFDS02D, 1ELEB01-A, 12SSCS06_SP
RE_GRUPO = re.compile(r"^\d{1,2}[A-Z]{3,6}\d{2}[A-Z]?(?:[-_][A-Z0-9]{1,4})?$")
RE_CABECERA = re.compile(r"^\s*([0-9][0-9A-Z]{2,5})-(.+)$")
DIA_PALABRA = {"lunes": 0, "martes": 1, "miercoles": 2, "jueves": 3, "viernes": 4}


def norm(t) -> str:
    """minúsculas sin tildes ni signos raros."""
    t = unicodedata.normalize("NFD", str(t or ""))
    return "".join(c for c in t if unicodedata.category(c) != "Mn").lower()


def _min(hm):
    h, m = hm.split(":")
    return int(h) * 60 + int(m)


# ====================================================================== horas
def franja_de(etiqueta, franjas):
    """Nombre de la franja de TrigoTV que corresponde a la etiqueta de la fila/columna del PDF, o None."""
    t = norm(etiqueta)
    if not t.strip():
        return None
    recreos = [f for f in franjas if f.get("tipo") == "recreo" or "recreo" in norm(f["nombre"]) or "patio" in norm(f["nombre"])]
    horas = [int(h) * 60 + int(m) for h, m in RE_HORA.findall(t)]
    es_recreo = "recreo" in t or "patio" in t or "descanso" in t
    if es_recreo and (len(recreos) <= 1 or not horas):    # con dos turnos hay dos recreos: decide la hora
        return recreos[0]["nombre"] if recreos else None
    if horas:
        ini = horas[0]
        cerca = [f for f in franjas if abs(_min(f["inicio"]) - ini) <= 12]
        if cerca:
            return min(cerca, key=lambda f: abs(_min(f["inicio"]) - ini))["nombre"]
        if len(horas) >= 2:                      # la que más se solapa
            a, b = horas[0], horas[1]
            mejor = max(franjas, key=lambda f: min(b, _min(f["fin"])) - max(a, _min(f["inicio"])), default=None)
            if mejor and min(b, _min(mejor["fin"])) - max(a, _min(mejor["inicio"])) >= (b - a) / 2:
                return mejor["nombre"]
        return None
    m = RE_ORDINAL.match(t)
    if m:
        n = int(m.group(1))
        for f in franjas:
            if re.sub(r"\D", "", f["nombre"]) == str(n):
                return f["nombre"]
        lectivas = [f for f in franjas if f not in recreos]
        if 1 <= n <= len(lectivas):
            return lectivas[n - 1]["nombre"]
    return None


# ====================================================================== casillas

# ====================================================================== de quién es cada página
def _tokens(nombre):
    return [t for t in re.findall(r"[a-zñ]+", norm(nombre)) if len(t) > 1 and t not in NO_NOMBRE]


def profesor_de_pagina(texto, profesores):
    """(código, línea) del profesor cuya página es, buscando su nombre línea a línea. profesores = {código: nombre}."""
    mejor, empate = (0, 0, None, ""), False
    nombres = {c: _tokens(n) for c, n in profesores.items()}
    for linea in str(texto or "").splitlines()[:60]:
        tl = set(re.findall(r"[a-zñ]+", norm(linea)))
        if len(tl) < 2:
            continue
        for c, tk in nombres.items():
            if len(tk) < 2:
                continue
            n = sum(1 for t in tk if t in tl)
            # todos los trozos del nombre, o todos menos uno (falta el 2º apellido), y como mínimo nombre + apellido
            if n >= 2 and n >= len(tk) - 1:
                clave = (n / len(tk), n)
                if clave > mejor[:2]:
                    mejor, empate = (clave[0], clave[1], c, linea.strip()), False
                elif clave == mejor[:2] and c != mejor[2]:
                    empate = True
    if mejor[2] is None or empate:
        return None, None
    return mejor[2], mejor[3]



# ====================================================================== cabecera de la página
def leer_cabecera(linea):
    """«0173-D-Santiago Martinez Costas - Educación Física-Catedr…» → {codigo, nombres: [..], departamento}.
    Si la plaza es compartida («Javier Vaquerizo Vaquerizo/ Juan José Juarez») salen los dos nombres."""
    m = RE_CABECERA.match(str(linea or ""))
    if not m:
        return None
    codigo, resto = m.group(1), m.group(2)
    izq, _, dep = resto.partition(" - ")
    if not _:                                       # «2061-José Pedro Miranda Gomez - …» siempre lleva « - »
        izq, dep = resto, ""
    trozos = izq.split("-")
    while len(trozos) > 1 and len(_tokens(trozos[0])) < 2:     # «D», «V», «1/2», «LC», «SAN2», «ESPEC 1»… no son el nombre
        trozos.pop(0)
    nombre = "-".join(trozos).strip(" -")
    nombre = re.sub(r"-?\s*Compartid[oa]?\s*$", "", nombre, flags=re.I).strip(" -")
    # el puesto puede ir delante del nombre en el último trozo: «CONST. CIVIL-Antonio…» va en el departamento
    if not _tokens(nombre) and dep:
        d1, _, d2 = dep.partition("-")
        nombre, dep = d2.partition(" - ")[0].strip(), d2.partition(" - ")[2] or d1
    nombres = [n.strip(" -") for n in re.split(r"\s*/\s*(?=[A-ZÁÉÍÓÚÑ][a-záéíóúñ])", nombre) if n.strip(" -")]
    return {"codigo": codigo, "nombres": nombres, "departamento": dep.split("-")[0].strip()}


def _quien(cab, texto, profesores):
    """Códigos de TrigoTV a los que pertenece la página."""
    if cab and len(cab["nombres"]) > 1:            # compartido: cada nombre por separado
        out = []
        for n in cab["nombres"]:
            c, _ = profesor_de_pagina(n, profesores)
            if c and c not in out:
                out.append(c)
        return out
    if cab and cab["codigo"] in profesores:
        return [cab["codigo"]]
    if cab and cab["nombres"]:
        c, _ = profesor_de_pagina(cab["nombres"][0], profesores)
        if c:
            return [c]
    c, _ = profesor_de_pagina(texto, profesores)
    return [c] if c else []


# ====================================================================== cuadrícula
def _lineas_de(words):
    """Palabras de una casilla → líneas de texto, de arriba abajo."""
    lineas = []
    for w in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        if lineas and abs(lineas[-1][0] - w["top"]) < 2.5:
            lineas[-1][1].append(w)
        else:
            lineas.append([w["top"], [w]])
    return [" ".join(" ".join(x["text"].split()) for x in sorted(ws, key=lambda x: x["x0"])).strip() for _, ws in lineas]


def _dentro(w, r, m=1.0):
    cx, cy = (w["x0"] + w["x1"]) / 2, (w["top"] + w["bottom"]) / 2
    return r["x0"] - m <= cx <= r["x1"] + m and r["top"] - m <= cy <= r["bottom"] + m


def leer_pagina(page):
    """{"cabecera": línea, "grupos": {..}, "filas": [(ini, fin)], "casillas": [(dia, [filas], [líneas])]} o None."""
    words = page.extract_words(keep_blank_chars=True, x_tolerance=1.5)
    if not words:
        return None
    texto = page.extract_text() or ""
    cabecera = next((l.strip() for l in texto.splitlines() if RE_CABECERA.match(l.strip())), "")
    dias = {}
    for w in words:
        d = DIA_PALABRA.get(norm(w["text"]).strip())
        if d is not None and d not in dias:
            dias[d] = w
    if len(dias) < 5:
        return None
    y_dias = max(w["bottom"] for w in dias.values())
    rects = [r for r in page.rects if r["x1"] - r["x0"] > 4 and r["bottom"] - r["top"] > 4]
    # columnas de los días: el rectángulo de la cabecera de cada día (o, si no hay, a medio camino entre títulos)
    cols = {}
    for d, w in dias.items():
        r = next((r for r in rects if _dentro(w, r) and r["x1"] - r["x0"] < 200), None)
        cols[d] = (r["x0"], r["x1"]) if r else (w["x0"] - 40, w["x1"] + 40)
    x_grid = min(a for a, _ in cols.values())
    # filas: los rectángulos de la izquierda con dos horas dentro («8:15 9:10»)
    filas = []
    for r in sorted((r for r in rects if r["x1"] <= x_grid + 2 and r["top"] >= y_dias - 2), key=lambda r: r["top"]):
        # las dos horas van una encima de otra y a veces sus letras se mezclan al extraer palabras: se leen letra a letra
        chs = [c for c in page.chars if _dentro(c, r)]
        renglones = {}
        for c in sorted(chs, key=lambda c: c["x0"]):
            k = next((t for t in renglones if abs(t - c["top"]) < 2), c["top"])
            renglones.setdefault(k, []).append(c["text"])
        horas = [h for k in sorted(renglones) for h in RE_HORA.findall("".join(renglones[k]))]
        if len(horas) >= 2 and not (filas and r["top"] < filas[-1]["bottom"] - 1):
            filas.append({"ini": f"{int(horas[0][0]):02d}:{horas[0][1]}", "fin": f"{int(horas[1][0]):02d}:{horas[1][1]}",
                          "top": r["top"], "bottom": r["bottom"]})
    if not filas:
        return None
    y0, y1 = filas[0]["top"], filas[-1]["bottom"]
    for f in filas:                                  # el recreo: una fila con «recreo» de lado a lado
        f["recreo"] = any(norm(w["text"]).strip() == "recreo" and f["top"] - 1 <= (w["top"] + w["bottom"]) / 2 <= f["bottom"] + 1
                          for w in words)
    # leyenda «Grupos de alumnos»: los grupos de esta página
    grupos = set()
    ley = next((w for w in words if norm(w["text"]).strip() == "grupos de alumnos"), None)
    if ley:
        grupos = {w["text"].strip() for w in words if w["top"] > ley["bottom"] and w["x0"] >= ley["x0"] - 120
                  and RE_GRUPO.match(w["text"].strip())}

    def dia_de_x(x0, x1):
        cx = (x0 + x1) / 2
        return next((d for d, (a, b) in cols.items() if a - 1 <= cx <= b + 1), None)

    def filas_de(top, bottom):
        return [i for i, f in enumerate(filas) if top - 1 <= (f["top"] + f["bottom"]) / 2 <= bottom + 1]

    # el texto de las casillas es negro; el «recreo» de la fila y los títulos van en color y a veces se montan encima
    # de una casilla («PlaHorGe GUARDIA» + «recreo» → «PlaHorGreec rGeUoARDIA»): para las casillas, solo lo negro
    def _negro(o):
        if o.get("object_type") != "char":
            return True
        col = o.get("non_stroking_color")
        return not (isinstance(col, (tuple, list)) and len(col) == 3 and max(col) - min(col) > 0.2)
    words = page.filter(_negro).extract_words(keep_blank_chars=True, x_tolerance=1.5)
    casillas, usadas = [], set()
    for r in rects:
        if r["x0"] < x_grid - 1 or r["top"] < y0 - 1 or r["bottom"] > y1 + 1:
            continue
        ancho = r["x1"] - r["x0"]
        d = dia_de_x(r["x0"], r["x1"])
        if d is None or ancho > (cols[d][1] - cols[d][0]) * 1.5:     # el «recreo» ocupa toda la fila
            for i, w in enumerate(words):
                if _dentro(w, r):
                    usadas.add(i)
            continue
        ws = [(i, w) for i, w in enumerate(words) if _dentro(w, r)]
        usadas.update(i for i, _ in ws)
        lineas = _lineas_de([w for _, w in ws])
        fs = filas_de(r["top"], r["bottom"])
        if lineas and fs:
            casillas.append((d, fs, lineas))
    # texto suelto en la cuadrícula sin rectángulo de color (por si acaso): a la casilla de su posición
    sueltas = {}
    for i, w in enumerate(words):
        if i in usadas or w["x0"] < x_grid - 1 or not (y0 - 1 <= (w["top"] + w["bottom"]) / 2 <= y1 + 1):
            continue
        d = dia_de_x(w["x0"], w["x1"])
        fs = filas_de(w["top"], w["bottom"]) or [min(range(len(filas)), key=lambda k: abs(filas[k]["top"] - w["top"]))]
        if d is not None:
            sueltas.setdefault((d, fs[0]), []).append(w)
    for (d, f), ws in sueltas.items():
        lin = _lineas_de(ws)
        if lin and not all(norm(x) in ("recreo", "") for x in lin):
            casillas.append((d, [f], lin))
    return {"cabecera": cabecera, "texto": texto, "grupos": grupos, "filas": filas, "casillas": casillas}


def _junta_espaciado(l):
    """Peñalara a veces separa las letras al estrechar el texto: «1 S S C S 0 1» → «1SSCS01», «A u la B 10 8» → «Aula B108»."""
    toks = l.split()
    if len(toks) >= 4 and sum(len(t) <= 2 for t in toks) >= len(toks) * 0.7:
        junto = "".join(toks)
        m = re.match(r"^(Aula)(.+)$", junto, flags=re.I)
        return f"{m.group(1)} {m.group(2)}" if m else junto
    return l


def leer_casilla(lineas, grupos_pagina=()):
    """Líneas de una casilla → {tipo: clase|guardia|otra, grupo, aula, materia, texto} o None."""
    lineas = [_junta_espaciado(l) for l in lineas if l and norm(l) != "recreo"]
    if not lineas:
        return None
    plano = " · ".join(lineas)
    grupos, aula, materia = [], "", ""
    for l in lineas:
        tokens = [t for t in re.split(r"[\s,;+]+", l.strip()) if t]
        if tokens and all(t in grupos_pagina or RE_GRUPO.match(t) for t in tokens):
            grupos += [t for t in tokens if t not in grupos]
        elif re.match(r"^aula\b", norm(l)):
            aula = re.sub(r"^\s*aula\s*", "", l, flags=re.I).strip()
        elif grupos and not aula:                   # debajo del grupo va el aula, con «Aula» delante o sin él (C201, E022_GB)
            aula = l.strip()
        elif not materia:
            materia = l
    if grupos:
        return {"tipo": "clase", "grupo": " + ".join(grupos), "aula": aula[:40], "materia": materia[:40], "texto": plano[:120]}
    if any(re.search(r"\bGUARDIA\b", l) for l in lineas):          # «GUARDIA · Biblioteca -B-», «PlaHorGe GUARDIA» (recreo)
        lugar = " ".join(re.sub(r"\bGUARDIA\b", "", l).strip() for l in lineas).strip()
        return {"tipo": "guardia", "grupo": "", "aula": lugar[:40], "materia": "", "texto": plano[:120]}
    return {"tipo": "otra", "grupo": "", "aula": aula[:40], "materia": "", "texto": plano[:120]}


# ====================================================================== sesiones del centro sacadas del PDF
def sesiones_del_pdf(contenido: bytes) -> dict:
    """Las filas de hora de todas las páginas → sesiones para el paso 1 (sin guardar). Turno: tarde las que empiezan a
    las 15:00 o después (se puede cambiar en la tabla antes de confirmar)."""
    try:
        import pdfplumber
        pdf = pdfplumber.open(io.BytesIO(contenido))
    except ImportError:
        raise ValueError("Falta la librería para leer PDF (pdfplumber)")
    except Exception:
        raise ValueError("No se puede abrir el archivo: comprueba que es un PDF")
    filas, paginas = {}, 0
    with pdf:
        for page in pdf.pages:
            try:
                p = leer_pagina(page)
            except Exception:
                p = None
            if not p:
                continue
            paginas += 1
            for f in p["filas"]:
                k = (f["ini"], f["fin"])
                x = filas.setdefault(k, {"recreo": False, "veces": 0})
                x["recreo"] |= f["recreo"]
                x["veces"] += 1
    if not filas:
        raise ValueError("No se ha encontrado ninguna fila de horas. ¿Es el PDF «Horario semanal: Profesores» de Peñalara?")
    orden = sorted(filas, key=lambda k: _min(k[0]))
    hay_tarde = any(k[0] >= "15:00" for k in orden)
    out, n = [], {"M": 0, "T": 0}
    nrec = {"M": 0, "T": 0}
    for k in orden:
        x = filas[k]
        turno = "T" if k[0] >= "15:00" else "M"
        suf = " T" if turno == "T" and hay_tarde else ""
        if x["recreo"]:
            nrec[turno] += 1
            nombre = f"Recreo{' ' + str(nrec[turno]) if nrec[turno] > 1 else ''}{suf}"
        else:
            n[turno] += 1
            nombre = f"{n[turno]}ª{suf}"
        out.append({"nombre": nombre, "inicio": k[0], "fin": k[1], "turno": turno, "tipo": "recreo" if x["recreo"] else "clase"})
    # dos filas que se pisan (cosas raras del PDF): se queda la más frecuente
    limpio = []
    for f in out:
        if limpio and f["inicio"] < limpio[-1]["fin"]:
            a, b = filas[(limpio[-1]["inicio"], limpio[-1]["fin"])]["veces"], filas[(f["inicio"], f["fin"])]["veces"]
            if b > a:
                limpio[-1] = f
            continue
        limpio.append(f)
    return {"sesiones": limpio, "paginas": paginas}


# ====================================================================== profesorado sacado del PDF
RE_CUERPO = re.compile(r"^(profesores|catedraticos|maestros|cuerpo)\b")


def profesores_del_pdf(contenido: bytes) -> dict:
    """Lista del profesorado con la cabecera de cada página («0173-D-Santiago Martinez Costas - Educación Física…»).
    Si una página es compartida, el primero se queda el código y los demás llevan B, C… detrás (1115, 1115B).
    → {"profesores": [{codigo, nombre, departamento, pagina}], "sin_cabecera": [páginas], "paginas": n}"""
    try:
        import pdfplumber
    except ImportError:
        raise ValueError("Falta la librería para leer PDF (pdfplumber). Cierra TrigoTV, ejecuta herramientas\\instalar_dependencias.bat y vuelve a abrirlo")
    try:
        pdf = pdfplumber.open(io.BytesIO(contenido))
    except Exception:
        raise ValueError("No se puede abrir el archivo: comprueba que es un PDF")
    lista, por_codigo, por_nombre, sin_cabecera, sin_nombre = [], {}, {}, [], []
    with pdf:
        n_pag = len(pdf.pages)
        for num, page in enumerate(pdf.pages, 1):
            texto = page.extract_text() or ""
            linea = next((l.strip() for l in texto.splitlines()[:15] if RE_CABECERA.match(l.strip())), "")
            cab = leer_cabecera(linea)
            if not cab or not cab["nombres"]:
                sin_cabecera.append(num)
                continue
            base = re.sub(r"[^0-9A-Z]", "", cab["codigo"].upper())[:7]
            nombres = [n for n in cab["nombres"] if len(_tokens(n)) >= 2 and not RE_CUERPO.match(norm(n))]
            if not nombres:                             # «206E-V-PT4», «2258-D-L.SIG-?????»: plaza sin nombre (vacante)
                sin_nombre.append({"pagina": num, "codigo": cab["codigo"], "texto": linea[:80]})
                continue
            for i, nombre in enumerate(nombres):
                if "," in nombre:                       # «Leon Valle, Ángela» → «Ángela Leon Valle»
                    ap, _, no = nombre.partition(",")
                    nombre = f"{no.strip()} {ap.strip()}"
                nombre = " ".join(nombre.split())
                clave = norm(nombre)
                if clave in por_nombre:                 # la misma persona en otra página
                    continue
                codigo = base + ("" if i == 0 else "BCDEFGH"[i - 1])
                letra = 0
                while codigo in por_codigo:             # mismo código con otro nombre: se le pone letra
                    codigo = base + "BCDEFGH"[letra]
                    letra += 1
                prof = {"codigo": codigo, "nombre": nombre, "departamento": cab["departamento"], "pagina": num}
                lista.append(prof)
                por_codigo[codigo] = prof
                por_nombre[clave] = prof
    if not lista:
        raise ValueError("No se ha encontrado ningún profesor. ¿Es el PDF «Horario semanal: Profesores» de Peñalara?")
    return {"profesores": lista, "sin_cabecera": sin_cabecera, "sin_nombre": sin_nombre, "paginas": n_pag}


# ====================================================================== el PDF entero
def leer_pdf(contenido: bytes, profesores: dict, franjas: list) -> dict:
    """profesores = {código: nombre}; franjas = sesiones del centro. Devuelve {horarios: {código: [entradas]}, …}."""
    try:
        import pdfplumber
    except ImportError:
        raise ValueError("Falta la librería para leer PDF (pdfplumber). Cierra TrigoTV, ejecuta herramientas\\instalar_dependencias.bat y vuelve a abrirlo")
    try:
        pdf = pdfplumber.open(io.BytesIO(contenido))
    except Exception:
        raise ValueError("No se puede abrir el archivo: comprueba que es un PDF")
    horarios, avisos, sin_reconocer, paginas_de, compartidas = {}, [], [], {}, []
    sin_sesion = {}                                  # «15:05–16:00» → páginas con casillas en esa fila
    choques = []
    with pdf:
        n_pag = len(pdf.pages)
        if not n_pag:
            raise ValueError("El PDF no tiene páginas")
        for num, page in enumerate(pdf.pages, 1):
            try:
                p = leer_pagina(page)
            except Exception:
                p = None
            if not p:
                txt = (page.extract_text() or "").strip()
                sin_reconocer.append({"pagina": num, "texto": "(página sin texto: ¿es un PDF escaneado?)" if not txt else
                                      "no tiene la cuadrícula de Lunes a Viernes de Peñalara: " + txt.splitlines()[0][:60]})
                continue
            cab = leer_cabecera(p["cabecera"])
            codigos = _quien(cab, p["texto"], profesores)
            if not codigos:
                sin_reconocer.append({"pagina": num, "texto": (p["cabecera"] or "sin cabecera")[:90]})
                continue
            if cab and len(cab["nombres"]) > 1:
                compartidas.append((num, [profesores[c] for c in codigos], cab["nombres"]))
            fr_fila = []
            for f in p["filas"]:
                fr = franja_de(f"{f['ini']} {f['fin']}", franjas)
                fr_fila.append(fr)
            for d, fs, lineas in p["casillas"]:
                e = leer_casilla(lineas, p["grupos"])
                if not e:
                    continue
                for i in fs:
                    fr = fr_fila[i]
                    if not fr:
                        sin_sesion.setdefault(f"{p['filas'][i]['ini']}–{p['filas'][i]['fin']}", set()).add(num)
                        continue
                    for c in codigos:
                        ent = horarios.setdefault(c, {})
                        previa = ent.get((d, fr))
                        if previa and previa["texto"] != e["texto"]:
                            if previa["tipo"] == "clase" and e["tipo"] != "clase":
                                continue            # se queda la clase
                            if e["tipo"] == "clase" and previa["tipo"] == "clase":
                                choques.append(f"{profesores[c]}, {DIAS[d]} {fr}")
                        ent[(d, fr)] = {**e, "dia": d, "franja": fr}
            for c in codigos:
                paginas_de.setdefault(c, []).append(num)
    if sin_sesion:
        lista = ", ".join(f"{h} (págs. {', '.join(map(str, sorted(ps)[:4]))}{'…' if len(ps) > 4 else ''})"
                          for h, ps in sorted(sin_sesion.items(), key=lambda x: _min(x[0].split("–")[0])))
        avisos.append(f"⚠ Estas horas del PDF no coinciden con ninguna sesión del centro y sus casillas NO se han leído: {lista}. "
                      "Añádelas en el paso 1 (si hay turno de tarde, elige «Mañana y tarde») y vuelve a subir el PDF.")
    for num, quienes, en_pdf in compartidas:
        if len(quienes) == len(en_pdf):
            avisos.append(f"Página {num}: horario compartido por {' y '.join(quienes)}. Se ha puesto a los {len(quienes)}.")
        else:
            avisos.append(f"Página {num}: horario compartido por {' y '.join(en_pdf)}, pero solo está en la lista "
                          f"{' y '.join(quienes) or 'nadie'}. Añade a los demás en el paso 2 y vuelve a subir el PDF.")
    if choques:
        avisos.append(f"Hay {len(choques)} horas con dos clases distintas para la misma persona (por ejemplo {choques[0]}): "
                      "se ha guardado la última. Revísalo en su horario.")
    orden = {f["nombre"]: i for i, f in enumerate(franjas)}
    out = {c: sorted(v.values(), key=lambda e: (e["dia"], orden.get(e["franja"], 99))) for c, v in horarios.items()}
    for c, ps in paginas_de.items():
        if len(ps) > 1:
            avisos.append(f"{profesores[c]} sale en varias páginas ({', '.join(map(str, ps))}): se han juntado")
    sin_horario = sorted((n for c, n in profesores.items() if c not in out), key=norm)
    return {"horarios": out, "paginas": n_pag, "avisos": avisos, "sin_reconocer": sin_reconocer, "sin_horario": sin_horario,
            "sin_sesion": sorted(sin_sesion, key=lambda h: _min(h.split("–")[0])),
            "resumen": {c: {"clases": sum(e["tipo"] == "clase" for e in v), "guardias": sum(e["tipo"] == "guardia" for e in v),
                            "otras": sum(e["tipo"] == "otra" for e in v)} for c, v in out.items()}}


# ====================================================================== cuadrante de guardias sacado del horario
LETRAS = "LMXJV"


def _clave_guardia(e, recreos):
    if e["franja"] in recreos:
        return "recreo"
    return "l:" + norm(e.get("aula") or "guardia").strip()


def tipos_de_guardia(profesores_horario: dict, franjas: list) -> list:
    """Las clases de guardia que hay en el horario: [{clave, etiqueta, n, profesores}]. Las del recreo van aparte;
    las demás se separan por el sitio que pone Peñalara («SEC-FP - Guardias», «Biblioteca -B-»…)."""
    recreos = {f["nombre"] for f in franjas if f.get("tipo") == "recreo"}
    tipos = {}
    for c, ents in profesores_horario.items():
        for e in ents:
            if e.get("tipo") != "guardia":
                continue
            k = _clave_guardia(e, recreos)
            t = tipos.setdefault(k, {"clave": k, "etiqueta": "Guardias de recreo" if k == "recreo" else (e.get("aula") or "Guardia"),
                                     "n": 0, "profesores": set()})
            t["n"] += 1
            t["profesores"].add(c)
    out = [{**t, "profesores": len(t["profesores"])} for t in tipos.values()]
    return sorted(out, key=lambda t: (t["clave"] == "recreo", -t["n"]))


def cuadrante_de_guardias(profesores_horario: dict, franjas: list, claves) -> dict:
    """{"L": {"1ª": [códigos]}, …} con las guardias del horario de los tipos elegidos."""
    recreos = {f["nombre"] for f in franjas if f.get("tipo") == "recreo"}
    nombres = {f["nombre"] for f in franjas}
    claves = set(claves or [])
    cuad = {d: {} for d in LETRAS}
    for c, ents in profesores_horario.items():
        for e in ents:
            if e.get("tipo") != "guardia" or e["franja"] not in nombres or not (0 <= e["dia"] < 5):
                continue
            if _clave_guardia(e, recreos) not in claves:
                continue
            lista = cuad[LETRAS[e["dia"]]].setdefault(e["franja"], [])
            if c not in lista:
                lista.append(c)
            if "bibliot" in norm(e.get("aula") or ""):          # guardia de biblioteca (no de aula)
                cuad.setdefault("lugar", {}).setdefault(LETRAS[e["dia"]], {}).setdefault(e["franja"], {})[c] = "Biblioteca"
    return cuad


# ====================================================================== guardado
class Horario:
    """horario.json: {cargado, archivo, por, profesores: {código: [entradas]}}. Lo leído del PDF queda «pendiente»
    hasta que jefatura lo revisa y pulsa Guardar."""

    def __init__(self, carpeta: Path):
        self.ruta = carpeta / "horario.json"
        self.lock = threading.Lock()
        try:
            self.datos = json.loads(self.ruta.read_text(encoding="utf-8"))
        except Exception:
            self.datos = {"profesores": {}}
        self.pendiente = None                  # lo último leído, sin guardar
        self.ruta_pdf = carpeta / "horario_penalara.pdf"     # el PDF de Peñalara: se sube una vez y sirve para los pasos 1, 2 y 3
        self.ruta_pdf_info = carpeta / "horario_penalara.json"

    def guardar_pdf(self, contenido: bytes, nombre: str):
        tmp = self.ruta_pdf.with_suffix(".tmp")
        tmp.write_bytes(contenido)
        tmp.replace(self.ruta_pdf)
        self.ruta_pdf_info.write_text(json.dumps({"archivo": Path(nombre).name, "subido": datetime.now().strftime("%Y-%m-%d %H:%M")},
                                                 ensure_ascii=False), encoding="utf-8")

    def pdf_guardado(self):
        """(contenido, nombre) del último PDF de Peñalara subido, o (None, "")."""
        try:
            info = json.loads(self.ruta_pdf_info.read_text(encoding="utf-8"))
            return self.ruta_pdf.read_bytes(), info.get("archivo", "horario.pdf")
        except Exception:
            return None, ""

    def info_pdf(self) -> dict:
        try:
            return json.loads(self.ruta_pdf_info.read_text(encoding="utf-8")) if self.ruta_pdf.exists() else {}
        except Exception:
            return {}

    def leer(self, contenido, nombre, profesores, franjas):
        if len(contenido) > MAX_PDF:
            raise ValueError("El PDF supera los 40 MB")
        r = leer_pdf(contenido, profesores, franjas)
        if not r["horarios"]:
            raise ValueError("No se ha encontrado el horario de ningún profesor de la lista. ¿Es el PDF de horarios del profesorado "
                             "y están cargados los profesores (Profesorado › Profesores y PIN)?")
        self.pendiente = {"archivo": Path(nombre).name, **r}
        return self.pendiente

    def guardar_pendiente(self, autor):
        if not self.pendiente:
            raise ValueError("No hay ningún horario leído para guardar: sube el PDF otra vez")
        with self.lock:
            self.datos = {"cargado": datetime.now().strftime("%Y-%m-%d %H:%M"), "archivo": self.pendiente["archivo"], "por": autor,
                          "profesores": self.pendiente["horarios"], "sin_sesion": self.pendiente.get("sin_sesion", [])}
            self._escribir()
            self.pendiente = None
        return self.datos

    def borrar(self):
        with self.lock:
            self.datos = {"profesores": {}}
            self._escribir()

    def _escribir(self):
        tmp = self.ruta.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.datos, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.ruta)

    def hay(self) -> bool:
        return bool(self.datos.get("profesores"))

    def del_profesor(self, codigo):
        return self.datos.get("profesores", {}).get(codigo, [])

    def clases(self, codigo, dia: int, franja=None) -> list:
        """Las clases (con grupo) de ese profesor ese día de la semana (0 = lunes), o en esa franja."""
        return [e for e in self.del_profesor(codigo)
                if e["dia"] == dia and e["tipo"] == "clase" and (franja is None or e["franja"] == franja)]

    def renombrar(self, antes, despues):
        with self.lock:
            p = self.datos.get("profesores", {})
            if antes in p:
                p[despues] = p.pop(antes)
                self._escribir()


class HorarioEfectivo:
    """El horario visto «con sustituciones»: el sustituto tiene el horario de su titular mientras dura la sustitución.
    Lo usan las huelgas (quién tiene clase a esta hora) y el rellenado de ausencias."""

    def __init__(self, horario, titular_de):
        self.h, self.titular_de = horario, titular_de        # titular_de(código, fecha=None) → código del titular o None

    def __getattr__(self, k):
        return getattr(self.h, k)

    def _fuente(self, codigo, fecha=None):
        return (self.titular_de(codigo, fecha) or codigo) if not self.h.del_profesor(codigo) else codigo

    def del_profesor(self, codigo, fecha=None):
        return self.h.del_profesor(self._fuente(codigo, fecha))

    def clases(self, codigo, dia: int, franja=None, fecha=None) -> list:
        return self.h.clases(self._fuente(codigo, fecha), dia, franja)
