"""
Puesta en marcha del curso, en cuatro pasos que van uno detrás de otro:

  1. Sesiones del centro (horas de clase y recreos; turno de mañana, de tarde o los dos).
  2. Profesorado (la lista y el PIN de cada uno).
  3. Horario de cada profesor (el PDF de Peñalara u otro programa).
  4. Cuadrante semanal de guardias (CSV o Excel): quién tiene guardia cada hora de cada día.

Cada paso se confirma. Al confirmar se guarda una «huella» de lo que había; si después cambia (por ejemplo,
se añade una sesión), el paso vuelve a quedar pendiente de confirmar y los siguientes quedan a la espera.
El horario y el cuadrante dependen de las sesiones, así que cambiar las sesiones también obliga a revisarlos.
"""
import hashlib
import json
import threading
from datetime import datetime
from pathlib import Path

PASOS = ["sesiones", "profesores", "horario", "cuadrante"]
TITULOS = {"sesiones": "Sesiones del centro", "profesores": "Profesorado", "horario": "Horario de cada profesor",
           "cuadrante": "Cuadrante de guardias"}
DIAS = "LMXJV"


def _h(obj) -> str:
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


class Puesta:
    def __init__(self, carpeta: Path, servidor):
        """«servidor» tiene .guardias, .parte y .horario (se miran cada vez: cargar una copia los sustituye)."""
        self.ruta = carpeta / "puesta.json"
        self.s = servidor
        self.lock = threading.Lock()
        try:
            self.datos = json.loads(self.ruta.read_text(encoding="utf-8"))
            if not isinstance(self.datos, dict):
                raise ValueError
        except Exception:
            self.datos = {}

    guardias = property(lambda self: self.s.guardias)
    parte = property(lambda self: self.s.parte)
    horario = property(lambda self: self.s.horario)

    # ---------------- huellas de lo que hay ahora
    def _huellas(self) -> dict:
        fr = [{k: f.get(k) for k in ("nombre", "inicio", "fin", "turno", "tipo")} for f in self.guardias.franjas]
        # los sustitutos no cuentan: ponerlos a mitad de curso no obliga a reconfirmar el profesorado
        prof = sorted((c, p.get("nombre", "")) for c, p in self.parte.profesores.items() if not p.get("sustituye"))
        hor = self.horario.datos.get("profesores") or {}
        cuad = {d: v for d, v in (self.parte.cuadrante or {}).items() if v}
        return {"sesiones": _h(fr), "profesores": _h(prof), "horario": _h([_h(fr), hor]) if hor else "",
                "cuadrante": _h([_h(fr), cuad]) if cuad else ""}

    def _resumen(self) -> dict:
        fr = self.guardias.franjas
        turnos = sorted({f.get("turno", "M") for f in fr})
        clases = [f for f in fr if f.get("tipo") != "recreo"]
        profes = self.parte.profesores
        sin_pin = sorted((p.get("nombre", c) for c, p in profes.items() if not p.get("pin")), key=str.lower)
        hor = self.horario.datos.get("profesores") or {}
        sin_horario = sorted((p.get("nombre", c) for c, p in profes.items() if c not in hor and not p.get("sustituye")), key=str.lower)
        sobran = [c for c in hor if c not in profes]
        con_clases = sum(1 for c, ent in hor.items() if c in profes and any(e.get("tipo") == "clase" for e in ent))
        nombres_fr = {f["nombre"] for f in fr}
        huerfanas = sum(1 for ent in hor.values() for e in ent if e.get("franja") not in nombres_fr)
        # cuadrante: guardias por día, horas sin nadie, códigos que ya no son de nadie y sesiones que ya no existen
        cuad = self.parte.cuadrante or {}
        guardias = sum(len(v) for d in DIAS for v in (cuad.get(d) or {}).values())
        desconocidos = sorted({c for d in DIAS for v in (cuad.get(d) or {}).values() for c in v if c not in profes})
        cu_huerfanas = sum(1 for d in DIAS for f in (cuad.get(d) or {}) if f not in nombres_fr)
        sin_guardia, agrupado = [], []
        for f in clases:                          # agrupado por sesión: «6ª T (toda la semana)», «1ª (L, X)»
            dias = [d for d in DIAS if not (cuad.get(d) or {}).get(f["nombre"])]
            sin_guardia += dias
            if dias:
                agrupado.append(f"{f['nombre']} ({'toda la semana' if len(dias) == len(DIAS) else ', '.join(dias)})")
        por_prof = {}
        for d in DIAS:
            for v in (cuad.get(d) or {}).values():
                for c in v:
                    por_prof[c] = por_prof.get(c, 0) + 1
        return {
            "cuadrante": {"cargado": guardias > 0, "guardias": guardias, "profesores_con_guardia": len([c for c in por_prof if c in profes]),
                          "desconocidos": len(desconocidos), "huerfanas": cu_huerfanas,
                          "horas_sin_guardia": len(sin_guardia), "horas_sin_guardia_lista": agrupado[:24],
                          "horas_lectivas": len(clases) * len(DIAS)},
            "sesiones": {"total": len(fr), "clases": len(clases), "recreos": len(fr) - len(clases),
                         "turnos": turnos, "manana": sum(1 for f in clases if f.get("turno") == "M"),
                         "tarde": sum(1 for f in clases if f.get("turno") == "T"),
                         "desde": fr[0]["inicio"] if fr else "", "hasta": fr[-1]["fin"] if fr else ""},
            "profesores": {"total": len(profes), "sin_pin": len(sin_pin), "sin_pin_nombres": sin_pin[:30]},
            "horario": {"cargado": bool(hor), "archivo": self.horario.datos.get("archivo", ""),
                        "fecha": self.horario.datos.get("cargado", ""), "con_horario": len(hor) - len(sobran),
                        "con_clases": con_clases, "sin_horario": len(sin_horario), "sin_horario_nombres": sin_horario[:40],
                        "pendiente": bool(self.horario.pendiente), "huerfanas": huerfanas,
                        "sin_sesion": list(self.horario.datos.get("sin_sesion") or []) if hor else []},
        }

    def estado(self) -> dict:
        hu, res = self._huellas(), self._resumen()
        pasos, anterior_ok = [], True
        for n, p in enumerate(PASOS, 1):
            conf = self.datos.get(p) or {}
            if not anterior_ok:
                est = "bloqueado"
            elif conf.get("huella") and conf["huella"] == hu[p]:
                est = "hecho"
            elif conf.get("huella"):
                est = "cambiado"
            else:
                est = "pendiente"
            pasos.append({"paso": p, "n": n, "titulo": TITULOS[p], "estado": est, "resumen": res[p],
                          "confirmado": {"por": conf.get("por", ""), "cuando": conf.get("cuando", "")} if conf.get("huella") else None})
            anterior_ok = anterior_ok and est == "hecho"
        actual = next((x["paso"] for x in pasos if x["estado"] != "hecho"), None)
        # hasta que la puesta en marcha se termina por primera vez (o tras «Empezar un curso nuevo»), el resto del
        # panel está cerrado. Después, si algo cambia, el paso avisa pero no se cierra el panel (las ausencias del día
        # no pueden esperar a que alguien reconfirme la lista de profesores).
        return {"pasos": pasos, "actual": actual, "completa": actual is None,
                "bloqueo": not self.datos.get("completada"), "completada": self.datos.get("completada", "")}

    def hecho(self, paso) -> bool:
        return next(x for x in self.estado()["pasos"] if x["paso"] == paso)["estado"] == "hecho"

    def confirmar(self, paso, autor) -> dict:
        if paso not in PASOS:
            raise ValueError("Paso no válido")
        est = self.estado()
        i = PASOS.index(paso)
        for x in est["pasos"][:i]:
            if x["estado"] != "hecho":
                raise ValueError(f"Antes hay que confirmar el paso {x['n']} ({x['titulo']})")
        res = est["pasos"][i]["resumen"]
        if paso == "sesiones" and not res["clases"]:
            raise ValueError("No hay ninguna sesión de clase")
        if paso == "profesores" and not res["total"]:
            raise ValueError("Todavía no hay ningún profesor. Carga la lista antes de confirmar")
        if paso == "horario":
            if res["pendiente"]:
                raise ValueError("Hay un horario leído sin guardar. Pulsa «Guardar el horario» o «Descartar» antes de confirmar")
            if not res["cargado"]:
                raise ValueError("Todavía no hay horario guardado. Sube el PDF y guárdalo antes de confirmar")
            if res["sin_sesion"]:
                raise ValueError("Hay horas del PDF que no son ninguna sesión del centro (" + ", ".join(res["sin_sesion"][:6]) +
                                 ") y sus clases no se han leído. Añádelas en el paso 1 y vuelve a subir el PDF")
            if res["huerfanas"]:
                raise ValueError(f"{res['huerfanas']} {'hora' if res['huerfanas'] == 1 else 'horas'} del horario {'está' if res['huerfanas'] == 1 else 'están'} en sesiones que ya no existen (han cambiado las sesiones "
                                 "del paso 1). Vuelve a subir el PDF para que se lea con las sesiones nuevas")
        if paso == "cuadrante":
            if not res["cargado"]:
                raise ValueError("Todavía no hay cuadrante. Haz la propuesta desde el horario y acéptala, o sube el CSV o Excel de las guardias semanales")
            if res["huerfanas"]:
                raise ValueError(f"{res['huerfanas']} {'hora' if res['huerfanas'] == 1 else 'horas'} del cuadrante {'está' if res['huerfanas'] == 1 else 'están'} en sesiones que ya no existen (han cambiado las "
                                 "sesiones del paso 1). Vuelve a subir el cuadrante")
            if res["desconocidos"]:
                raise ValueError(f"En el cuadrante hay {res['desconocidos']} {'profesor que no está' if res['desconocidos'] == 1 else 'profesores que no están'} en la lista del paso 2. "
                                 "Corrige los nombres en rojo y guarda el cuadrante")
        with self.lock:
            self.datos[paso] = {"huella": self._huellas()[paso], "por": autor,
                                "cuando": datetime.now().strftime("%Y-%m-%d %H:%M")}
            if not self.datos.get("completada") and self.estado()["completa"]:
                self.datos["completada"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            self._escribir()
        return self.estado()

    def reiniciar(self):
        with self.lock:
            self.datos = {}
            self._escribir()

    def _escribir(self):
        tmp = self.ruta.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.datos, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.ruta)
