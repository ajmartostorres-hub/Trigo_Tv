"""
Huelgas: firma de asistencia («no secundo la huelga») en una tablet aparte, con el mismo PIN del parte de guardias.

Tipos de huelga:
- general  → huelga general (todo el día)
- total    → huelga de todo el día del sector
- parcial  → solo algunas horas (franjas) del día

PROTECCIÓN DE DATOS: la participación en una huelga es un dato muy sensible.
- La tablet NUNCA muestra quién ha firmado ni quién no: solo confirma al que firma.
- La lista completa solo se da a administradores (jefatura / dirección).
- Ninguna pantalla muestra nombres; como mucho, que hoy hay huelga convocada.
- Cada huelga se puede borrar entera cuando ya no haga falta.
"""
import csv
import io
import json
import re
import threading
from datetime import date, datetime
from pathlib import Path

import parte as mod_parte

TIPOS = {"general": "Huelga general", "total": "Huelga de todo el día", "parcial": "Huelga parcial"}
RE_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ANTES, DESPUES = 60, 15         # se puede firmar desde 1 h antes de empezar hasta 15 min después de acabar la huelga


def _leer(ruta: Path, defecto):
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except Exception:
        return defecto


def _guardar(ruta: Path, datos):
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(ruta)


class Huelgas:
    def __init__(self, carpeta: Path, parte, franjas, al_cambiar=lambda: None):
        self.dir = carpeta / "huelgas"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.ruta = self.dir / "convocatorias.json"
        self.parte, self.franjas, self.al_cambiar = parte, franjas, al_cambiar
        self.lock = threading.Lock()
        self.lista = _leer(self.ruta, [])

    # ------------------------------------------------------------ convocatorias (jefatura)
    def guardar_convocatoria(self, d: dict, autor: str) -> dict:
        fecha = str(d.get("fecha") or "")
        if not RE_FECHA.match(fecha):
            raise ValueError("Elige la fecha de la huelga")
        tipo = d.get("tipo")
        if tipo not in TIPOS:
            raise ValueError("Elige el tipo de huelga")
        nombres = [f["nombre"] for f in self.franjas()]
        franjas = [f for f in (d.get("franjas") or []) if f in nombres]
        if tipo == "parcial" and not franjas:
            raise ValueError("En una huelga parcial marca las horas que abarca")
        if tipo != "parcial":
            franjas = []
        h = {"fecha": fecha, "tipo": tipo, "franjas": sorted(franjas, key=nombres.index),
             "nota": " ".join(str(d.get("nota") or "").split())[:120], "creada_por": autor,
             "creada": datetime.now().isoformat(timespec="minutes")}
        with self.lock:
            self.lista = [x for x in self.lista if x["fecha"] != fecha] + [h]
            self.lista.sort(key=lambda x: x["fecha"])
            _guardar(self.ruta, self.lista)
        self.al_cambiar()
        return h

    def borrar(self, fecha: str):
        """Borra la convocatoria Y todas sus firmas (para no guardar el dato más tiempo del necesario)."""
        if not RE_FECHA.match(fecha or ""):
            raise ValueError("Fecha no válida")
        with self.lock:
            self.lista = [x for x in self.lista if x["fecha"] != fecha]
            _guardar(self.ruta, self.lista)
            r = self.dir / f"{fecha}.json"
            if r.exists():
                r.unlink()
        self.al_cambiar()

    def de(self, fecha: str):
        return next((x for x in self.lista if x["fecha"] == fecha), None)

    def _firmas(self, fecha):
        return _leer(self.dir / f"{fecha}.json", {})

    # ------------------------------------------------------------ periodo de la huelga y ventana de firma
    def periodo(self, h) -> tuple:
        fr = self.franjas()
        if h["tipo"] == "parcial":
            sel = [f for f in fr if f["nombre"] in h["franjas"]]
        else:
            sel = fr
        if not sel:
            return "00:00", "23:59"
        return min(f["inicio"] for f in sel), max(f["fin"] for f in sel)

    def texto(self, h) -> str:
        ini, fin = self.periodo(h)
        if h["tipo"] == "parcial":
            return f"{TIPOS['parcial']} · {', '.join(h['franjas'])} ({ini} a {fin})"
        return f"{TIPOS[h['tipo']]} · todo el día"

    def ventana(self, h) -> str:
        """antes | abierta | cerrada (solo el mismo día de la huelga)."""
        hoy = mod_parte.hoy()
        if h["fecha"] != hoy:
            return "antes" if h["fecha"] > hoy else "cerrada"
        ini, fin = self.periodo(h)
        m = mod_parte.ahora().hour * 60 + mod_parte.ahora().minute
        a, c = mod_parte._min(ini) - ANTES, mod_parte._min(fin) + DESPUES
        return "antes" if m < a else "cerrada" if m > c else "abierta"

    # ------------------------------------------------------------ tablet
    def para_tablet(self) -> dict:
        """Lo que ve la tablet: la huelga de hoy (o la próxima) y la lista de nombres para buscar. NUNCA las firmas."""
        hoy = mod_parte.hoy()
        h = self.de(hoy)
        prox = next((x for x in self.lista if x["fecha"] > hoy), None)
        out = {"hoy": None, "proxima": None, "profesores": [{"codigo": p["codigo"], "nombre": p["nombre"]}
                                                           for p in self.parte.lista_profesores() if p["tiene_pin"]]}
        if h:
            ini, fin = self.periodo(h)
            out["hoy"] = {"fecha": h["fecha"], "tipo": h["tipo"], "tipo_texto": TIPOS[h["tipo"]], "franjas": h["franjas"],
                          "desde": ini, "hasta": fin, "texto": self.texto(h), "nota": h["nota"], "ventana": self.ventana(h),
                          "abre": "%02d:%02d" % divmod(max(mod_parte._min(ini) - ANTES, 0), 60)}
        if prox:
            out["proxima"] = {"fecha": prox["fecha"], "texto": self.texto(prox)}
        return out

    def firmar(self, codigo, pin, ip) -> str:
        codigo = mod_parte.codigo_limpio(codigo)
        fecha = mod_parte.hoy()
        h = self.de(fecha)
        if not h:
            raise ValueError("Hoy no hay ninguna huelga convocada")
        v = self.ventana(h)
        if v == "antes":
            raise ValueError("Todavía no se puede firmar: se abre a las " + self.para_tablet()["hoy"]["abre"])
        if v == "cerrada":
            raise ValueError("La firma de hoy ya está cerrada. Si se te olvidó, díselo a jefatura")
        self.parte.comprobar_pin(codigo, pin, ip)      # mismo PIN y mismos bloqueos que el parte de guardias
        with self.lock:
            fs = self._firmas(fecha)
            if codigo in fs:
                return f"Ya habías firmado a las {fs[codigo]['hora']}"
            fs[codigo] = {"hora": mod_parte.ahora().strftime("%H:%M"), "por": "tablet"}
            _guardar(self.dir / f"{fecha}.json", fs)
        return None

    # ------------------------------------------------------------ jefatura
    def marcar(self, fecha, codigo, firmar: bool, autor):
        codigo = mod_parte.codigo_limpio(codigo)
        if not self.de(fecha):
            raise ValueError("Ese día no hay huelga convocada")
        if codigo not in self.parte.profesores:
            raise ValueError("Ese profesor no está en la lista")
        with self.lock:
            fs = self._firmas(fecha)
            if firmar:
                fs[codigo] = {"hora": mod_parte.ahora().strftime("%H:%M") if fecha == mod_parte.hoy() else "—", "por": autor}
            else:
                fs.pop(codigo, None)
            _guardar(self.dir / f"{fecha}.json", fs)

    def resumen(self, fecha=None) -> dict:
        """Solo para administradores: convocatorias, y para la elegida quién ha firmado y quién no."""
        conv = [{**h, "texto": self.texto(h), "firmas": len(self._firmas(h["fecha"])), "ventana": self.ventana(h)} for h in self.lista]
        fecha = fecha or mod_parte.hoy()
        h = self.de(fecha)
        det = None
        if h:
            fs = self._firmas(fecha)
            profes = self.parte.lista_profesores()
            det = {"fecha": fecha, "texto": self.texto(h), "nota": h["nota"], "ventana": self.ventana(h),
                   "firmaron": sorted(({"codigo": c, "nombre": self.parte.nombre(c), **v} for c, v in fs.items()), key=lambda x: x["nombre"].lower()),
                   "sin_firma": [{"codigo": p["codigo"], "nombre": p["nombre"]} for p in profes if p["codigo"] not in fs],
                   "total": len(profes)}
        return {"convocatorias": conv, "detalle": det, "tipos": TIPOS, "hoy": mod_parte.hoy()}

    def exportar_csv(self, fecha) -> bytes:
        h = self.de(fecha)
        if not h:
            raise ValueError("Ese día no hay huelga convocada")
        fs = self._firmas(fecha)
        b = io.StringIO()
        w = csv.writer(b, delimiter=";")
        w.writerow(["Fecha", "Huelga", "Profesor", "Firma de asistencia (no secunda)", "Hora", "Registrada por"])
        for p in self.parte.lista_profesores():
            f = fs.get(p["codigo"])
            w.writerow([date.fromisoformat(fecha).strftime("%d/%m/%Y"), self.texto(h), p["nombre"],
                        "sí" if f else "no", f["hora"] if f else "", (f["por"] if f else "")])
        return b.getvalue().encode("utf-8-sig")

    def hay_hoy(self):
        h = self.de(mod_parte.hoy())
        return {"texto": self.texto(h), "tipo": h["tipo"]} if h else None
