"""
Huelgas: el profesorado que NO secunda la huelga lo firma en una tablet escribiendo solo su PIN.

Cada día hay como mucho TRES huelgas, una de cada tipo, y jefatura las enciende o apaga con un interruptor:
- general  → todo el día (huelga general)
- total    → todo el día (huelga total del sector)
- parcial  → solo una parte del día, de «desde» a «hasta»

No se acumulan días: solo existe la jornada de hoy. Al acabar la jornada, jefatura descarga el listado
(quién ha firmado que no la secunda y quién no). Hasta que no se descarga, NO se puede abrir la huelga del día
siguiente. Al abrirla, la jornada anterior se borra del servidor: el registro es el archivo descargado.

Privacidad: secundar o no una huelga es un dato personal. La tablet nunca muestra quién ha firmado; solo
confirma a cada uno su propia firma. Las pantallas no muestran nombres, como mucho el recuento.
"""
import csv
import html
import io
import json
import re
import threading
from datetime import date, datetime
from pathlib import Path

import parte as mod_parte

TIPOS = {"general": "Huelga general", "total": "Huelga total", "parcial": "Huelga parcial"}
ORDEN = ("general", "total", "parcial")
DIA_COMPLETO = ("general", "total")
RE_HORA = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
ABRE_ANTES = 60            # la firma se abre una hora antes de la primera clase del día
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def _min(hm):
    h, m = hm.split(":")
    return int(h) * 60 + int(m)


def _hm(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def fecha_larga(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]} de {d.year}"


def _vacia(fecha=None, tipos_antes=None) -> dict:
    """Jornada nueva. Se conservan la convocatoria y las horas de la parcial del día anterior (para no reescribirlas),
    pero todo empieza apagado y sin firmas."""
    t = {k: {"activa": False, "nombre": ""} for k in ORDEN}
    t["parcial"].update({"desde": "", "hasta": ""})
    for k, v in (tipos_antes or {}).items():
        if k in t:
            t[k]["nombre"] = v.get("nombre", "")
            if k == "parcial":
                t[k]["desde"], t[k]["hasta"] = v.get("desde") or "", v.get("hasta") or ""
    return {"fecha": fecha, "tipos": t, "firmas": {k: {} for k in ORDEN}, "otros": {}, "descargada": None,
            "en_parte": [], "notas": {}}                          # «código|franja» ya apuntados en el parte (no se repiten)


class Huelgas:
    def __init__(self, carpeta: Path, parte, al_cambiar=lambda: None, horario=None):
        self.ruta = carpeta / "huelgas.json"
        self.parte = parte
        self.horario = horario
        self.al_cambiar = al_cambiar
        self.lock = threading.RLock()
        try:
            d = json.loads(self.ruta.read_text(encoding="utf-8"))
            if not isinstance(d, dict) or "tipos" not in d:
                raise ValueError("formato antiguo")
            base = _vacia()
            for k in ORDEN:                          # por si falta algo
                base["tipos"][k].update(d["tipos"].get(k, {}))
                base["firmas"][k].update(d.get("firmas", {}).get(k, {}))
            base.update({"fecha": d.get("fecha"), "otros": d.get("otros", {}), "descargada": d.get("descargada"),
                         "en_parte": d.get("en_parte", []), "notas": d.get("notas", {})})
            self.d = base
        except Exception:
            self.d = _vacia()

    def _guardar(self):
        tmp = self.ruta.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.d, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.ruta)
        self.al_cambiar()

    # ------------------------------------------------------------ horario
    def _dia(self):
        fr = self.parte.franjas()
        return (_min(fr[0]["inicio"]) if fr else 8 * 60), (_min(fr[-1]["fin"]) if fr else 15 * 60)

    def ventana(self, tipo, t=None) -> tuple:
        t = t or self.d["tipos"][tipo]
        if tipo == "parcial":
            return _min(t["desde"]), _min(t["hasta"])
        return self._dia()

    def horas_texto(self, tipo, t=None) -> str:
        t = t or self.d["tipos"][tipo]
        return f"de {t['desde']} a {t['hasta']}" if tipo == "parcial" else "todo el día"

    def apertura(self) -> int:
        return max(self._dia()[0] - ABRE_ANTES, 0)

    def fin_jornada(self) -> int:
        """Cuándo acaba la jornada: la última clase o el final de la parcial, lo que sea más tarde."""
        fin = self._dia()[1]
        t = self.d["tipos"]["parcial"]
        if t["activa"] and t["hasta"]:
            fin = max(fin, _min(t["hasta"]))
        return fin

    def _ahora_min(self):
        a = mod_parte.ahora()
        return a.hour * 60 + a.minute

    def tipos_usados(self) -> list:
        """Los tipos que cuentan en el listado: los activos y los que tienen firmas (aunque luego se apagaran)."""
        return [k for k in ORDEN if self.d["tipos"][k]["activa"] or self.d["firmas"][k]]

    def usada(self) -> bool:
        return bool(self.d["fecha"]) and bool(self.tipos_usados() or self.d["otros"])

    def terminada(self) -> bool:
        f, hoy = self.d["fecha"], mod_parte.hoy()
        if not f:
            return False
        return f < hoy or (f == hoy and self._ahora_min() > self.fin_jornada())

    def pendiente(self):
        """Fecha de una jornada anterior cuyo listado no se ha descargado (bloquea la de hoy), o None."""
        if self.d["fecha"] and self.d["fecha"] < mod_parte.hoy() and self.usada() and not self.d["descargada"]:
            return self.d["fecha"]
        return None

    def estado_firma(self, tipo) -> str:
        """antes | abierta | cerrada | apagada"""
        if self.d["fecha"] != mod_parte.hoy() or not self.d["tipos"][tipo]["activa"]:
            return "apagada"
        if self.parte.ajustes.get("firma_libre"):
            return "abierta"
        m = self._ahora_min()
        if m < self.apertura():
            return "antes"
        return "abierta" if m <= self.ventana(tipo)[1] else "cerrada"

    def _empezar_hoy(self):
        """Antes de tocar las huelgas de hoy: si la jornada guardada es de otro día, se empieza una nueva
        (solo si el listado de esa jornada ya se descargó)."""
        hoy = mod_parte.hoy()
        if self.d["fecha"] == hoy:
            return
        p = self.pendiente()
        if p:
            raise ValueError(f"Antes de abrir la huelga de hoy descarga el listado del {fecha_larga(p)}")
        self.d = _vacia(hoy, self.d["tipos"])

    # ------------------------------------------------------------ jefatura
    def cambiar_tipo(self, tipo: str, datos: dict, autor: str):
        """Enciende/apaga un tipo de huelga hoy, o cambia su convocatoria y (la parcial) sus horas."""
        if tipo not in TIPOS:
            raise ValueError("Tipo de huelga no válido")
        with self.lock:
            self._empezar_hoy()
            t = dict(self.d["tipos"][tipo])
            if "nombre" in datos:
                t["nombre"] = " ".join(str(datos.get("nombre") or "").split())[:100]
            if tipo == "parcial" and ("desde" in datos or "hasta" in datos):
                desde, hasta = str(datos.get("desde", t["desde"]) or ""), str(datos.get("hasta", t["hasta"]) or "")
                if (desde, hasta) != (t["desde"], t["hasta"]) and self.d["firmas"]["parcial"]:
                    raise ValueError("La huelga parcial ya tiene firmas: no se pueden cambiar sus horas")
                t["desde"], t["hasta"] = desde, hasta
            if "activa" in datos:
                if datos["activa"] and not t["activa"]:
                    t["activada"] = mod_parte.ahora().strftime("%H:%M")   # quien firmó antes no la había visto
                t["activa"] = bool(datos["activa"])
            if tipo == "parcial" and (t["activa"] or t["desde"] or t["hasta"]):
                if not (RE_HORA.match(t["desde"]) and RE_HORA.match(t["hasta"])):
                    if t["activa"]:
                        raise ValueError("Pon la hora de inicio y la de fin de la huelga parcial antes de activarla")
                elif _min(t["hasta"]) <= _min(t["desde"]):
                    raise ValueError("La hora de fin de la huelga parcial tiene que ser posterior a la de inicio")
            self.d["tipos"][tipo] = t
            if t["activa"]:
                self.d["descargada"] = None          # hay cambios: el listado bueno es el que se descargue después
            self._guardar()

    def marcar(self, codigo, tipos: list, autor: str, nota: str = ""):
        """Jefatura deja las firmas de un profesor exactamente como diga «tipos» (cualquier combinación: es el caso
        raro que el profesor comunica por otra vía). Hace falta una nota que lo explique. tipos=[] quita sus firmas."""
        codigo = mod_parte.codigo_limpio(codigo)
        if codigo not in self.parte.profesores:
            raise ValueError("Ese profesor no está en la lista")
        nota = " ".join(str(nota or "").split())[:200]
        with self.lock:
            if not self.d["fecha"]:
                raise ValueError("No hay ninguna huelga")
            activos = [k for k in ORDEN if self.d["tipos"][k]["activa"]]
            tipos = [k for k in ORDEN if k in (tipos or [])]
            if any(k not in activos for k in tipos):
                raise ValueError("Esa huelga no está activa")
            if not nota and not self.d["notas"].get(codigo):
                raise ValueError("Escribe una nota que explique el cambio (por ejemplo: «se olvidó de firmar», «la tablet no funcionaba»)")
            hora = mod_parte.ahora().strftime("%H:%M")
            for k in ORDEN:
                f = self.d["firmas"][k].get(codigo)
                if k in tipos:
                    if not f or f.get("retirada"):
                        self.d["firmas"][k][codigo] = {"hora": hora, "por": "jefatura", "autor": autor}
                elif f:
                    self.d["firmas"][k].pop(codigo, None)
            if tipos:
                self.d["otros"].pop(codigo, None)
            if nota:
                self._anotar(codigo, nota, autor)
            self.d["descargada"] = None
            self._guardar()

    def _anotar(self, codigo, nota, autor):
        previa = self.d["notas"].get(codigo, "")
        linea = f"{mod_parte.ahora():%H:%M} {autor}: {nota}"
        self.d["notas"][codigo] = (previa + " · " + linea) if previa else linea

    def nota(self, codigo, nota, autor):
        """Nota de jefatura sobre un profesor (sale en el listado). Vacía = borrar las notas."""
        codigo = mod_parte.codigo_limpio(codigo)
        nota = " ".join(str(nota or "").split())[:200]
        with self.lock:
            if nota:
                self._anotar(codigo, nota, autor)
            else:
                self.d["notas"].pop(codigo, None)
            self.d["descargada"] = None
            self._guardar()

    def otro_motivo(self, codigo, motivo: str):
        """Ausente por otra causa (baja, permiso, no tenía horario ese día…): no cuenta como huelga."""
        codigo = mod_parte.codigo_limpio(codigo)
        motivo = " ".join(str(motivo or "").split())[:60]
        with self.lock:
            if motivo:
                self.d["otros"][codigo] = motivo
                for k in ORDEN:
                    self.d["firmas"][k].pop(codigo, None)
            else:
                self.d["otros"].pop(codigo, None)
            self.d["descargada"] = None
            self._guardar()

    # ------------------------------------------------------------ a quién afecta cada huelga (con su horario)
    def firmada(self, k, codigo) -> bool:
        f = self.d["firmas"][k].get(codigo)
        return bool(f) and not f.get("retirada")

    @staticmethod
    def parcial_toca(a, b, f) -> bool:
        """¿La parcial (de a a b, en minutos) toca esa hora del centro? Sí si ocupa al menos 15 minutos de ella o, si la
        parcial dura menos de 15 minutos, si cae al menos la mitad de la parcial en esa hora. Así una parcial que acaba a las 10:21 no arrastra la hora
        que empieza a las 10:20, pero una parcial corta (de 13:47 a 13:49) sí cuenta en su hora."""
        solape = min(b, _min(f["fin"])) - max(a, _min(f["inicio"]))
        if solape <= 0:
            return False
        return solape >= 15 or (b - a < 15 and solape * 2 >= b - a)

    def _franjas_de(self, k) -> set:
        """Nombres de las horas del centro que toca esa huelga (la parcial: ver parcial_toca)."""
        if k in DIA_COMPLETO:
            return {f["nombre"] for f in self.parte.franjas()}
        t = self.d["tipos"]["parcial"]
        if not (t.get("desde") and t.get("hasta")):
            return set()
        a, b = _min(t["desde"]), _min(t["hasta"])
        return {f["nombre"] for f in self.parte.franjas() if self.parcial_toca(a, b, f)}

    def _franjas_de_tipos(self, j, k) -> set:
        t = j["tipos"][k]
        a, b = _min(t["desde"]), _min(t["hasta"])
        return {f["nombre"] for f in self.parte.franjas() if self.parcial_toca(a, b, f)}

    def afecta(self, codigo, k):
        """True: tiene algo en su horario (clase, guardia u otra tarea) en las horas de esa huelga.
        False: no tiene nada en esas horas (no le afecta: no tiene que firmar y no cuenta).
        None: no se sabe (no hay horario cargado de ese profesor)."""
        if not self.horario or not self.horario.hay() or not self.horario.del_profesor(codigo):
            return None
        try:
            dia = date.fromisoformat(self.d["fecha"] or mod_parte.hoy()).weekday()
        except ValueError:
            return None
        horas = self._franjas_de(k)
        return any(e["dia"] == dia and e["franja"] in horas for e in self.horario.del_profesor(codigo))

    def situacion(self, codigo) -> dict:
        """El resultado de un profesor en la jornada, con una categoría que no deja dudas:
        trabaja · parcial (secunda solo la parcial) · novino (no vino: secunda) · sumo (firmó y después se sumó)
        · alguna (otra combinación, apuntada por jefatura con nota) · nocuenta (sin horario en esas horas)
        · otro (otro motivo) · revisar (falta información para decidir)."""
        usados = self.tipos_usados()
        firmas = {k: self.d["firmas"][k].get(codigo) for k in usados}
        nota = self.d["notas"].get(codigo, "")
        base = {"firmas": firmas, "nota": nota, "afecta": {k: self.afecta(codigo, k) for k in usados}}
        if codigo in self.d["otros"]:
            return {**base, "grupo": "otro", "resultado": "Ausente por otro motivo: " + self.d["otros"][codigo]}
        sus = self._sustituido(codigo)
        if sus:
            return {**base, "grupo": "otro", "resultado": f"No está en el centro: le sustituye {self.parte.nombre(sus)}"}
        relevantes = [k for k in usados if base["afecta"][k] is not False]
        if not relevantes:
            return {**base, "grupo": "nocuenta", "resultado": "No le afecta: no tiene horario en las horas de huelga"}
        estado = {k: ("firma" if self.firmada(k, codigo) else "retirada" if firmas.get(k) else "sin") for k in relevantes}
        sin = [k for k in relevantes if estado[k] == "sin"]
        ret = [k for k in relevantes if estado[k] == "retirada"]
        firm = [k for k in relevantes if estado[k] == "firma"]
        nombre = lambda k: self._nombre_corto(k)
        if ret:
            txt = "; ".join(f"se sumó a la {nombre(k)} a las {firmas[k]['retirada']} (había firmado a las {firmas[k]['hora']})" for k in ret)
            if sin:
                txt += "; no firmó la " + " ni la ".join(nombre(k) for k in sin)
            return {**base, "grupo": "sumo", "resultado": txt[0].upper() + txt[1:]}
        if not sin:
            return {**base, "grupo": "trabaja", "resultado": "Trabaja: no secunda " + ("ninguna huelga" if len(firm) > 1 else f"la {nombre(firm[0])}")}
        # ¿hay algo que no se pueda saber? (sin horario del profesor, o firmó antes de que se encendiera esa huelga)
        dudas = []
        for k in sin:
            if base["afecta"][k] is None:
                dudas.append(f"no firmó la {nombre(k)} y no hay horario para saber si le afectaba")
            act = self.d["tipos"][k].get("activada")
            if act and firm and min(firmas[x]["hora"] for x in firm) < act:
                dudas.append(f"firmó a las {min(firmas[x]['hora'] for x in firm)}, antes de que se encendiera la {nombre(k)} ({act})")
        if dudas:
            return {**base, "grupo": "revisar", "resultado": "Revisar: " + "; ".join(dudas)}
        if not firm and "parcial" in relevantes and any(k in DIA_COMPLETO for k in relevantes) and self._todo_en_parcial(codigo):
            return {**base, "grupo": "revisar", "resultado": "Revisar: todo su horario de hoy cae dentro del paro parcial y no ha firmado; "
                    "no se puede saber si secunda solo la parcial o la de todo el día (pregúntale y anótalo)"}
        if not firm:
            return {**base, "grupo": "novino", "resultado": "Secunda: no ha venido (no ha firmado " +
                    ("ninguna huelga)" if len(sin) > 1 else f"la {nombre(sin[0])})")}
        if sin == ["parcial"]:
            return {**base, "grupo": "parcial", "resultado": f"Secunda la {nombre('parcial')}; trabaja el resto del día"}
        # combinación que solo puede apuntar jefatura (la tablet no la deja): se muestra tal cual, con su nota
        return {**base, "grupo": "alguna", "resultado": "Secunda la " + " y la ".join(nombre(k) for k in sin) +
                "; firma la " + " y la ".join(nombre(k) for k in firm)}

    def _todo_en_parcial(self, codigo) -> bool:
        """Todo lo que tiene en su horario ese día cae dentro de las horas del paro parcial."""
        if not self.horario or not self.horario.hay():
            return False
        try:
            dia = date.fromisoformat(self.d["fecha"] or mod_parte.hoy()).weekday()
        except ValueError:
            return False
        suyas = {e["franja"] for e in self.horario.del_profesor(codigo) if e["dia"] == dia}
        return bool(suyas) and suyas <= self._franjas_de("parcial")

    def _nombre_corto(self, k):
        t = self.d["tipos"]["parcial"]
        return {"general": "huelga general", "total": "huelga total",
                "parcial": f"huelga parcial ({t.get('desde', '')}–{t.get('hasta', '')})"}[k]

    def pasar_al_parte(self, autor) -> int:
        """Apunta en el parte de guardias de ese día, como ausentes «Huelga», a quienes la secundan (en las horas que la secundan)."""
        fecha = self.d["fecha"]
        if not fecha or not self.tipos_usados():
            raise ValueError("No hay ninguna huelga activa")
        d = self.parte.dia(fecha)
        ya = {a["codigo"] for a in d.get("ausentes", [])}
        n = 0
        for c in list(self.parte.profesores):
            if c in ya:
                continue
            s = self.situacion(c)
            sin = [k for k in self.tipos_usados() if s["grupo"] in ("novino", "parcial", "sumo", "alguna")
                   and not self.firmada(k, c) and s["afecta"].get(k) is not False]
            if not sin:
                continue
            if any(k in DIA_COMPLETO for k in sin):
                filas, motivo = [], "Huelga"
            else:
                t = self.d["tipos"]["parcial"]
                a, b = _min(t["desde"]), _min(t["hasta"])
                filas = [{"franja": f["nombre"]} for f in self.parte.franjas()
                         if min(b, _min(f["fin"])) - max(a, _min(f["inicio"])) >= 15]
                motivo = f"Huelga {t['desde']}–{t['hasta']}"
            self.parte.anadir_ausencia(fecha, c, motivo, filas, autor)
            n += 1
        return n

    # ------------------------------------------------------------ al parte de guardias, hora a hora
    def tipos_en_franja(self, f) -> list:
        """Las huelgas activas hoy que afectan a esa hora (la parcial, si ocupa al menos 15 minutos de ella)."""
        out = []
        for k in ORDEN:
            if not self.d["tipos"][k]["activa"]:
                continue
            if k == "parcial":
                a, b = self.ventana(k)
                if not self.parcial_toca(a, b, f):
                    continue
            out.append(k)
        return out

    def _sustituido(self, codigo):
        """Quién le sustituye el día de la jornada (el titular de baja no está en el centro: no cuenta en la huelga)."""
        try:
            return self.parte.sustituto_de(codigo, self.d["fecha"] or mod_parte.hoy())
        except AttributeError:
            return None

    def de_huelga(self, codigo, f) -> bool:
        """No ha firmado alguna de las huelgas de esa hora (y no tiene «otro motivo» ni está sustituido)."""
        if codigo in self.d["otros"] or self._sustituido(codigo):
            return False
        return any(not self.firmada(k, codigo) and self.afecta(codigo, k) is not False for k in self.tipos_en_franja(f))

    def sincronizar_parte(self) -> int:
        """Cada poco (y al firmar): en la hora que está empezando, quien tiene clase o guardia y no ha firmado la huelga
        sale como ausente en el parte (sin grupos: la huelga no crea guardias de grupo). Si firma después, se le quita de esa hora.
        Las horas que ya pasaron se quedan como estaban. Solo con horario cargado."""
        hoy = mod_parte.hoy()
        if self.d["fecha"] != hoy or not self.horario or not self.horario.hay():
            return 0
        if not any(self.d["tipos"][k]["activa"] for k in ORDEN):
            return 0
        ahora = mod_parte.ahora()
        dia = ahora.weekday()
        m = ahora.hour * 60 + ahora.minute
        actual = next((f for f in self.parte.franjas() if _min(f["inicio"]) <= m < _min(f["fin"])), None)
        if dia > 4 or not actual or not self.tipos_en_franja(actual):
            return 0
        fr = actual["nombre"]
        de_guardia = set(self.parte.dia(hoy).get("guardias", {}).get(fr, []))
        cambios = 0
        with self.lock:
            hechas = set(self.d.setdefault("en_parte", []))
            for codigo in list(self.parte.profesores):
                clases = self.horario.clases(codigo, dia, fr)
                if not clases and codigo not in de_guardia:
                    continue
                clave = f"{codigo}|{fr}"
                if self.de_huelga(codigo, actual):
                    if clave not in hechas:
                        # sale ausente en esa hora, pero SIN grupos: la huelga no genera guardias de grupo
                        # (si jefatura quiere que alguien vaya a un grupo, lo apunta a mano en el parte)
                        self.parte.marcar_huelga(hoy, codigo, fr, [])
                        hechas.add(clave)
                        cambios += 1
                elif clave in hechas:
                    if self.parte.quitar_huelga(hoy, codigo, fr):
                        cambios += 1
            if cambios:
                self.d["en_parte"] = sorted(hechas)
                tmp = self.ruta.with_suffix(".tmp")
                tmp.write_text(json.dumps(self.d, ensure_ascii=False, indent=1), encoding="utf-8")
                tmp.replace(self.ruta)
        return cambios

    # ------------------------------------------------------------ tablet
    def _suyas(self, codigo) -> list:
        """Las huelgas activas de hoy que le afectan (o que no se sabe), con su estado para la tablet."""
        out = []
        for k in ORDEN:
            if not self.d["tipos"][k]["activa"] or self.d["fecha"] != mod_parte.hoy():
                continue
            out.append({"tipo": k, "afecta": self.afecta(codigo, k), "estado": self.estado_firma(k),
                        "firma": self.d["firmas"][k].get(codigo)})
        return out

    def comprobar_presencia(self, codigo, firmara: list):
        """Regla de presencia: firmar es decir «estoy aquí y trabajo». Si firma algo, está en el centro, así que no
        puede estar secundando una huelga de TODO el día que le afecte: tiene que firmarlas todas. La parcial sí
        puede secundarla (ese rato no está, el resto del día sí). firmara = tipos que quedarían firmados."""
        if not firmara:
            return
        completas = [h["tipo"] for h in self._suyas(codigo)
                     if h["tipo"] in DIA_COMPLETO and h["afecta"] is not False and h["estado"] != "apagada"]
        faltan = [k for k in completas if k not in firmara and not (self.d["firmas"][k].get(codigo) or {}).get("retirada")]
        if faltan:
            raise ValueError("Si firmas, estás en el centro y no estás secundando una huelga de todo el día: marca también la "
                             + " y la ".join(self._nombre_corto(k) for k in faltan)
                             + ". Si la secundas, no firmes nada (o, si ya habías firmado, usa «Me sumo a la huelga»)")

    def entrar(self, pin, ip) -> dict:
        """El profesor escribe su PIN: se le reconoce y se le dice qué huelgas le afectan y qué ha firmado (solo a él)."""
        if not self.para_tablet()["huelgas"]:
            raise ValueError("Hoy no hay ninguna huelga activa")
        codigo = self.parte.identificar_pin(pin, ip)
        suyas = self._suyas(codigo)
        return {"nombre": self.parte.nombre(codigo), "otro_motivo": self.d["otros"].get(codigo),
                "huelgas": [{"tipo": h["tipo"], "afecta": h["afecta"], "estado": h["estado"],
                             "ya": h["firma"]["hora"] if h["firma"] else None,
                             "retirada": (h["firma"] or {}).get("retirada")} for h in suyas],
                "ya": {h["tipo"]: h["firma"]["hora"] for h in suyas if h["firma"] and not h["firma"].get("retirada")}}

    def firmar(self, tipos, pin, ip):
        """Firma «NO secundo» en una o varias huelgas de hoy. Devuelve (nombre, aviso)."""
        tipos = [tipos] if isinstance(tipos, str) else [str(x) for x in (tipos or [])]
        if not tipos:
            raise ValueError("Marca al menos una huelga que NO secundas")
        if any(k not in TIPOS or self.estado_firma(k) == "apagada" for k in tipos):
            raise ValueError("Esa huelga no está activa hoy")
        for k in tipos:
            e = self.estado_firma(k)
            if e == "antes":
                raise ValueError(f"La firma se abre a las {_hm(self.apertura())}")
            if e == "cerrada":
                raise ValueError(f"La {TIPOS[k].lower()} ya ha terminado. Si no pudiste firmar, díselo a jefatura de estudios")
        codigo = self.parte.identificar_pin(pin, ip)
        if codigo in self.d["otros"]:
            raise ValueError("Jefatura te tiene apuntado como ausente por otro motivo. Si estás trabajando, díselo")
        for k in tipos:
            f = self.d["firmas"][k].get(codigo)
            if f and f.get("retirada"):
                raise ValueError(f"Ya retiraste tu firma de la {TIPOS[k].lower()} a las {f['retirada']} (te sumaste a la huelga). "
                                 "Si fue un error, díselo a jefatura de estudios")
            if self.afecta(codigo, k) is False:
                raise ValueError(f"La {TIPOS[k].lower()} no te afecta: no tienes horario en esas horas. No tienes que firmarla")
        quedan = sorted({*tipos, *[k for k in ORDEN if self.firmada(k, codigo)]})
        self.comprobar_presencia(codigo, quedan)
        repetidas = []
        with self.lock:
            hora = mod_parte.ahora().strftime("%H:%M")
            for k in tipos:
                if self.firmada(k, codigo):
                    repetidas.append(f"{TIPOS[k].lower()} a las {self.d['firmas'][k][codigo]['hora']}")
                    continue
                self.d["firmas"][k][codigo] = {"hora": hora, "por": "tablet"}
            self.d["descargada"] = None
            self._guardar()
        return self.parte.nombre(codigo), (("Ya habías firmado la " + " y la ".join(repetidas)) if repetidas else None)

    def retirar(self, tipos, pin, ip):
        """«Me sumo a la huelga»: el profesor retira su firma (queda la hora). Si se suma a una huelga de todo el día,
        se va del centro, así que también se retira su firma de la parcial si aún no ha terminado."""
        tipos = [tipos] if isinstance(tipos, str) else [str(x) for x in (tipos or [])]
        if not tipos or any(k not in TIPOS for k in tipos):
            raise ValueError("Elige la huelga a la que te sumas")
        codigo = self.parte.identificar_pin(pin, ip)
        for k in tipos:
            if not self.firmada(k, codigo):
                raise ValueError(f"No tienes firmada la {TIPOS[k].lower()}")
            if self.estado_firma(k) != "abierta":
                raise ValueError(f"La {TIPOS[k].lower()} ya ha terminado: ya no puedes sumarte")
        if any(k in DIA_COMPLETO for k in tipos) and self.firmada("parcial", codigo) and self.estado_firma("parcial") == "abierta":
            tipos = sorted({*tipos, "parcial"}, key=ORDEN.index)
        with self.lock:
            hora = mod_parte.ahora().strftime("%H:%M")
            for k in tipos:
                self.d["firmas"][k][codigo]["retirada"] = hora
            self.d["descargada"] = None
            self._guardar()
        return self.parte.nombre(codigo), tipos, hora

    def para_tablet(self) -> dict:
        """Huelgas activas de hoy, SIN decir quién ha firmado (solo el recuento)."""
        hoy = mod_parte.hoy()
        out = []
        if self.d["fecha"] == hoy:
            for k in ORDEN:
                t = self.d["tipos"][k]
                if not t["activa"]:
                    continue
                a, b = self.ventana(k)
                out.append({"id": k, "tipo": k, "titulo": TIPOS[k], "nombre": t["nombre"], "horas": self.horas_texto(k),
                            "estado": self.estado_firma(k), "dia_completo": k in DIA_COMPLETO,
                            "desde": _hm(a), "hasta": _hm(b), "abre": _hm(self.apertura()), "cierra": _hm(b),
                            "firmadas": sum(1 for c in self.d["firmas"][k] if self.firmada(k, c)), "total": len(self.parte.profesores)})
        p = self.pendiente()
        return {"fecha": hoy, "huelgas": out, **({"pendiente": fecha_larga(p)} if p else {})}

    # ------------------------------------------------------------ panel
    def panel(self) -> dict:
        """Lo que ve jefatura: la jornada de hoy (o la anterior sin descargar) con los tres tipos."""
        hoy = mod_parte.hoy()
        p = self.pendiente()
        if self.d["fecha"] == hoy or p:
            j = self.d
        else:
            j = _vacia(hoy, self.d["tipos"])            # hoy aún no se ha tocado: los tres apagados
        total = len(self.parte.profesores)
        tipos = []
        for k in ORDEN:
            t = j["tipos"][k]
            cuenta = self.recuento(k) if j is self.d and t["activa"] else {"firman": 0, "secundan": 0, "no_afecta": 0, "otros": 0, "revisar": 0}
            tipos.append({"tipo": k, "titulo": TIPOS[k], **t, "horas": self.horas_texto(k, t) if (k != "parcial" or t["desde"]) else "",
                          "estado": self.estado_firma(k) if j is self.d else "apagada",
                          "firmadas": cuenta["firman"], "otros": cuenta["otros"], "sin_firma": cuenta["secundan"] + cuenta["revisar"],
                          "no_afecta": cuenta["no_afecta"], "revisar": cuenta["revisar"],
                          **({"franjas": [f["nombre"] for f in self.parte.franjas() if f["nombre"] in self._franjas_de_tipos(j, k)]}
                             if k == "parcial" and t.get("desde") and t.get("hasta") else {})})
        actual = j is self.d and bool(self.d["fecha"])
        return {"hoy": hoy, "hoy_largo": fecha_larga(hoy), "fecha": j["fecha"] or hoy, "fecha_larga": fecha_larga(j["fecha"] or hoy),
                "pendiente": fecha_larga(p) if p else None, "tipos": tipos, "total": total,
                "usada": actual and self.usada(), "terminada": actual and self.terminada(),
                "fin": _hm(self.fin_jornada()), "abre": _hm(self.apertura()), "descargada": j.get("descargada"),
                "horario": bool(self.horario and self.horario.hay()), "en_parte": len(j.get("en_parte", []))}

    def recuento(self, k) -> dict:
        """Para una huelga: cuántos la firman (no la secundan), cuántos la secundan, a cuántos no les afecta, otro motivo
        y cuántos hay que revisar (sin firma y sin horario para saber si les afectaba)."""
        out = {"firman": 0, "secundan": 0, "no_afecta": 0, "otros": 0, "revisar": 0}
        for c in self.parte.profesores:
            if c in self.d["otros"] or self._sustituido(c):
                out["otros"] += 1
            elif self.firmada(k, c):
                out["firman"] += 1
            else:
                a = self.afecta(c, k)
                out["no_afecta" if a is False else "revisar" if a is None else "secundan"] += 1
        return out

    def detalle(self) -> list:
        if not (self.d["fecha"] == mod_parte.hoy() or self.pendiente()):
            return []
        filas = []
        for pr in self.parte.lista_profesores():
            s = self.situacion(pr["codigo"])
            filas.append({"codigo": pr["codigo"], "nombre": pr["nombre"], "grupo": s["grupo"], "resultado": s["resultado"],
                          "firmas": {k: v for k, v in s["firmas"].items() if v}, "motivo": self.d["otros"].get(pr["codigo"]),
                          "nota": s["nota"], "afecta": s["afecta"]})
        return filas

    # ------------------------------------------------------------ listado del día (cierre)
    def _filas_listado(self):
        usados = self.tipos_usados()
        filas = []
        for pr in self.parte.lista_profesores():
            s = self.situacion(pr["codigo"])
            filas.append((pr, s, usados))
        return filas

    GRUPOS = [("revisar", "Revisar antes de dar por bueno", "#b3261e"),
              ("novino", "Secundan: no han venido (no han firmado)", "#8e2a1e"),
              ("parcial", "Secundan solo la huelga parcial (trabajan el resto del día)", "#9a6700"),
              ("sumo", "Firmaron y después se sumaron a la huelga", "#9a6700"),
              ("alguna", "Otras combinaciones (apuntadas por jefatura, con nota)", "#6d4fa0"),
              ("trabaja", "No secundan: trabajan (han firmado)", "#1e7d46"),
              ("nocuenta", "No les afecta: sin horario en las horas de huelga", "#555"),
              ("otro", "Ausentes por otro motivo (no cuentan como huelga)", "#555")]

    def celda(self, s, k) -> tuple:
        """(texto, clase) de la casilla de una huelga para un profesor, en el listado."""
        f = s["firmas"].get(k)
        if s["grupo"] == "otro":
            return "—", ""
        if f and f.get("retirada"):
            return f"↩ Se sumó {f['retirada']} (firmó {f['hora']})", "no"
        if f:
            return f"✓ Firma {f['hora']}" + (" (jefatura)" if f.get("por") == "jefatura" else ""), "si"
        if s["afecta"].get(k) is False:
            return "No le afecta", ""
        if s["afecta"].get(k) is None:
            return "✗ Sin firma (sin horario)", "no"
        return "✗ Sin firma", "no"

    def marcar_descargada(self, autor, formato):
        """Si la jornada ya ha terminado, el listado descargado es el definitivo y se puede abrir el día siguiente."""
        with self.lock:
            if self.usada() and self.terminada():
                self.d["descargada"] = {"cuando": datetime.now().strftime("%d/%m/%Y %H:%M"), "por": autor, "formato": formato}
                self._guardar()
                return True
        return False

    def nombre_archivo(self, ext) -> str:
        return f"huelga_{self.d['fecha'] or mod_parte.hoy()}.{ext}"

    def csv(self) -> bytes:
        usados = self.tipos_usados()
        b = io.StringIO()
        w = csv.writer(b, delimiter=";")
        provisional = "" if self.terminada() else " · PROVISIONAL (la jornada aún no ha terminado)"
        w.writerow([f"Huelga del {fecha_larga(self.d['fecha'] or mod_parte.hoy())}{provisional}"])
        titulos = dict((g, t) for g, t, _ in self.GRUPOS)
        w.writerow(["Profesor", "Situación", "Resultado"] + [f"{TIPOS[k]} ({self.horas_texto(k)})" for k in usados]
                   + ["Otro motivo", "Notas de jefatura"])
        orden = [g for g, _, _ in self.GRUPOS]
        for pr, s, _ in sorted(self._filas_listado(), key=lambda x: orden.index(x[1]["grupo"])):
            w.writerow([pr["nombre"], titulos[s["grupo"]], s["resultado"]] + [self.celda(s, k)[0] for k in usados]
                       + [self.d["otros"].get(pr["codigo"], ""), s["nota"]])
        return b.getvalue().encode("utf-8-sig")

    def listado_html(self, centro="IES Felipe Trigo", para_imprimir=True) -> str:
        e = html.escape
        usados = self.tipos_usados()
        fecha = self.d["fecha"] or mod_parte.hoy()
        filas = self._filas_listado()
        grupos = self.GRUPOS
        def cifras(k):
            r = self.recuento(k)
            return (f"No la secundan (firman): <b>{r['firman']}</b> · La secundan: <b>{r['secundan']}</b> · "
                    f"No les afecta: <b>{r['no_afecta']}</b> · Otro motivo: <b>{r['otros']}</b>"
                    + (f" · <span style='color:#b3261e'>Sin firma y sin horario cargado: <b>{r['revisar']}</b></span>" if r["revisar"] else ""))
        resumen = "".join(
            f"<div><b>{e(TIPOS[k])}</b> · {e(self.horas_texto(k))}"
            f"{(' · ' + e(self.d['tipos'][k]['nombre'])) if self.d['tipos'][k]['nombre'] else ''}<br>{cifras(k)}</div>" for k in usados)
        cab = "".join(f"<th>{e(TIPOS[k])}</th>" for k in usados)
        bloques = ""
        for g, titulo, color in grupos:
            sel = [(pr, s) for pr, s, _ in filas if s["grupo"] == g]
            if not sel:
                continue
            tr = ""
            for pr, s in sel:
                cel = "".join(f"<td class='{c}'>{e(t)}</td>" for t, c in (self.celda(s, k) for k in usados))
                extra = e(s["resultado"]) + (f"<div class='nota'>Nota: {e(s['nota'])}</div>" if s["nota"] else "")
                tr += f"<tr><td>{e(pr['nombre'])}</td>{cel}<td>{extra}</td></tr>"
            bloques += (f"<h2 style='border-color:{color}'>{e(titulo)} <span>({len(sel)})</span></h2>"
                        f"<table><thead><tr><th>Profesor</th>{cab}<th>Resultado</th></tr></thead><tbody>{tr}</tbody></table>")
        provisional = "" if self.terminada() else "<div class='prov'>PROVISIONAL: la jornada aún no ha terminado</div>"
        boton = "<div class='no-imprimir'><button onclick='window.print()'>Imprimir / guardar en PDF</button></div>" if para_imprimir else ""
        return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Huelga {e(fecha)}</title>
<style>
 body {{ font-family: Arial, sans-serif; margin: 0 4mm; color: #000; font-size: 10pt; }}
 h1 {{ font-size: 16pt; margin: 0 0 2px; }} .sub {{ color: #444; margin-bottom: 10px; }}
 .prov {{ border: 2px solid #b3261e; color: #b3261e; font-weight: bold; padding: 6px 10px; margin: 6px 0; border-radius: 6px; }}
 .res {{ display: grid; grid-template-columns: repeat({max(len(usados), 1)}, 1fr); gap: 8px; margin: 8px 0 6px; }}
 .res div {{ border: 1px solid #999; border-radius: 6px; padding: 6px 10px; }}
 h2 {{ font-size: 12pt; margin: 14px 0 6px; border-left: 6px solid; padding-left: 8px; }} h2 span {{ font-weight: normal; color: #555; }}
 table {{ width: 100%; border-collapse: collapse; page-break-inside: auto; }} tr {{ page-break-inside: avoid; }}
 th, td {{ border: 1px solid #000; padding: 3px 6px; text-align: left; }} th {{ background: #e4e4e4; }}
 td.si {{ color: #1e7d46; }} td.no {{ color: #b3261e; }} .nota {{ color: #444; font-style: italic; font-size: 9pt; margin-top: 2px; }}
 .pie {{ font-size: 8pt; color: #555; margin-top: 12px; }}
 @media print {{ .no-imprimir {{ display: none; }} }}
</style></head><body>
{boton}
<h1>Listado de la huelga · {e(fecha_larga(fecha))}</h1>
<div class="sub">{e(centro)} · Profesorado: {len(filas)}</div>
{provisional}
<div class="res">{resumen}</div>
{bloques}
<div class="pie">«Firma» = el profesor firmó con su PIN en la tablet de huelga (o jefatura por él, con nota) que NO secunda esa huelga.
«Sin firma» = tenía horario en las horas de esa huelga y no firmó. «No le afecta» = según su horario no tenía clase, guardia
ni otra tarea en esas horas: no cuenta. «Se sumó» = firmó y después retiró su firma a esa hora para sumarse a la huelga.
Los casos de «Revisar» no se pueden decidir solos (falta su horario o firmó antes de que se encendiera esa huelga).
Documento con datos personales: custodiar en jefatura de estudios. Generado el {datetime.now():%d/%m/%Y a las %H:%M}.</div>
</body></html>"""
