"""
Informe mensual del parte de guardias y gráfica resumen.

- grafica_svg(): barras horizontales, una por profesor: grupos a los que ha ido (barra, color según su
  carita) frente a los que le tocaban (marca vertical). Se eligen barras y no una tarta porque se comparan
  muchos profesores entre sí y contra su parte justa; una tarta de 15 porciones no se puede leer.
- informe_html(): página A4 imprimible con los totales del mes, la tabla por profesor y la gráfica al final.
"""
import html
from datetime import date, timedelta

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
ESTADO = {"feliz": "#0ca30c", "neutra": "#fab219", "enfadada": "#d03b3b"}      # paleta de estado
TEXTO_CARA = {"feliz": "va a su parte o más", "neutra": "va a menos de su parte", "enfadada": "no va a ninguno"}
TINTA, SUAVE, REJILLA, FONDO = "#1d2b3f", "#5c6b80", "#e4e8ee", "#fcfcfb"
FUENTE = "'Segoe UI', Roboto, Helvetica, Arial, sans-serif"


def cara_svg(tipo: str, x: float, y: float, tam: float = 18) -> str:
    """Carita (feliz / neutra / enfadada) en (x, y) esquina superior izquierda."""
    color = {"feliz": "#3fb37f", "neutra": "#f2b134", "enfadada": "#e05a5a"}.get(tipo, "#f2b134")
    boca = {"feliz": '<path d="M7.3 14.2q4.7 5 9.4 0" fill="none" stroke="#1b1b1b" stroke-width="1.8" stroke-linecap="round"/>',
            "enfadada": '<path d="M7.5 17.3q4.5-4.4 9 0M6.2 7l3.8 1.6M17.8 7L14 8.6" fill="none" stroke="#1b1b1b" stroke-width="1.8" stroke-linecap="round"/>'
            }.get(tipo, '<path d="M8 15.5h8" stroke="#1b1b1b" stroke-width="1.8" stroke-linecap="round"/>')
    return (f'<g transform="translate({x:.1f} {y:.1f}) scale({tam / 24:.3f})"><circle cx="12" cy="12" r="11" fill="{color}"/>'
            f'<circle cx="8.6" cy="10" r="1.5" fill="#1b1b1b"/><circle cx="15.4" cy="10" r="1.5" fill="#1b1b1b"/>{boca}</g>')


def _num(v) -> str:
    return (f"{v:.1f}".rstrip("0").rstrip(".") if isinstance(v, float) else str(v)).replace(".", ",")


def _grupos(v) -> str:
    return f"{_num(v)} grupo" + ("" if v == 1 else "s")


def _veredicto(f) -> str:
    """Frase que explica la carita con palabras."""
    cub, esp = f["cubiertos"], f["esperado"]
    dif = round(cub - esp, 1)
    if f["cara"] == "feliz":
        return "Ha hecho justo su parte" if dif < 0.3 else f"Ha hecho su parte y {_grupos(dif)} más"
    if f["cara"] == "enfadada":
        return "No ha ido a ningún grupo"
    if cub == 0:
        return "Aún no le ha tocado ninguno" if esp < 0.3 else "Todavía no ha tenido ocasión"
    falta = round(esp - cub, 1)
    return f"Le {'falta' if falta == 1 else 'faltan'} {_grupos(falta)} para su parte"


def _titulo_hallazgo(filas) -> str:
    n = {t: sum(1 for f in filas if f["cara"] == t) for t in ESTADO}
    sin_ocasion = sum(1 for f in filas if f["cara"] == "neutra" and f["cubiertos"] == 0)
    debajo = n["neutra"] - sin_ocasion
    trozos = []
    if n["feliz"]:
        trozos.append(f"{n['feliz']} {'ha' if n['feliz'] == 1 else 'han'} hecho su parte")
    if debajo:
        trozos.append(f"{debajo} {'va' if debajo == 1 else 'van'} por debajo")
    if sin_ocasion:
        trozos.append(f"{sin_ocasion} aún sin ocasión")
    if n["enfadada"]:
        trozos.append(f"{n['enfadada']} no {'ha' if n['enfadada'] == 1 else 'han'} ido a ningún grupo")
    if not trozos:
        return "Grupos atendidos por cada profesor"
    frase = ", ".join(trozos[:-1]) + " y " + trozos[-1] if len(trozos) > 1 else trozos[0]
    return f"De {len(filas)} profesor{'es' if len(filas) != 1 else ''} de guardia: {frase}"


def grafica_svg(filas: list, periodo: str = "", ancho: int = 760) -> str:
    """Una ficha por profesor con dos barras que se leen solas:
       «Fue a» (grupos a los que fue, del color de su carita) y «Le tocaban» (su parte justa, en gris),
       más una frase que lo resume («Le faltan 2 grupos para su parte»). filas: [{nombre, cubiertos, esperado, cara, asignadas}]."""
    e = html.escape
    filas = [f for f in filas if f.get("asignadas", 0) > 0 or f.get("cubiertos", 0) > 0]
    if not filas:
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ancho} 90" font-family="{FUENTE}" role="img" aria-label="Sin datos">'
                f'<rect width="{ancho}" height="90" rx="10" fill="{FONDO}"/><text x="24" y="40" font-size="15" font-weight="600" fill="{TINTA}">Grupos atendidos por cada profesor</text>'
                f'<text x="24" y="66" font-size="13" fill="{SUAVE}">Todavía no hay guardias registradas en este periodo.</text></svg>')
    orden = {"feliz": 0, "neutra": 1, "enfadada": 2}
    filas = sorted(filas, key=lambda f: (orden.get(f["cara"], 1), -(f["cubiertos"] - f["esperado"]), f["nombre"].lower()))
    GRIS = "#b3bcc9"
    x0, x1 = 132, ancho - 120                              # zona de barras; a la derecha, el número
    maximo = max(max(f["cubiertos"] for f in filas), max(f["esperado"] for f in filas), 1)
    X = lambda v: (x1 - x0) * v / maximo
    titulo = _titulo_hallazgo(filas)
    lineas = [titulo]
    if len(titulo) > 64 and ": " in titulo:                 # título largo: en dos líneas
        c = titulo.index(": ")
        lineas = [titulo[:c + 1], titulo[c + 2:][:1].upper() + titulo[c + 3:]]
    extra = 24 * (len(lineas) - 1)
    cab, alto_f = 118 + extra, 84
    alto = cab + alto_f * len(filas) + 16
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ancho} {alto}" font-family="{FUENTE}" role="img" aria-label="{e(titulo)}">',
         f'<rect width="{ancho}" height="{alto}" rx="10" fill="{FONDO}"/>',
         "".join(f'<text x="24" y="{34 + 24 * k}" font-size="17" font-weight="700" fill="{TINTA}">{e(t)}</text>' for k, t in enumerate(lineas)),
         f'<text x="24" y="{56 + extra}" font-size="12.5" fill="{SUAVE}">Grupos sin profesor a los que fue cada uno, comparados con su parte justa'
         f'{(" · " + e(periodo)) if periodo else ""}</text>']
    # leyenda: qué es cada barra
    ly = 86 + extra
    p.append(f'<rect x="24" y="{ly - 11}" width="11" height="12" rx="2" fill="{ESTADO["feliz"]}"/>'
             f'<rect x="36" y="{ly - 11}" width="11" height="12" rx="2" fill="{ESTADO["neutra"]}"/>'
             f'<rect x="48" y="{ly - 11}" width="11" height="12" rx="2" fill="{ESTADO["enfadada"]}"/>'
             f'<text x="66" y="{ly}" font-size="12.5" fill="{TINTA}"><tspan font-weight="700">Fue a</tspan>: grupos que atendió (verde si hizo su parte, amarillo si se quedó corto, rojo si ninguno)</text>')
    p.append(f'<rect x="24" y="{ly + 9}" width="35" height="12" rx="2" fill="{GRIS}"/>'
             f'<text x="66" y="{ly + 20}" font-size="12.5" fill="{TINTA}"><tspan font-weight="700">Le tocaban</tspan>: su parte justa de los grupos sin profesor</text>')
    for i, f in enumerate(filas):
        y = cab + i * alto_f
        color = ESTADO.get(f["cara"], ESTADO["neutra"])
        ayuda = f'{f["nombre"]}: fue a {_grupos(f["cubiertos"])}; le tocaban {_grupos(f["esperado"])}. {_veredicto(f)}.'
        p.append(f'<g><title>{e(ayuda)}</title>')
        p.append(f'<rect x="12" y="{y - 2}" width="{ancho - 24}" height="{alto_f - 6}" rx="8" fill="{"#ffffff" if i % 2 == 0 else FONDO}" stroke="{REJILLA}"/>')
        p.append(cara_svg(f["cara"], 24, y + 6, 20))
        nombre = f["nombre"] if len(f["nombre"]) <= 34 else f["nombre"][:33] + "…"
        p.append(f'<text x="52" y="{y + 21}" font-size="14.5" font-weight="700" fill="{TINTA}">{e(nombre)}</text>')
        p.append(f'<text x="{ancho - 28}" y="{y + 21}" font-size="13" fill="{TINTA}" text-anchor="end">{e(_veredicto(f))}</text>')
        for k, (etq, valor, col) in enumerate((("Fue a", f["cubiertos"], color), ("Le tocaban", f["esperado"], GRIS))):
            by = y + 36 + k * 20
            p.append(f'<text x="{x0 - 10}" y="{by + 11}" font-size="12" fill="{SUAVE}" text-anchor="end">{etq}</text>')
            p.append(f'<rect x="{x0}" y="{by}" width="{x1 - x0}" height="14" rx="4" fill="{REJILLA}" opacity=".45"/>')
            if valor > 0:
                w = max(X(valor), 6)
                p.append(f'<rect x="{x0}" y="{by}" width="{w:.1f}" height="14" rx="4" fill="{col}"/>')
            p.append(f'<text x="{x1 + 10}" y="{by + 11.5}" font-size="12.5" fill="{TINTA}"{" font-weight=\"700\"" if k == 0 else ""}>{_grupos(valor)}</text>')
        p.append('</g>')
    p.append('</svg>')
    return "".join(p)


def barra_grupos_svg(cubiertos: int, sin_cubrir: int, ancho: int = 760) -> str:
    """Grupos sin profesor del periodo: cuántos se atendieron y cuántos se quedaron sin nadie."""
    total = cubiertos + sin_cubrir
    if not total:
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ancho} 64" font-family="{FUENTE}" role="img" aria-label="Sin grupos sin profesor">'
                f'<rect width="{ancho}" height="64" rx="10" fill="{FONDO}"/><text x="24" y="38" font-size="14" fill="{TINTA}">'
                f'No hubo grupos sin profesor en este periodo.</text></svg>')
    titulo = (f"Se atendieron los {total} grupos que se quedaron sin profesor" if not sin_cubrir else
              f"De {total} grupos sin profesor, {cubiertos} se atendieron y {sin_cubrir} se quedaron solos")
    x0, x1, y = 24, ancho - 24, 52
    wa = (x1 - x0) * cubiertos / total
    pa = round(100 * cubiertos / total)
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ancho} 118" font-family="{FUENTE}" role="img" aria-label="{html.escape(titulo)}">',
         f'<rect width="{ancho}" height="118" rx="10" fill="{FONDO}"/>',
         f'<text x="24" y="32" font-size="16" font-weight="700" fill="{TINTA}">{html.escape(titulo)}</text>']

    def tramo(x, w, color, texto, pct, oscuro):
        r = [f'<rect x="{x:.1f}" y="{y}" width="{max(w, 6):.1f}" height="34" rx="5" fill="{color}"/>']
        if w > 150:                                    # cabe dentro
            r.append(f'<text x="{x + 14:.1f}" y="{y + 22}" font-size="14" font-weight="700" fill="{"#0b0b0b" if oscuro else "#ffffff"}">{texto}</text>')
        r.append(f'<text x="{x:.1f}" y="{y + 54}" font-size="12.5" fill="{SUAVE}">{pct} %{"" if w > 150 else " · " + texto}</text>')
        return "".join(r)
    if cubiertos:
        p.append(tramo(x0, wa - (3 if sin_cubrir else 0), ESTADO["feliz"], f"{cubiertos} atendido{'s' if cubiertos != 1 else ''}", pa, False))
    if sin_cubrir:
        p.append(tramo(x0 + wa, x1 - x0 - wa, ESTADO["enfadada"], f"{sin_cubrir} sin cubrir", 100 - pa, False))
    p.append('</svg>')
    return "".join(p)


def periodo_mes(mes: str) -> tuple:
    """«2026-11» → ('2026-11-01', '2026-11-30', 'noviembre de 2026')."""
    a, m = (int(x) for x in mes.split("-"))
    ini = date(a, m, 1)
    fin = (date(a + (m == 12), m % 12 + 1, 1) - timedelta(days=1))
    return ini.isoformat(), fin.isoformat(), f"{MESES[m - 1]} de {a}"


def mes_anterior(hoy: date) -> str:
    d = hoy.replace(day=1) - timedelta(days=1)
    return f"{d.year}-{d.month:02d}"


def filas_profesores(parte, datos) -> list:
    vacio = {"asignadas": 0, "firmadas": 0, "oportunidades": 0, "esperado": 0.0, "cubiertos": 0, "cara": "neutra"}
    filas = [{"codigo": c, "nombre": p["nombre"], **datos["profesores"].get(c, vacio)} for c, p in parte.profesores.items()]
    return sorted(filas, key=lambda x: (x["asignadas"] == 0, ["feliz", "neutra", "enfadada"].index(x["cara"]),
                                        -x["cubiertos"], x["nombre"].lower()))


def informe_html(parte, mes: str, centro: str = "IES Felipe Trigo", generado: str = "") -> str:
    e = html.escape
    desde, hasta, nombre_mes = periodo_mes(mes)
    d = parte.calcular(desde, hasta)
    t = d["totales"]
    filas = filas_profesores(parte, d)
    con_datos = [f for f in filas if f["asignadas"] or f["cubiertos"]]
    pct = lambda a, b: f"{round(100 * a / b)} %" if b else "–"

    def tile(titulo, valor, pie, color):
        return (f'<div class="tile" style="border-top-color:{color}"><div class="t">{e(titulo)}</div>'
                f'<div class="v">{valor}</div><div class="p">{pie}</div></div>')
    tiles = "".join([
        tile("Días con parte", t["dias"], "días lectivos en que se firmó", "#3a7bd5"),
        tile("Horas de guardia", t["horas"], f'{t["firmadas"]} firmadas · {pct(t["firmadas"], t["horas"])}', "#1f3354"),
        tile("Ausencias apuntadas", t["ausencias"], "profesor × día", "#8e44ad"),
        tile("Grupos sin profesor", t["grupos"], f'{t["cubiertos"]} atendidos · {t["sin_cubrir"]} sin cubrir',
             ESTADO["enfadada"] if t["sin_cubrir"] else ESTADO["feliz"]),
    ])
    filas_html = []
    for f in con_datos:
        firm = f'{f["firmadas"]} / {f["asignadas"]}'
        clase = ' class="mal"' if f["asignadas"] and f["firmadas"] < f["asignadas"] else ""
        filas_html.append(
            f'<tr><td><svg width="18" height="18" viewBox="0 0 18 18">{cara_svg(f["cara"], 0, 0, 18)}</svg></td>'
            f'<td>{e(f["nombre"])}</td><td class="n"{clase}>{firm}</td><td class="n">{f["oportunidades"]}</td>'
            f'<td class="n">{_num(f["esperado"])}</td><td class="n"><b>{f["cubiertos"]}</b></td>'
            f'<td class="n">{d["ausencias"].get(f["codigo"], 0)}</td></tr>')
    sin_datos = len(filas) - len(con_datos)
    sin_cubrir = "".join(
        f'<tr><td>{date.fromisoformat(x["fecha"]):%d/%m}</td><td>{e(x["franja"])}</td><td>{e(x["grupo"] or "—")}</td>'
        f'<td>{e(x["aula"] or "")}</td><td>{e(x["ausente"])}</td></tr>' for x in d["sin_cubrir"])
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Informe de guardias · {e(nombre_mes)}</title>
<style>
 @page {{ size: A4; margin: 14mm; }}
 body {{ font-family: {FUENTE}; color: {TINTA}; margin: 0 auto; max-width: 800px; padding: 18px; font-size: 10.5pt; background: #fff; }}
 .cab {{ background: #1f3354; color: #fff; border-radius: 12px; padding: 18px 22px; border-bottom: 6px solid #f2b134; }}
 .cab h1 {{ margin: 0; font-size: 21pt; }} .cab p {{ margin: 4px 0 0; color: #f2b134; font-weight: 600; }} .cab small {{ color: #c9d6ea; }}
 h2 {{ font-size: 13pt; color: #1f3354; border-left: 5px solid #f2b134; padding-left: 10px; margin: 22px 0 10px; break-after: avoid; }}
 .tiles {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-top: 16px; }}
 .tile {{ background: #f6f8fb; border-radius: 10px; padding: 10px 12px; border-top: 4px solid; }}
 .tile .t {{ font-size: 8.5pt; text-transform: uppercase; letter-spacing: .04em; color: {SUAVE}; }}
 .tile .v {{ font-size: 20pt; font-weight: 700; margin: 2px 0; }} .tile .p {{ font-size: 8.5pt; color: {SUAVE}; }}
 table {{ border-collapse: collapse; width: 100%; font-size: 9.8pt; }}
 th {{ background: #1f3354; color: #fff; text-align: left; padding: 6px 8px; font-weight: 600; }}
 td {{ border-bottom: 1px solid #e4e8ee; padding: 4px 8px; }} td.n, th.n {{ text-align: right; font-variant-numeric: tabular-nums; }}
 td.mal {{ color: #d03b3b; font-weight: 600; }} tr:nth-child(even) td {{ background: #f8fafc; }}
 tr {{ break-inside: avoid; }}
 .nota {{ color: {SUAVE}; font-size: 9pt; margin: 6px 0; }}
 .grafica svg {{ width: 100%; height: auto; display: block; }} .grafica {{ break-inside: avoid; }}
 .boton {{ font: inherit; padding: 6px 14px; margin-bottom: 12px; }}
 @media print {{ .no-imprimir {{ display: none; }} body {{ padding: 0; }} }}
</style></head><body>
<div class="no-imprimir"><button class="boton" onclick="window.print()">Imprimir / guardar en PDF</button></div>
<div class="cab"><h1>Informe de guardias</h1><p>{e(nombre_mes.capitalize())}</p><small>{e(centro)} · Parte digital de guardias (TrigoTV){' · generado el ' + e(generado) if generado else ''}</small></div>
<div class="tiles">{tiles}</div>
<h2>Grupos sin profesor</h2>
<div class="grafica">{barra_grupos_svg(t["cubiertos"], t["sin_cubrir"])}</div>
<h2>Resumen por profesor</h2>
<table><thead><tr><th></th><th>Profesor</th><th class="n">Firmadas</th><th class="n">Horas con grupos</th><th class="n">Le tocaban</th><th class="n">Grupos atendidos</th><th class="n">Días ausente</th></tr></thead>
<tbody>{''.join(filas_html) or '<tr><td colspan="7">No hay guardias registradas este mes.</td></tr>'}</tbody></table>
<p class="nota">«Firmadas»: horas de guardia firmadas de las que le tocaban (sin contar las horas en que faltaba). «Le tocaban»: su parte de los grupos sin profesor
(en cada hora, grupos ÷ profesores de guardia presentes).{f' {sin_datos} profesores no tuvieron guardias este mes.' if sin_datos else ''}</p>
<h2>Gráfica resumen</h2>
<div class="grafica">{grafica_svg(con_datos, nombre_mes)}</div>
<h2>Grupos que se quedaron sin cubrir</h2>
{'<table><thead><tr><th>Día</th><th>Hora</th><th>Grupo</th><th>Aula</th><th>Profesor ausente</th></tr></thead><tbody>' + sin_cubrir + '</tbody></table>' if sin_cubrir else '<p class="nota">Ninguno. Todos los grupos sin profesor fueron atendidos.</p>'}
</body></html>"""
