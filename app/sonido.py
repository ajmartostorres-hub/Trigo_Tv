"""
Sonido de guardias: el código que usan la tablet, la pantalla de jefatura y la sala de profesores para avisar
de los grupos que siguen sin profesor. Se sirve como /sonido.js (va dentro de un .py para que viaje en los
paquetes de actualización, que solo admiten .py, .html, .png…).

Qué hace (lo elige jefatura para cada sitio):
  · pitido   → dos tonos (si también hay voz, una campanilla antes de hablar).
  · voz      → «Atención. Segundo ESO B, en el aula 12, sigue sin profesor».
  · extreme  → además dice el nombre de quien ha firmado la guardia de esa hora y no está con ningún grupo:
               «Atención, Marta Romero Molina. Has firmado la guardia y segundo ESO B… sigue sin profesor».
Cuándo: cuando el grupo se pone en rojo (pasados los «minutos de aviso» de la hora) y, si se quiere, se repite
cada pocos minutos mientras siga solo. Usa la voz en español del propio ordenador (sin internet).
La pantalla del hall nunca lo recibe: el servidor solo manda «sonido» a las pantallas con guardias o parte.
"""

JS = r"""
(function () {
  "use strict";
  var cfg = null, ctx = null, ultima = [], dichos = {}, timer = null, avisoNodo = null, bloqueado = false;
  var ORD = { "1": "primero", "2": "segundo", "3": "tercero", "4": "cuarto", "5": "quinto", "6": "sexto" };

  function decirGrupo(g) {
    var t = String(g || "un grupo").replace(/\b([1-6])(?:\s?[º°]|o(?=\s))\s*/g, function (m, n) { return ORD[n] + " "; })
      .replace(/\b([1-6])\s?ª\s*/g, function (m, n) { return ORD[n].replace(/o$/, "a") + " "; })
      .replace(/\bBACH\b\.?/gi, "Bachillerato").replace(/\bBTO\b\.?/gi, "Bachillerato");
    return t.replace(/\s+/g, " ").trim();
  }
  function decirAula(a) {
    a = String(a || "").trim().replace(/\bLab\.?\s*/i, "laboratorio de ").replace(/\bBibl?\.?\s*$/i, "biblioteca");
    if (!a) return "";
    if (/^[A-Za-z]?\d/.test(a)) return "en el aula " + a;
    if (/^aula\b/i.test(a)) return "en el " + a.toLowerCase();
    return "en " + (/^(laboratorio|gimnasio|taller|sal[oó]n|patio|aula|biblioteca)/i.test(a) ? "el " + a.charAt(0).toLowerCase() + a.slice(1) : a);
  }
  function unir(xs) { return xs.length < 2 ? (xs[0] || "") : xs.slice(0, -1).join(", ") + " y " + xs[xs.length - 1]; }
  var NUM = ["", "un", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez"];

  /* lo que se dice para una hora: grupos = [{grupo, aula}], libres = nombres de quien ha firmado y no ha ido */
  function frase(grupos, libres, c) {
    c = c || cfg || {};
    if (!c.voz && !c.extreme) return "";
    var n = grupos.length, quien = c.extreme ? (libres || []) : [];
    var uno = function (h) { var a = decirAula(h.aula); return decirGrupo(h.grupo) + (a ? ", " + a : ""); };
    var hay = "hay " + (NUM[n] || n) + (n === 1 ? " grupo" : " grupos") + " sin profesor";
    var cuales = n === 1 ? uno(grupos[0]) + (decirAula(grupos[0].aula) ? "," : "") + " sigue sin profesor"
                         : hay + ": " + grupos.map(uno).join("; ").replace(/; ([^;]*)$/, "; y $1");
    if (quien.length) {
      var solo = quien.length === 1;
      return "Atención, " + unir(quien) + ". " + (solo ? "Has" : "Habéis") + " firmado la guardia y " + (c.voz ? cuales : hay) + ". " +
             (solo ? "Por favor, acude ya." : "Por favor, acudid ya.");
    }
    var t = n === 1 ? cuales : cuales.charAt(0).toUpperCase() + cuales.slice(1);
    return "Atención. " + t.charAt(0).toUpperCase() + t.slice(1) + ".";
  }

  function audio() {
    try {
      ctx = ctx || new (window.AudioContext || window.webkitAudioContext)();
      if (ctx.state === "suspended") ctx.resume();
      return ctx;
    } catch (e) { return null; }
  }
  function tonos(lista) {          // [[frecuencia, inicio, duración]]
    var a = audio(); if (!a) return;
    lista.forEach(function (t) {
      var o = a.createOscillator(), g = a.createGain(), ini = a.currentTime + t[1];
      o.type = "sine"; o.frequency.value = t[0]; o.connect(g); g.connect(a.destination);
      g.gain.setValueAtTime(0.0001, ini); g.gain.exponentialRampToValueAtTime(0.35, ini + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, ini + t[2]); o.start(ini); o.stop(ini + t[2] + 0.05);
    });
    setTimeout(comprobarBloqueo, 400);
  }
  function pitar() { tonos([[880, 0, 0.25], [880, 0.35, 0.25]]); }
  function campana() { tonos([[784, 0, 0.5], [523, 0.45, 0.7]]); }

  function voz() {
    var vs = (window.speechSynthesis && speechSynthesis.getVoices()) || [];
    return vs.find(function (v) { return /^es[-_]ES/i.test(v.lang) && v.localService; }) ||
           vs.find(function (v) { return /^es[-_]ES/i.test(v.lang); }) ||
           vs.find(function (v) { return /^es/i.test(v.lang); }) || null;
  }
  function hablar(texto) {
    if (!texto || !window.speechSynthesis) return;
    try {
      var u = new SpeechSynthesisUtterance(texto), v = voz();
      if (v) u.voice = v;
      u.lang = v ? v.lang : "es-ES"; u.rate = 0.95; u.pitch = 1; u.volume = 1;
      u.onerror = function (e) { if (e && e.error === "not-allowed") marcarBloqueo(true); };
      u.onstart = function () { marcarBloqueo(false); };
      speechSynthesis.speak(u);
    } catch (e) {}
  }
  if (window.speechSynthesis) { try { speechSynthesis.getVoices(); speechSynthesis.onvoiceschanged = function () {}; } catch (e) {} }

  /* si el navegador no deja sonar sin tocar la pantalla, se avisa con un botón pequeño */
  function comprobarBloqueo() { if (ctx && ctx.state === "suspended") marcarBloqueo(true); }
  function marcarBloqueo(si) {
    bloqueado = si;
    if (!si) { if (avisoNodo) { avisoNodo.remove(); avisoNodo = null; } return; }
    if (avisoNodo || !document.body) return;
    avisoNodo = document.createElement("button");
    avisoNodo.type = "button";
    avisoNodo.textContent = "🔇 Toca aquí para activar el sonido de guardias";
    avisoNodo.style.cssText = "position:fixed;left:50%;bottom:14px;transform:translateX(-50%);z-index:9999;font:600 16px system-ui,sans-serif;" +
      "background:#e05a5a;color:#fff;border:0;border-radius:999px;padding:10px 18px;box-shadow:0 6px 20px rgba(0,0,0,.4);cursor:pointer";
    avisoNodo.addEventListener("click", function () { audio(); hablar("Sonido de guardias activado."); marcarBloqueo(false); });
    document.body.appendChild(avisoNodo);
  }
  ["pointerdown", "keydown"].forEach(function (ev) {
    addEventListener(ev, function () { audio(); if (bloqueado) marcarBloqueo(false); }, { once: true, capture: true });
  });

  /* lista = [{id, franja, grupo, aula, libres: [nombres]}]: los grupos en rojo ahora mismo */
  function revisar(lista) {
    if (lista) ultima = lista;
    if (!cfg || !(cfg.pitido || cfg.voz || cfg.extreme)) return;
    var ahora = Date.now(), rep = (cfg.repetir || 0) * 60000, vivos = {};
    var toca = ultima.filter(function (g) {
      vivos[g.id] = 1;
      var t = dichos[g.id];
      return t == null || (rep > 0 && ahora - t >= rep - 5000);
    });
    Object.keys(dichos).forEach(function (k) { if (!vivos[k]) delete dichos[k]; });   // ya cubierto: si vuelve a quedarse solo, se avisa otra vez
    if (!toca.length) return;
    // se dicen juntos todos los grupos de la misma hora que siguen solos (aunque alguno se dijera hace poco)
    var porHora = {};
    ultima.forEach(function (g) { (porHora[g.franja] = porHora[g.franja] || []).push(g); });
    var horas = Object.keys(porHora).filter(function (f) { return toca.some(function (g) { return g.franja === f; }); });
    horas.forEach(function (f) { porHora[f].forEach(function (g) { dichos[g.id] = ahora; }); });
    var textos = horas.map(function (f) { return frase(porHora[f], porHora[f][0].libres || [], cfg); }).filter(Boolean);
    var hayVoz = textos.length > 0;
    if (!hayVoz) { if (cfg.pitido) pitar(); return; }
    if (cfg.pitido) { campana(); setTimeout(function () { textos.forEach(hablar); }, 1300); }
    else textos.forEach(hablar);
  }

  function configurar(c) {
    cfg = c && (c.pitido || c.voz || c.extreme) ? c : null;
    clearInterval(timer);
    if (cfg) { timer = setInterval(function () { revisar(); }, 20000); setTimeout(comprobarBloqueoInicial, 1500); }
    else marcarBloqueo(false);
  }
  function comprobarBloqueoInicial() {
    var a = audio();
    if (a && a.state === "suspended" && !(navigator.userActivation && navigator.userActivation.hasBeenActive)) marcarBloqueo(true);
  }
  function probar(c, texto) {
    var cc = c || cfg || { voz: true };
    if (!texto) texto = (cc.voz || cc.extreme) ? frase([{ grupo: "2º ESO B", aula: "12" }], cc.extreme ? ["Marta Romero"] : [], cc)
                                             : "";
    if (texto && cc.pitido) { campana(); setTimeout(function () { hablar(texto); }, 1300); }
    else if (texto) hablar(texto);
    else if (cc.pitido) pitar();
  }
  /* de los datos del parte (/api/parte: tablet y jefatura) */
  function deParte(P) {
    var out = [];
    ((P && P.franjas) || []).forEach(function (f) {
      var libres = (f.guardias || []).filter(function (g) {
        return g.estado === "firmado" && !(f.huecos || []).some(function (h) { return h.cubre === g.codigo; });
      }).map(function (g) { return g.nombre; });
      (f.huecos || []).forEach(function (h) {
        if (h.alerta && !h.cubre) out.push({ id: h.id, franja: f.nombre, grupo: h.grupo, aula: h.aula, libres: libres });
      });
    });
    return out;
  }
  /* de las guardias de las pantallas (/datos/guardias.json: sala de profesores) */
  function deGuardias(G) {
    var filas = (G && G.origen === "parte" && G.filas) || [], out = [];
    filas.forEach(function (f) {
      if (!f.alerta || f.estado === "firmado") return;
      var libres = filas.filter(function (x) { return x.franja === f.franja && !x.grupo && x.estado === "firmado"; })
                        .map(function (x) { return x.profesor; });
      out.push({ id: [f.franja, f.grupo, f.lugar].join("|"), franja: f.franja, grupo: f.grupo, aula: f.lugar, libres: libres });
    });
    return out;
  }
  window.TrigoSonido = { configurar: configurar, revisar: revisar, probar: probar, frase: frase, hablar: hablar,
                         deParte: deParte, deGuardias: deGuardias,
                         pitar: pitar, hayVoz: function () { return !!voz(); } };
})();
"""
