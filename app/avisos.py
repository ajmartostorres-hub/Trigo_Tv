"""
Avisos del parte de guardias y envío del informe mensual.

- Grupos sin cubrir: cuando una hora lleva «aviso_minutos» empezada y algún grupo sigue sin profesor, se avisa
  una sola vez por grupo a jefatura por correo y/o Telegram (además, la tablet y las pantallas lo resaltan).
- Informe mensual: el día elegido (por defecto el 1) a partir de la hora elegida se envía el informe del mes
  anterior a los destinatarios. Siempre se guarda una copia en datos/informes/AAAA-MM.html.

Las contraseñas (correo) y el token de Telegram no se guardan en config.json: van al almacén de claves de
Windows (keyring) y, si no está disponible, a avisos_claves.json en la carpeta de datos.
"""
import json
import logging
import re
import smtplib
import ssl
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path

import informes

log = logging.getLogger("trigotv")
SERVICIO = "TrigoTV-Avisos"
DEFECTO = {
    "correo": {"activo": False, "servidor": "", "puerto": 587, "seguridad": "starttls", "usuario": "", "remitente": "",
               "destinatarios": []},
    "telegram": {"activo": False, "chat_id": ""},
    "grupos_sin_cubrir": True,
    "informe": {"activo": False, "dia": 1, "hora": "08:00"},
}
RE_CORREO = re.compile(r"^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$")
TELEGRAM_API = "https://api.telegram.org"          # se puede cambiar en las pruebas


class Avisos:
    def __init__(self, carpeta: Path, cfg: dict, parte, guardar_config, al_alertar=lambda: None, centro=lambda: "IES Felipe Trigo"):
        self.carpeta, self.cfg, self.parte = carpeta, cfg, parte
        self.guardar_config, self.al_alertar, self.centro = guardar_config, al_alertar, centro
        self.dir_informes = carpeta / "informes"
        self.ruta_claves = carpeta / "avisos_claves.json"
        self.ruta_estado = self.dir_informes / "enviados.json"
        self.historial = []                         # últimos envíos (para el panel)
        self._reintento_g = self._reintento_i = 0.0
        self._alertas_vistas = set()
        self._keyring = None
        try:
            import keyring
            from keyring.backends import fail
            if not isinstance(keyring.get_keyring(), fail.Keyring):
                self._keyring = keyring
        except Exception:
            pass

    # ------------------------------------------------------------ configuración
    def conf(self) -> dict:
        c = json.loads(json.dumps(DEFECTO))
        guardada = self.cfg.get("avisos") or {}
        for k, v in guardada.items():
            if isinstance(v, dict) and isinstance(c.get(k), dict):
                c[k].update(v)
            else:
                c[k] = v
        return c

    def _secreto(self, nombre):
        if self._keyring:
            try:
                v = self._keyring.get_password(SERVICIO, nombre)
                if v:
                    return v
            except Exception:
                pass
        try:
            return json.loads(self.ruta_claves.read_text(encoding="utf-8")).get(nombre) or ""
        except Exception:
            return ""

    def _guardar_secreto(self, nombre, valor):
        if self._keyring:
            try:
                if valor:
                    self._keyring.set_password(SERVICIO, nombre, valor)
                else:
                    try:
                        self._keyring.delete_password(SERVICIO, nombre)
                    except Exception:
                        pass
                return
            except Exception:
                pass
        try:
            datos = json.loads(self.ruta_claves.read_text(encoding="utf-8"))
        except Exception:
            datos = {}
        if valor:
            datos[nombre] = valor
        else:
            datos.pop(nombre, None)
        self.ruta_claves.write_text(json.dumps(datos), encoding="utf-8")

    def para_panel(self) -> dict:
        c = self.conf()
        return {**c, "tiene_clave_correo": bool(self._secreto("correo")), "tiene_token_telegram": bool(self._secreto("telegram")),
                "almacen": "almacén de claves de Windows" if self._keyring else "archivo avisos_claves.json",
                "historial": self.historial[-20:][::-1], "informes": self.informes_guardados()}

    def cambiar(self, d: dict) -> dict:
        c = self.conf()
        co = d.get("correo") or {}
        if co:
            n = c["correo"]
            n["activo"] = bool(co.get("activo", n["activo"]))
            for k in ("servidor", "usuario", "remitente"):
                if k in co:
                    n[k] = str(co[k] or "").strip()[:120]
            if "puerto" in co:
                try:
                    n["puerto"] = int(co["puerto"])
                except (TypeError, ValueError):
                    raise ValueError("Puerto no válido")
                if not 1 <= n["puerto"] <= 65535:
                    raise ValueError("Puerto no válido")
            if "seguridad" in co:
                if co["seguridad"] not in ("starttls", "ssl", "ninguna"):
                    raise ValueError("Seguridad no válida")
                n["seguridad"] = co["seguridad"]
            if "destinatarios" in co:
                lista = co["destinatarios"]
                if isinstance(lista, str):
                    lista = re.split(r"[\s,;]+", lista)
                lista = [x.strip() for x in lista if x and x.strip()]
                malos = [x for x in lista if not RE_CORREO.match(x)]
                if malos:
                    raise ValueError("Correo no válido: " + ", ".join(malos))
                n["destinatarios"] = lista[:20]
            if n["remitente"] and not RE_CORREO.match(n["remitente"]):
                raise ValueError("El remitente no es un correo válido")
            if n["activo"] and not (n["servidor"] and n["destinatarios"]):
                raise ValueError("Para activar el correo hacen falta el servidor y al menos un destinatario")
            if co.get("clave"):
                self._guardar_secreto("correo", str(co["clave"]))
            if co.get("borrar_clave"):
                self._guardar_secreto("correo", "")
        te = d.get("telegram") or {}
        if te:
            n = c["telegram"]
            n["activo"] = bool(te.get("activo", n["activo"]))
            if "chat_id" in te:
                chat = str(te["chat_id"] or "").strip()
                if chat and not re.match(r"^-?\d{3,20}$|^@\w{4,40}$", chat):
                    raise ValueError("El chat de Telegram debe ser un número (por ejemplo -1001234567890) o @canal")
                n["chat_id"] = chat
            if te.get("token"):
                tok = str(te["token"]).strip()
                if not re.match(r"^\d{5,15}:[\w-]{20,60}$", tok):
                    raise ValueError("El token del bot no parece válido (es del tipo 123456789:AAH…)")
                self._guardar_secreto("telegram", tok)
            if te.get("borrar_token"):
                self._guardar_secreto("telegram", "")
            if n["activo"] and not n["chat_id"]:
                raise ValueError("Para activar Telegram hace falta el chat")
        if "grupos_sin_cubrir" in d:
            c["grupos_sin_cubrir"] = bool(d["grupos_sin_cubrir"])
        inf = d.get("informe") or {}
        if inf:
            n = c["informe"]
            n["activo"] = bool(inf.get("activo", n["activo"]))
            if "dia" in inf:
                try:
                    n["dia"] = int(inf["dia"])
                except (TypeError, ValueError):
                    raise ValueError("Día no válido")
                if not 1 <= n["dia"] <= 28:
                    raise ValueError("El día del informe tiene que ser del 1 al 28")
            if "hora" in inf:
                if not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", str(inf["hora"])):
                    raise ValueError("Hora no válida")
                n["hora"] = inf["hora"]
        self.cfg["avisos"] = c
        self.guardar_config({"avisos": c})
        return self.para_panel()

    # ------------------------------------------------------------ envío
    def _anotar(self, que, ok, detalle=""):
        self.historial.append({"cuando": datetime.now().strftime("%d/%m %H:%M"), "que": que, "ok": ok, "detalle": str(detalle)[:200]})
        self.historial = self.historial[-50:]
        (log.info if ok else log.warning)("Avisos: %s %s %s", que, "enviado" if ok else "NO enviado:", detalle)

    def _correo(self, asunto, texto, html=None, adjuntos=()):
        c = self.conf()["correo"]
        m = EmailMessage()
        m["Subject"], m["From"] = asunto, c["remitente"] or c["usuario"]
        m["To"] = ", ".join(c["destinatarios"])
        m.set_content(texto)
        if html:
            m.add_alternative(html, subtype="html")
        for nombre, datos, tipo in adjuntos:
            principal, sub = tipo.split("/")
            m.add_attachment(datos, maintype=principal, subtype=sub, filename=nombre)
        ctx = ssl.create_default_context()
        if c["seguridad"] == "ssl":
            srv = smtplib.SMTP_SSL(c["servidor"], c["puerto"], timeout=20, context=ctx)
        else:
            srv = smtplib.SMTP(c["servidor"], c["puerto"], timeout=20)
        with srv:
            if c["seguridad"] == "starttls":
                srv.starttls(context=ctx)
            clave = self._secreto("correo")
            if c["usuario"] and clave:
                srv.login(c["usuario"], clave)
            srv.send_message(m)

    def _telegram(self, texto):
        c = self.conf()["telegram"]
        token = self._secreto("telegram")
        if not token:
            raise ValueError("Falta el token del bot")
        datos = urllib.parse.urlencode({"chat_id": c["chat_id"], "text": texto, "disable_web_page_preview": "true"}).encode()
        with urllib.request.urlopen(f"{TELEGRAM_API}/bot{token}/sendMessage", datos, timeout=20) as r:
            res = json.loads(r.read().decode() or "{}")
        if not res.get("ok"):
            raise ValueError(res.get("description") or "Telegram no aceptó el mensaje")

    def enviar(self, asunto, texto, html=None, adjuntos=(), solo_correo=False) -> list:
        """Envía por los canales activos. Devuelve [(canal, ok, detalle)]."""
        c, out = self.conf(), []
        if c["correo"]["activo"]:
            try:
                self._correo(asunto, texto, html, adjuntos)
                out.append(("correo", True, ""))
            except Exception as e:
                out.append(("correo", False, e))
        if c["telegram"]["activo"] and not solo_correo:
            try:
                self._telegram(f"{asunto}\n\n{texto}")
                out.append(("telegram", True, ""))
            except Exception as e:
                out.append(("telegram", False, e))
        for canal, ok, det in out:
            self._anotar(f"{asunto} ({canal})", ok, det)
        if not out:
            self._anotar(asunto, False, "no hay ningún canal activo (correo o Telegram)")
        return out

    def probar(self) -> list:
        return [(c, ok, str(d)) for c, ok, d in self.enviar(
            "TrigoTV · prueba de avisos", f"Mensaje de prueba del parte de guardias ({self.centro()}). Si lo lees, los avisos funcionan.")]

    # ------------------------------------------------------------ grupos sin cubrir
    def revisar_grupos(self):
        pend = self.parte.pendientes_de_aviso()
        ids = {h["id"] for f in pend for h in f["huecos"]}
        if ids - self._alertas_vistas:               # algo nuevo en rojo: que tablet y pantallas se repinten ya
            self._alertas_vistas |= ids
            self.al_alertar()
        c = self.conf()
        if not pend or not c["grupos_sin_cubrir"] or not (c["correo"]["activo"] or c["telegram"]["activo"]):
            return
        if time.time() < self._reintento_g:
            return
        lineas = []
        for f in pend:
            lineas.append(f"{f['nombre']} ({f['inicio']}–{f['fin']}):")
            for h in f["huecos"]:
                lineas.append(f"  • {h['grupo'] or 'Grupo sin indicar'}{' · ' + h['aula'] if h['aula'] else ''} — falta {h['ausente_nombre']}")
            lineas.append("  De guardia: " + (", ".join(f["guardias"]) or "nadie"))
        n = len(ids)
        asunto = f"⚠️ {n} grupo{'s' if n > 1 else ''} sin profesor · {pend[0]['nombre']}"
        texto = "\n".join(lineas) + f"\n\nSiguen sin profesor {self.parte.ajustes.get('aviso_minutos', 5)} minutos después de empezar la hora."
        res = self.enviar(asunto, texto)
        if any(ok for _, ok, _ in res):
            self.parte.marcar_avisados(ids)
        else:
            self._reintento_g = time.time() + 300      # si falla, se reintenta a los 5 minutos

    # ------------------------------------------------------------ informe mensual
    def _estado(self) -> dict:
        try:
            return json.loads(self.ruta_estado.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def informes_guardados(self) -> list:
        return sorted((p.stem for p in self.dir_informes.glob("????-??.html")), reverse=True)[:24]

    def generar_informe(self, mes: str) -> str:
        if not re.match(r"^\d{4}-(0[1-9]|1[0-2])$", mes or ""):
            raise ValueError("Mes no válido (AAAA-MM)")
        h = informes.informe_html(self.parte, mes, self.centro(), datetime.now().strftime("%d/%m/%Y %H:%M"))
        self.dir_informes.mkdir(parents=True, exist_ok=True)
        (self.dir_informes / f"{mes}.html").write_text(h, encoding="utf-8")
        return h

    def _pdf(self, html_txt: str):
        """PDF con el Chromium de Playwright si está instalado (el mismo que descarga Raíces); si no, None."""
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                b = p.chromium.launch()
                pg = b.new_page()
                pg.set_content(html_txt, wait_until="load")
                pdf = pg.pdf(format="A4", print_background=True, margin={"top": "12mm", "bottom": "12mm", "left": "12mm", "right": "12mm"})
                b.close()
                return pdf
        except Exception as e:
            log.info("Informe: sin PDF (%s); se adjunta en HTML", e)
            return None

    def enviar_informe(self, mes: str) -> list:
        h = self.generar_informe(mes)
        desde, hasta, nombre = informes.periodo_mes(mes)
        d = self.parte.calcular(desde, hasta)
        t = d["totales"]
        resumen = (f"Días con parte: {t['dias']}\nHoras de guardia: {t['horas']} ({t['firmadas']} firmadas)\n"
                   f"Ausencias apuntadas: {t['ausencias']}\nGrupos sin profesor: {t['grupos']} "
                   f"({t['cubiertos']} atendidos, {t['sin_cubrir']} sin cubrir)")
        texto = f"Informe del parte de guardias de {nombre} ({self.centro()}).\n\n{resumen}\n\nEl informe completo va adjunto."
        pdf = self._pdf(h)
        adj = [(f"informe_guardias_{mes}.pdf", pdf, "application/pdf")] if pdf else [(f"informe_guardias_{mes}.html", h.encode("utf-8"), "text/html")]
        adj.append((f"guardias_{mes}.csv", self.parte.exportar_csv(desde, hasta), "text/csv"))
        res = self.enviar(f"📊 Informe de guardias · {nombre}", texto, html=None, adjuntos=adj, solo_correo=True)
        if self.conf()["telegram"]["activo"]:
            try:
                self._telegram(f"📊 Informe de guardias · {nombre}\n\n{resumen}" +
                               ("\n\nEl informe completo se ha enviado por correo." if self.conf()["correo"]["activo"] else ""))
                res.append(("telegram", True, ""))
            except Exception as e:
                res.append(("telegram", False, e))
                self._anotar(f"Informe {mes} (telegram)", False, e)
        return [(c, ok, str(det)) for c, ok, det in res]

    def revisar_informe(self):
        c = self.conf()["informe"]
        ahora = datetime.now()
        if not c["activo"] or ahora.day != c["dia"] or ahora.strftime("%H:%M") < c["hora"]:
            return
        mes = informes.mes_anterior(ahora.date())
        est = self._estado()
        if est.get(mes) or time.time() < self._reintento_i:
            return
        res = self.enviar_informe(mes)
        if any(ok for _, ok, _ in res):
            est[mes] = ahora.isoformat(timespec="seconds")
            self.ruta_estado.write_text(json.dumps(est, indent=1), encoding="utf-8")
        else:
            self._reintento_i = time.time() + 1800

    # ------------------------------------------------------------ hilo
    def hilo(self, cada=30):
        def bucle():
            while True:
                for f in (self.revisar_grupos, self.revisar_informe):
                    try:
                        f()
                    except Exception as e:
                        log.warning("Avisos: error en %s: %s", f.__name__, e)
                time.sleep(cada)
        threading.Thread(target=bucle, daemon=True, name="avisos").start()
