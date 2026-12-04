"""
Sorpresas («huevos de pascua») y modos de temporada de las pantallas de TrigoTV.

Sorpresa: algo que aparece de vez en cuando en las pantallas que elijas (una imagen o GIF subido, un emoji o un
texto, con o sin sonido), con un efecto (cruza la pantalla, rebota, llueve, sube como globos, aparece en el
centro, se asoma, baila). Puede salir cada X minutos, a horas fijas (p. ej. al empezar el recreo) o solo cuando
jefatura la lanza desde el panel. Se guardan en datos_centro/sorpresas.json; las imágenes y sonidos, en medios/.

Modo de temporada: decoración animada encima de las pantallas (nieve y luces en Navidad, murciélagos y telarañas
en Halloween, confeti en Carnaval…). «Automático» elige el de las fechas de hoy (Carnaval se calcula con la Pascua).

El código de las pantallas (efectos) va aquí dentro y se sirve como /sorpresas.js, igual que sonido.py: así
viaja en los paquetes de actualización, que no admiten .js sueltos.
Nada de esto lleva datos del profesorado: lo pueden mostrar también el hall y las tablets.
"""
import json
import re
import secrets
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

EFECTOS = ("cruzar", "cruzar-izq", "rebotar", "lluvia", "subir", "aparecer", "asomarse", "bailar")
MUESTRA = ("imagen", "emoji", "texto", "nada")
TAMANOS = ("pequeno", "mediano", "grande", "enorme")
ZONAS = ("arriba", "centro", "abajo", "aleatoria")
CUANDO = ("manual", "cada", "horas")
TEMAS = ("navidad", "halloween", "carnaval", "sanvalentin", "primavera", "libro", "fincurso")
MODOS = ("auto", "no") + TEMAS
INTENSIDADES = ("suave", "normal", "mucha")
NOMBRES_TEMA = {"navidad": "Navidad", "halloween": "Halloween", "carnaval": "Carnaval", "sanvalentin": "San Valentín",
                "primavera": "Primavera", "libro": "Día del Libro", "fincurso": "Fin de curso"}
# fechas del modo automático (mes, día) – Carnaval se calcula aparte. El primero que encaje, gana.
FECHAS = {"navidad": ((12, 1), (1, 7)), "halloween": ((10, 24), (11, 1)), "sanvalentin": ((2, 10), (2, 14)),
          "libro": ((4, 20), (4, 23)), "primavera": ((3, 21), (4, 5)), "fincurso": ((6, 12), (6, 30))}
RE_MEDIO = re.compile(r"^/medios/[a-f0-9]{32}\.(jpg|png|gif|webp|mp3|ogg|wav)$")
RE_HORA = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
RE_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RE_ID = re.compile(r"^[a-z0-9-]{1,40}$")
MAX = 40


def pascua(anio: int) -> date:
    """Domingo de Pascua (algoritmo de Meeus/Jones/Butcher)."""
    a, b, c = anio % 19, anio // 100, anio % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes = (h + l - 7 * m + 114) // 31
    dia = (h + l - 7 * m + 114) % 31 + 1
    return date(anio, mes, dia)


def rango_carnaval(anio: int):
    """Del jueves lardero al miércoles de ceniza."""
    p = pascua(anio)
    return p - timedelta(days=52), p - timedelta(days=46)


def tema_de_fecha(d: date) -> str:
    ini, fin = rango_carnaval(d.year)
    if ini <= d <= fin:
        return "carnaval"
    for tema, ((m1, d1), (m2, d2)) in FECHAS.items():
        a, b = (d.month, d.day), None
        if (m1, d1) <= (m2, d2):
            if (m1, d1) <= a <= (m2, d2):
                return tema
        elif a >= (m1, d1) or a <= (m2, d2):           # cruza el año (Navidad)
            return tema
    return ""


def calendario(anio: int) -> list:
    """Para el panel: cuándo sale cada tema en modo automático."""
    fmt = lambda m, d: f"{d} {'ene feb mar abr may jun jul ago sep oct nov dic'.split()[m - 1]}"
    ini, fin = rango_carnaval(anio)
    out = [{"tema": "carnaval", "desde": fmt(ini.month, ini.day), "hasta": fmt(fin.month, fin.day)}]
    for t, ((m1, d1), (m2, d2)) in FECHAS.items():
        out.append({"tema": t, "desde": fmt(m1, d1), "hasta": fmt(m2, d2)})
    orden = {t: i for i, t in enumerate(("sanvalentin", "carnaval", "primavera", "libro", "fincurso", "halloween", "navidad"))}
    return sorted(out, key=lambda x: orden[x["tema"]])


def _texto(v, n):
    return re.sub(r"\s+", " ", str(v or "")).strip()[:n]


def _entero(v, lo, hi, defecto):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return defecto


def _pantallas(v):
    return [x for x in (v if isinstance(v, list) else []) if isinstance(x, str) and RE_ID.match(x)][:30]


def limpiar_sorpresa(h: dict, i=0) -> dict:
    if not isinstance(h, dict):
        raise ValueError("Sorpresa no válida")
    nombre = _texto(h.get("nombre"), 50) or f"Sorpresa {i + 1}"
    hid = h.get("id") if isinstance(h.get("id"), str) and re.fullmatch(r"[a-f0-9]{8,16}", h["id"]) else secrets.token_hex(6)
    muestra = h.get("muestra") if h.get("muestra") in MUESTRA else "emoji"
    out = {"id": hid, "nombre": nombre, "activo": bool(h.get("activo", True)), "muestra": muestra,
           "imagen": h.get("imagen") if isinstance(h.get("imagen"), str) and RE_MEDIO.match(h["imagen"]) else "",
           "emoji": _texto(h.get("emoji"), 16), "texto": _texto(h.get("texto"), 80),
           "sonido": h.get("sonido") if isinstance(h.get("sonido"), str) and RE_MEDIO.match(h["sonido"]) else "",
           "volumen": _entero(h.get("volumen"), 0, 100, 80),
           "efecto": h.get("efecto") if h.get("efecto") in EFECTOS else "cruzar",
           "tamano": h.get("tamano") if h.get("tamano") in TAMANOS else "mediano",
           "duracion": _entero(h.get("duracion"), 2, 60, 8), "cantidad": _entero(h.get("cantidad"), 1, 40, 12),
           "zona": h.get("zona") if h.get("zona") in ZONAS else "aleatoria",
           "pantallas": _pantallas(h.get("pantallas")),
           "cuando": h.get("cuando") if h.get("cuando") in CUANDO else "cada",
           "cada_min": _entero(h.get("cada_min"), 1, 600, 30), "aleatorio": bool(h.get("aleatorio", True)),
           "horas": sorted({x for x in (h.get("horas") or []) if isinstance(x, str) and RE_HORA.match(x)})[:24],
           "desde": h.get("desde") if isinstance(h.get("desde"), str) and RE_HORA.match(h["desde"]) else "",
           "hasta": h.get("hasta") if isinstance(h.get("hasta"), str) and RE_HORA.match(h["hasta"]) else "",
           "dias": sorted({d for d in (h.get("dias") if isinstance(h.get("dias"), list) else [0, 1, 2, 3, 4])
                           if isinstance(d, int) and 0 <= d <= 6}),
           "fecha_desde": h.get("fecha_desde") if isinstance(h.get("fecha_desde"), str) and RE_FECHA.match(h["fecha_desde"]) else "",
           "fecha_hasta": h.get("fecha_hasta") if isinstance(h.get("fecha_hasta"), str) and RE_FECHA.match(h["fecha_hasta"]) else ""}
    if muestra == "imagen" and not out["imagen"]:
        raise ValueError(f"«{nombre}»: sube la imagen (o elige emoji o texto)")
    if muestra == "emoji" and not out["emoji"]:
        raise ValueError(f"«{nombre}»: escribe el emoji")
    if muestra == "texto" and not out["texto"]:
        raise ValueError(f"«{nombre}»: escribe el texto")
    if muestra == "nada" and not out["sonido"]:
        raise ValueError(f"«{nombre}»: si no se ve nada, tiene que tener sonido")
    if out["cuando"] == "horas" and not out["horas"]:
        raise ValueError(f"«{nombre}»: escribe a qué horas sale (por ejemplo 11:00)")
    return out


def limpiar_temporada(t) -> dict:
    t = t if isinstance(t, dict) else {}
    return {"modo": t.get("modo") if t.get("modo") in MODOS else "auto",
            "intensidad": t.get("intensidad") if t.get("intensidad") in INTENSIDADES else "normal",
            "acento": bool(t.get("acento", False)),
            "pantallas": _pantallas(t.get("pantallas")) if "pantallas" in t else ["hall", "sala"]}


EJEMPLOS = [
    {"nombre": "Un reno cruza la pantalla", "activo": False, "muestra": "emoji", "emoji": "🦌", "efecto": "cruzar",
     "tamano": "grande", "duracion": 10, "zona": "abajo", "pantallas": ["hall"], "cuando": "cada", "cada_min": 45,
     "fecha_desde": "", "fecha_hasta": ""},
    {"nombre": "Lluvia de corazones", "activo": False, "muestra": "emoji", "emoji": "💖", "efecto": "lluvia",
     "tamano": "mediano", "duracion": 8, "cantidad": 18, "pantallas": ["hall", "sala"], "cuando": "manual"},
    {"nombre": "¡Recreo!", "activo": False, "muestra": "texto", "texto": "¡A disfrutar del recreo! 🎉", "efecto": "aparecer",
     "tamano": "grande", "duracion": 5, "pantallas": ["hall"], "cuando": "horas", "horas": ["11:00"]},
]


class Sorpresas:
    def __init__(self, ruta: Path):
        self.ruta = ruta
        self.lock = threading.Lock()
        self.lanzada = None               # {"id", "n", "hasta"}: la que jefatura acaba de lanzar a mano
        try:
            d = json.loads(ruta.read_text(encoding="utf-8"))
        except Exception:
            d = {"temporada": {}, "sorpresas": EJEMPLOS}
        try:
            self.datos = self._limpiar(d)
        except ValueError:
            self.datos = {"temporada": limpiar_temporada(d.get("temporada")), "sorpresas": []}

    @staticmethod
    def _limpiar(d) -> dict:
        d = d if isinstance(d, dict) else {}
        lista = d.get("sorpresas") if isinstance(d.get("sorpresas"), list) else []
        if len(lista) > MAX:
            raise ValueError(f"Como mucho {MAX} sorpresas")
        out, ids = [], set()
        for i, h in enumerate(lista):
            x = limpiar_sorpresa(h, i)
            while x["id"] in ids:
                x["id"] = secrets.token_hex(6)
            ids.add(x["id"])
            out.append(x)
        return {"temporada": limpiar_temporada(d.get("temporada")), "sorpresas": out}

    def guardar(self, d) -> dict:
        nuevos = self._limpiar(d)
        with self.lock:
            self.datos = nuevos
            tmp = self.ruta.with_suffix(".tmp")
            tmp.write_text(json.dumps(nuevos, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(self.ruta)
        return nuevos

    def medios_en_uso(self) -> set:
        return {x for h in self.datos["sorpresas"] for x in (h["imagen"], h["sonido"]) if x}

    def tema_hoy(self, hoy: date = None) -> str:
        m = self.datos["temporada"]["modo"]
        if m == "no":
            return ""
        return tema_de_fecha(hoy or date.today()) if m == "auto" else m

    def lanzar(self, hid: str):
        h = next((x for x in self.datos["sorpresas"] if x["id"] == hid), None)
        if not h:
            raise ValueError("No existe esa sorpresa")
        self.lanzada = {"id": hid, "n": time.time_ns(), "hasta": time.time() + 90}

    def para_pantalla(self, pid: str, hoy: date = None) -> dict:
        """Lo que necesita una pantalla o tablet (pid = id de la pantalla, «tablet-guardias», «tablet-huelga»…)."""
        hoy = hoy or date.today()
        t = self.datos["temporada"]
        tema = self.tema_hoy(hoy)
        temporada = ({"tema": tema, "nombre": NOMBRES_TEMA[tema], "intensidad": t["intensidad"], "acento": t["acento"]}
                     if tema and pid in t["pantallas"] else None)
        iso = hoy.isoformat()
        huevos = [h for h in self.datos["sorpresas"] if h["activo"] and pid in h["pantallas"]
                  and (not h["fecha_desde"] or h["fecha_desde"] <= iso) and (not h["fecha_hasta"] or iso <= h["fecha_hasta"])]
        lanzar = None
        L = self.lanzada
        if L and time.time() < L["hasta"]:
            h = next((x for x in self.datos["sorpresas"] if x["id"] == L["id"]), None)
            if h and pid in h["pantallas"]:
                lanzar = {"n": str(L["n"]), "sorpresa": h}
        return {"temporada": temporada, "sorpresas": huevos, "lanzar": lanzar}

    def resumen(self) -> dict:
        hoy = date.today()
        tema = tema_de_fecha(hoy)
        return {**self.datos, "hoy": {"auto": tema, "nombre": NOMBRES_TEMA.get(tema, ""), "activo": self.tema_hoy(hoy)},
                "calendario": calendario(hoy.year), "nombres": NOMBRES_TEMA}


# =====================================================================================================
#  Código de las pantallas: /sorpresas.js
# =====================================================================================================
JS = r"""
(function () {
  "use strict";
  var capa = null, D = null, ultimoN = null, ultima = {}, siguiente = {}, horasHechas = {}, timer = null, previa = false;
  var temp = { tema: "", canvas: null, raf: 0, parts: [], decor: [], acentoAntes: null, vuelos: 0 };
  var reducido = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;

  function $capa() {
    if (!capa || !capa.isConnected) {
      capa = document.createElement("div");
      capa.id = "trigotv-fx";
      capa.setAttribute("aria-hidden", "true");
      capa.style.cssText = "position:fixed;inset:0;pointer-events:none;z-index:9000;overflow:hidden;contain:strict";
      document.body.appendChild(capa);
    }
    return capa;
  }
  var W = function () { return innerWidth; }, H = function () { return innerHeight; };
  var rnd = function (a, b) { return a + Math.random() * (b - a); };
  var TAM = { pequeno: 0.09, mediano: 0.16, grande: 0.28, enorme: 0.46 };
  function px(h) { return Math.round((TAM[h.tamano] || 0.16) * Math.min(W(), H())); }

  /* ------------------------------------------------------------------ una sorpresa */
  function pieza(h, tam) {
    var e;
    if (h.muestra === "imagen" && h.imagen) {
      e = document.createElement("img"); e.src = h.imagen; e.alt = "";
      e.style.cssText = "width:" + tam + "px;height:auto;max-height:" + tam * 1.6 + "px;object-fit:contain";
    } else if (h.muestra === "texto") {
      e = document.createElement("div"); e.textContent = h.texto;
      e.style.cssText = "font:800 " + Math.round(tam * 0.32) + "px system-ui,'Segoe UI',sans-serif;color:#fff;white-space:nowrap;" +
        "padding:.35em .8em;border-radius:.6em;background:var(--acento,#f2b134);color:var(--sobre-acento,#1a1205);box-shadow:0 .3em 1em rgba(0,0,0,.35)";
    } else {
      e = document.createElement("div"); e.textContent = h.emoji || "✨";
      e.style.cssText = "font-size:" + tam + "px;line-height:1;font-family:'Segoe UI Emoji','Noto Color Emoji','Apple Color Emoji',sans-serif";
    }
    e.style.position = "absolute"; e.style.left = "0"; e.style.top = "0"; e.style.willChange = "transform";
    $capa().appendChild(e);
    return e;
  }
  function y(h, alto) {
    var z = h.zona === "aleatoria" ? ["arriba", "centro", "abajo"][Math.floor(Math.random() * 3)] : h.zona;
    var f = { arriba: 0.08, centro: 0.42, abajo: 0.78 }[z] || 0.42;
    return Math.max(0, Math.min(H() - alto, f * H()));
  }
  function anim(e, frames, ms, easing) {
    var a = e.animate(frames, { duration: ms, easing: easing || "linear", fill: "forwards" });
    a.onfinish = function () { e.remove(); };
    return a;
  }
  function medir(e, cb) { requestAnimationFrame(function () { cb(e.offsetWidth || 100, e.offsetHeight || 100); }); }
  var EF = {
    "cruzar": function (h, ms, izq) {
      var e = pieza(h, px(h));
      medir(e, function (w, ht) {
        var yy = y(h, ht), a = izq ? W() + 20 : -w - 20, b = izq ? -w - 20 : W() + 20;
        var flip = izq && h.muestra !== "texto" ? " scaleX(-1)" : "";
        anim(e, [{ transform: "translate(" + a + "px," + yy + "px)" + flip }, { transform: "translate(" + (a + b) / 2 + "px," + (yy - ht * 0.15) + "px)" + flip, offset: 0.5 },
                 { transform: "translate(" + b + "px," + yy + "px)" + flip }], ms);
      });
    },
    "cruzar-izq": function (h, ms) { EF.cruzar(h, ms, true); },
    "rebotar": function (h, ms) {
      var e = pieza(h, px(h));
      medir(e, function (w, ht) {
        var fr = [], x = rnd(0, W() - w), yy = rnd(0, H() - ht), vx = W() * 0.35 * (Math.random() < 0.5 ? -1 : 1), vy = H() * 0.3, paso = 50;
        for (var t = 0; t <= ms; t += paso) {
          fr.push({ transform: "translate(" + x + "px," + yy + "px)", opacity: 1, offset: t / ms });
          x += vx * paso / 1000; yy += vy * paso / 1000;
          if (x < 0 || x > W() - w) { vx = -vx; x = Math.max(0, Math.min(W() - w, x)); }
          if (yy < 0 || yy > H() - ht) { vy = -vy; yy = Math.max(0, Math.min(H() - ht, yy)); }
        }
        fr[fr.length - 1].offset = 1; fr[fr.length - 1].opacity = 0;
        anim(e, fr, ms);
      });
    },
    "lluvia": function (h, ms) { muchos(h, ms, false); },
    "subir": function (h, ms) { muchos(h, ms, true); },
    "aparecer": function (h, ms) {
      var e = pieza(h, px(h));
      medir(e, function (w, ht) {
        var t = "translate(" + (W() - w) / 2 + "px," + (H() - ht) / 2 + "px)";
        anim(e, [{ transform: t + " scale(.1) rotate(-25deg)", opacity: 0 }, { transform: t + " scale(1.15) rotate(6deg)", opacity: 1, offset: 0.18 },
                 { transform: t + " scale(1) rotate(0)", opacity: 1, offset: 0.28 }, { transform: t + " scale(1)", opacity: 1, offset: 0.82 },
                 { transform: t + " scale(.6)", opacity: 0 }], ms, "ease-out");
      });
    },
    "asomarse": function (h, ms) {
      var e = pieza(h, px(h));
      medir(e, function (w, ht) {
        var x = h.zona === "arriba" ? rnd(0, W() - w) : h.zona === "centro" ? (W() - w) / 2 : rnd(W() * 0.05, W() * 0.95 - w);
        var abajo = H(), arriba = H() - ht * 0.9;
        anim(e, [{ transform: "translate(" + x + "px," + abajo + "px)" }, { transform: "translate(" + x + "px," + arriba + "px) rotate(-6deg)", offset: 0.25 },
                 { transform: "translate(" + x + "px," + arriba + "px) rotate(6deg)", offset: 0.5 }, { transform: "translate(" + x + "px," + arriba + "px) rotate(0)", offset: 0.75 },
                 { transform: "translate(" + x + "px," + abajo + "px)" }], ms, "ease-in-out");
      });
    },
    "bailar": function (h, ms) {
      var e = pieza(h, px(h));
      medir(e, function (w, ht) {
        var x = rnd(W() * 0.05, W() * 0.95 - w), yy = y(h, ht), t = "translate(" + x + "px," + yy + "px)", fr = [{ transform: t + " scale(0)", opacity: 0 }];
        for (var i = 1; i < 12; i++) fr.push({ transform: t + " scale(1) rotate(" + (i % 2 ? 14 : -14) + "deg) translateY(" + (i % 2 ? -ht * 0.12 : 0) + "px)", opacity: 1, offset: i / 13 });
        fr.push({ transform: t + " scale(0)", opacity: 0 });
        anim(e, fr, ms);
      });
    }
  };
  function muchos(h, ms, sube) {
    var n = Math.max(1, Math.min(40, h.cantidad || 12)), base = px(h) * 0.6;
    for (var i = 0; i < n; i++) (function (i) {
      setTimeout(function () {
        var tam = base * rnd(0.6, 1.25), e = pieza(h, tam);
        medir(e, function (w, ht) {
          var x = rnd(-w * 0.2, W() - w * 0.8), dur = ms * rnd(0.55, 0.9), giro = rnd(-180, 180), vaiv = rnd(-W() * 0.06, W() * 0.06);
          var a = sube ? H() + 10 : -ht - 10, b = sube ? -ht - 10 : H() + 10;
          anim(e, [{ transform: "translate(" + x + "px," + a + "px) rotate(0)" },
                   { transform: "translate(" + (x + vaiv) + "px," + (a + b) / 2 + "px) rotate(" + giro / 2 + "deg)", offset: 0.5 },
                   { transform: "translate(" + (x - vaiv * 0.5) + "px," + b + "px) rotate(" + giro + "deg)" }], dur, sube ? "ease-out" : "ease-in");
        });
      }, rnd(0, ms * 0.45));
    })(i);
  }
  function lanzar(h) {
    if (!h) return;
    if (h.sonido) { try { var a = new Audio(h.sonido); a.volume = (h.volumen == null ? 80 : h.volumen) / 100; a.play().catch(function () {}); } catch (e) {} }
    if (h.muestra === "nada") return;
    var ms = Math.max(2, Math.min(60, h.duracion || 8)) * 1000;
    (EF[h.efecto] || EF.cruzar)(h, reducido ? Math.min(ms, 4000) : ms);
  }

  /* ------------------------------------------------------------------ cuándo sale cada una */
  var pad = function (n) { return (n < 10 ? "0" : "") + n; };
  function enHorario(h, d) {
    var dia = (d.getDay() + 6) % 7, hm = pad(d.getHours()) + ":" + pad(d.getMinutes());
    if (h.dias && h.dias.length && h.dias.indexOf(dia) < 0) return false;
    if (h.desde && hm < h.desde) return false;
    if (h.hasta && hm > h.hasta) return false;
    return true;
  }
  function revisar() {
    if (!D || previa || document.hidden) return;
    var d = new Date(), ahora = d.getTime(), hm = pad(d.getHours()) + ":" + pad(d.getMinutes()), hoy = d.toDateString();
    (D.sorpresas || []).forEach(function (h) {
      if (!enHorario(h, d)) return;
      if (h.cuando === "cada") {
        var cada = h.cada_min * 60000;
        if (!siguiente[h.id]) siguiente[h.id] = ahora + (h.aleatorio ? rnd(0.3, 1) : 0.5) * cada;
        if (ahora >= siguiente[h.id]) { lanzar(h); siguiente[h.id] = ahora + (h.aleatorio ? rnd(0.6, 1.4) : 1) * cada; }
      } else if (h.cuando === "horas" && (h.horas || []).indexOf(hm) >= 0) {
        var k = h.id + hoy + hm;
        if (!horasHechas[k]) { horasHechas[k] = 1; lanzar(h); }
      }
    });
  }

  /* ------------------------------------------------------------------ modos de temporada */
  var ACENTO = { navidad: "#d63b3b", halloween: "#ff8a1f", carnaval: "#c64bff", sanvalentin: "#ff4f8b", primavera: "#ff8fc7", libro: "#c9a227", fincurso: "#2fb6ff" };
  var ESQUINAS = { navidad: ["🎄", "🎁"], halloween: ["🎃", "👻"], carnaval: ["🎭", "🎊"], sanvalentin: ["💘", "💌"], primavera: ["🌷", "🌼"], libro: ["📚", "📖"], fincurso: ["🎓", "☀️"] };
  var VUELAN = { halloween: "🦇", primavera: "🦋", navidad: "🦌", sanvalentin: "💕", fincurso: "🎈" };
  var CANTIDAD = { suave: 0.45, normal: 1, mucha: 2 };
  var CONFETI = ["#ff4f5e", "#ffd23f", "#3ec7ff", "#7cdb5a", "#c46bff", "#ff8a1f"];

  function quitarTemporada() {
    cancelAnimationFrame(temp.raf); temp.raf = 0; clearInterval(temp.vuelos);
    temp.decor.forEach(function (n) { n.remove(); }); temp.decor = []; temp.parts = [];
    if (temp.canvas) { temp.canvas.remove(); temp.canvas = null; }
    if (temp.acentoAntes !== null) { document.documentElement.style.setProperty("--acento", temp.acentoAntes); temp.acentoAntes = null; }
    temp.tema = "";
  }
  function decor(html, css) { var e = document.createElement("div"); e.innerHTML = html; e.style.cssText = "position:absolute;" + css; $capa().appendChild(e); temp.decor.push(e); return e; }
  function luces() {
    var n = Math.ceil(W() / 46), b = "";
    for (var i = 0; i < n; i++) b += '<i style="--c:' + ["#ff4f5e", "#ffd23f", "#3ec7ff", "#7cdb5a"][i % 4] + ";animation-delay:" + (i % 4) * 0.35 + 's"></i>';
    var e = decor('<style>#trigotv-luces i{display:inline-block;width:12px;height:18px;margin:0 17px;border-radius:50% 50% 45% 45%;background:var(--c);' +
      'box-shadow:0 0 10px 3px var(--c);transform:translateY(8px);animation:tt-luz 1.4s infinite alternate}' +
      '@keyframes tt-luz{from{opacity:1}to{opacity:.25;box-shadow:none}}</style>' +
      '<svg width="100%" height="24" preserveAspectRatio="none" viewBox="0 0 100 10" style="position:absolute;top:-6px;left:0"><path d="M0 2 Q 2.5 8 5 2 T 10 2 T 15 2 T 20 2 T 25 2 T 30 2 T 35 2 T 40 2 T 45 2 T 50 2 T 55 2 T 60 2 T 65 2 T 70 2 T 75 2 T 80 2 T 85 2 T 90 2 T 95 2 T 100 2" fill="none" stroke="#2d5a27" stroke-width="1"/></svg>' + b,
      "top:0;left:0;right:0;height:34px;white-space:nowrap;overflow:hidden");
    e.id = "trigotv-luces";
  }
  function telarana(lado) {
    var s = '<svg width="150" height="150" viewBox="0 0 100 100" style="opacity:.55' + (lado ? ";transform:scaleX(-1)" : "") + '"><g fill="none" stroke="#ddd" stroke-width=".8">';
    [0, 22, 45, 68, 90].forEach(function (a) { var r = a * Math.PI / 180; s += '<line x1="0" y1="0" x2="' + 100 * Math.cos(r) + '" y2="' + 100 * Math.sin(r) + '"/>'; });
    [20, 40, 60, 80].forEach(function (r) { var p = ""; [0, 22, 45, 68, 90].forEach(function (a, i) { var t = a * Math.PI / 180; p += (i ? " Q " + (r * 0.8) * Math.cos(t - 0.2) + " " + (r * 0.8) * Math.sin(t - 0.2) + " " : "M ") + r * Math.cos(t) + " " + r * Math.sin(t); }); s += '<path d="' + p + '"/>'; });
    s += '</g><line x1="70" y1="0" x2="70" y2="55" stroke="#ddd" stroke-width=".6"/><text x="62" y="68" font-size="16">🕷️</text></svg>';
    decor(s, "top:0;" + (lado ? "right:0" : "left:0"));
  }
  function esquinas(t) {
    var e = ESQUINAS[t]; if (!e) return;
    var tam = Math.round(Math.min(W(), H()) * 0.075);
    decor(e[0], "left:1.2%;bottom:1%;font-size:" + tam + "px;filter:drop-shadow(0 4px 8px rgba(0,0,0,.4));opacity:.85");
    decor(e[1], "right:1.2%;bottom:1%;font-size:" + tam + "px;filter:drop-shadow(0 4px 8px rgba(0,0,0,.4));opacity:.85");
  }
  function particulas(t, k) {
    var tipo = { navidad: "nieve", carnaval: "confeti", fincurso: "confeti", primavera: "petalo", sanvalentin: "corazon", libro: "letra", halloween: "hoja" }[t];
    if (!tipo || reducido) return;
    var c = document.createElement("canvas"); c.style.cssText = "position:absolute;inset:0;width:100%;height:100%";
    $capa().appendChild(c); temp.canvas = c;
    var g = c.getContext("2d"), n = Math.round((tipo === "nieve" ? 90 : 55) * k * Math.min(1.6, W() / 1280));
    function nueva(arriba) {
      var sube = tipo === "corazon";
      return { x: rnd(0, W()), y: arriba ? (sube ? H() + rnd(0, 40) : -rnd(0, 40)) : rnd(0, H()), r: tipo === "nieve" ? rnd(1.5, 4.5) : rnd(5, 11),
               vy: (tipo === "nieve" ? rnd(25, 70) : rnd(40, 95)) * (sube ? -1 : 1), vx: rnd(-15, 15), a: rnd(0, 6.28), va: rnd(-2, 2), f: rnd(0, 6.28),
               col: tipo === "confeti" ? CONFETI[Math.floor(rnd(0, CONFETI.length))] : tipo === "hoja" ? ["#c4581c", "#e08a1f", "#8a3b12"][Math.floor(rnd(0, 3))] : "",
               ch: "ABCDEFGHIJLMNÑOPRSTUVZ"[Math.floor(rnd(0, 22))] };
    }
    for (var i = 0; i < n; i++) temp.parts.push(nueva(false));
    var antes = performance.now();
    function paso(ahora) {
      var dt = Math.min(0.05, (ahora - antes) / 1000); antes = ahora;
      if (c.width !== W() || c.height !== H()) { c.width = W(); c.height = H(); }
      g.clearRect(0, 0, c.width, c.height);
      temp.parts.forEach(function (p, i) {
        p.f += dt; p.y += p.vy * dt; p.x += (p.vx + Math.sin(p.f * 1.3) * 18) * dt; p.a += p.va * dt;
        if (p.y > H() + 50 || p.y < -60 || p.x < -60 || p.x > W() + 60) { temp.parts[i] = nueva(true); return; }
        g.save(); g.translate(p.x, p.y); g.rotate(p.a);
        if (tipo === "nieve") { g.globalAlpha = 0.85; g.fillStyle = "#fff"; g.beginPath(); g.arc(0, 0, p.r, 0, 6.29); g.fill(); }
        else if (tipo === "confeti") { g.fillStyle = p.col; g.fillRect(-p.r / 2, -p.r / 4, p.r, p.r / 2 * (0.6 + Math.abs(Math.sin(p.f * 4)))); }
        else if (tipo === "petalo") { g.globalAlpha = 0.85; g.fillStyle = "#ffb3d4"; g.beginPath(); g.ellipse(0, 0, p.r, p.r / 2.2, 0, 0, 6.29); g.fill(); }
        else if (tipo === "hoja") { g.globalAlpha = 0.85; g.fillStyle = p.col; g.beginPath(); g.ellipse(0, 0, p.r, p.r / 2, 0, 0, 6.29); g.fill(); }
        else if (tipo === "corazon") { g.globalAlpha = 0.8; g.rotate(-p.a); g.font = (p.r * 2.4) + "px 'Segoe UI Emoji','Noto Color Emoji',sans-serif"; g.fillText("❤️", 0, 0); }
        else if (tipo === "letra") { g.globalAlpha = 0.5; g.fillStyle = "#f3e4b0"; g.font = "700 " + (p.r * 2.4) + "px Georgia,serif"; g.fillText(p.ch, 0, 0); }
        g.restore();
      });
      temp.raf = requestAnimationFrame(paso);
    }
    temp.raf = requestAnimationFrame(paso);
  }
  function temporada(t) {
    var tema = t && t.tema || "";
    var clave = tema ? tema + "|" + t.intensidad + "|" + !!t.acento : "";
    if (clave === temp.clave) return;
    quitarTemporada(); temp.clave = clave;
    if (!tema) return;
    temp.tema = tema;
    var k = CANTIDAD[t.intensidad] || 1;
    if (t.acento && ACENTO[tema]) {
      temp.acentoAntes = document.documentElement.style.getPropertyValue("--acento");
      document.documentElement.style.setProperty("--acento", ACENTO[tema]);
    }
    if (tema === "navidad") luces();
    if (tema === "halloween") { telarana(false); telarana(true); }
    esquinas(tema);
    particulas(tema, k);
    var v = VUELAN[tema];
    if (v && !reducido) {
      var volar = function () { lanzar({ muestra: "emoji", emoji: v, efecto: Math.random() < 0.5 ? "cruzar" : "cruzar-izq", tamano: "pequeno", zona: "arriba", duracion: 9 }); };
      temp.vuelos = setInterval(volar, (t.intensidad === "mucha" ? 12 : t.intensidad === "suave" ? 60 : 25) * 1000);
      setTimeout(volar, 2500);
    }
  }

  /* ------------------------------------------------------------------ datos */
  function aplicar(d) {
    D = d || { sorpresas: [] };
    temporada(D.temporada);
    if (D.lanzar && D.lanzar.n !== ultimoN) {
      if (ultimoN !== null || Date.now() - inicio < 120000) lanzar(D.lanzar.sorpresa);   // al abrir la página no se repite una vieja
      ultimoN = D.lanzar.n;
    }
  }
  var inicio = Date.now(), url = "";
  function cargar() {
    if (!url) return;
    fetch(url, { cache: "no-store" }).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) { if (d && !previa) aplicar(d); }).catch(function () {});
  }
  window.TrigoFx = {
    iniciar: function (pantalla, opciones) {
      opciones = opciones || {};
      previa = !!opciones.previa;
      url = "/datos/sorpresas.json" + (pantalla ? "?pantalla=" + encodeURIComponent(pantalla) : "");
      if (!previa) { cargar(); clearInterval(timer); timer = setInterval(revisar, 15000); setInterval(cargar, 10 * 60000); }
      addEventListener("message", function (e) {
        if (e.origin !== location.origin || !e.data) return;
        if (e.data.tipo === "fx-sorpresa") lanzar(e.data.sorpresa);
        if (e.data.tipo === "fx-temporada") { temp.clave = null; temporada(e.data.temporada); }
      });
    },
    recargar: cargar, lanzar: lanzar, temporada: temporada
  };
})();
"""
