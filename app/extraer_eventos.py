#!/usr/bin/env python3
"""
Extrae los eventos de la agenda de Raíces (Principal.jsp / DetCalendario)
y los guarda como JSON limpio para el kiosko.

Uso:
    python3 extraer_eventos.py Principal.jsp datos/eventos.json

El .jsp contiene un FullCalendar con un bloque `events: [ {...}, ... ]`
donde las fechas vienen como `new Date(año, mes0, día[, h, m])`
(ojo: el mes empieza en 0, como en JavaScript).
"""
import json
import re
import sys
from datetime import datetime, date
from pathlib import Path

# ---------------------------------------------------------------- ajustes
# Tipos de evento que se publican en el kiosko (className de Raíces).
# La agenda es personal: revisa qué quieres mostrar en una pantalla pública.
CLASES_PUBLICAS = {
    "eventoFestivo",
    "eventoPrioridadAlta",
    "eventoPrioridadMedia",
    "eventoPrioridadBaja",
}
# Palabras que, si aparecen en el título, hacen que el evento NO se publique.
EXCLUIR_SI_CONTIENE = []          # p. ej. ["SUEÑO", "PERSONAL"]
# -------------------------------------------------------------------------

STR = r"'((?:\\.|[^'\\])*)'"
FECHA = r"new Date\(([^)]*)\)"

RE_EVENTO = re.compile(r"\{\s*title:.*?className:\s*'[^']*'\s*\}", re.S)
RE_CAMPOS = {
    "title": re.compile(r"title:\s*" + STR),
    "description": re.compile(r"description:\s*" + STR),
    "start": re.compile(r"start:\s*" + FECHA),
    "end": re.compile(r"end:\s*" + FECHA),
    "allDay": re.compile(r"allDay:\s*(true|false)"),
    "className": re.compile(r"className:\s*" + STR),
}

TIPOS = {
    "eventoFestivo": "festivo",
    "eventoPrioridadAlta": "alta",
    "eventoPrioridadMedia": "media",
    "eventoPrioridadBaja": "baja",
}


def js_date(args: str) -> datetime:
    """'2026, 10, 25, 11, 30' -> datetime(2026, 11, 25, 11, 30)"""
    n = [int(x) for x in args.replace(" ", "").split(",") if x]
    n += [0] * (5 - len(n))
    año, mes0, dia, h, m = n[:5]
    return datetime(año, mes0 + 1, dia, h, m)


def desescapar(s: str) -> str:
    return re.sub(r"\\(.)", r"\1", s).strip()


def extraer(html: str) -> list[dict]:
    bloque = re.search(r"events:\s*\[(.*?)\]\s*,\s*timeFormat", html, re.S)
    if not bloque:
        raise ValueError("No se encontró el bloque 'events: [...]' en el archivo")

    eventos = []
    for trozo in RE_EVENTO.findall(bloque.group(1)):
        c = {k: r.search(trozo) for k, r in RE_CAMPOS.items()}
        if not (c["title"] and c["start"]):
            continue
        clase = c["className"].group(1) if c["className"] else ""
        titulo = desescapar(c["title"].group(1))
        desc = desescapar(c["description"].group(1)) if c["description"] else ""
        ini = js_date(c["start"].group(1))
        fin = js_date(c["end"].group(1)) if c["end"] else ini
        todo_dia = c["allDay"] and c["allDay"].group(1) == "true"
        tipo = TIPOS.get(clase, "otro")

        # En los festivos el título siempre es "Festivo": el nombre útil está en la descripción
        if tipo == "festivo" and desc:
            titulo, desc = desc, ""

        eventos.append({
            "titulo": titulo,
            "descripcion": desc,
            "inicio": ini.date().isoformat() if todo_dia else ini.isoformat(timespec="minutes"),
            "fin": fin.date().isoformat() if todo_dia else fin.isoformat(timespec="minutes"),
            "todoElDia": bool(todo_dia),
            "tipo": tipo,
            "_clase": clase,
        })
    return eventos


def filtrar(eventos: list[dict]) -> list[dict]:
    salida, vistos = [], set()
    for e in eventos:
        if e["_clase"] not in CLASES_PUBLICAS:
            continue
        if any(p.lower() in e["titulo"].lower() for p in EXCLUIR_SI_CONTIENE):
            continue
        # Festivos: Raíces repite el mismo día con varias etiquetas
        # ("Vacaciones de Navidad" + "Natividad del Señor"...). Nos quedamos
        # con la más específica y sin duplicados.
        clave = (e["inicio"], e["titulo"]) if e["tipo"] != "festivo" else (e["inicio"], "festivo")
        if clave in vistos:
            if e["tipo"] == "festivo":
                previo = next(x for x in salida if x["tipo"] == "festivo" and x["inicio"] == e["inicio"])
                genericos = ("Vacaciones", "Día no lectivo")
                if previo["titulo"].startswith(genericos) and not e["titulo"].startswith(genericos):
                    previo["titulo"] = e["titulo"]
            continue
        vistos.add(clave)
        salida.append({k: v for k, v in e.items() if not k.startswith("_")})
    salida.sort(key=lambda e: e["inicio"])
    return salida


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    origen, destino = Path(sys.argv[1]), Path(sys.argv[2])
    html = origen.read_text(encoding="utf-8", errors="replace")
    eventos = filtrar(extraer(html))

    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_suffix(".tmp")
    tmp.write_text(json.dumps({
        "actualizado": datetime.now().isoformat(timespec="seconds"),
        "eventos": eventos,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(destino)  # escritura atómica: el kiosko nunca lee un JSON a medias
    print(f"{len(eventos)} eventos guardados en {destino}")


if __name__ == "__main__":
    main()
