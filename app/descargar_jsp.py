#!/usr/bin/env python3
"""
Macro de descarga del Principal.jsp (agenda de Raíces) con Google Chrome.

Hace lo mismo que harías a mano, pero sin intervención:
  1. Abre Chrome e inicia sesión en Raíces con usuario y contraseña
     (si la sesión anterior sigue abierta, la reutiliza; si Raíces pide el
     código de verificación fuera de la red del IES, lo pide y lo espera).
  2. Pulsa los botones configurados (p. ej. "Agenda").
  3. Recarga la página/marco del calendario.
  4. En vez de abrir F12 y guardar el archivo, escucha el tráfico de red
     y guarda directamente la respuesta del Principal.jsp en entrada/.

Uso:
  python3 descargar_jsp.py              descarga (sin ventana, para el servidor)
  python3 descargar_jsp.py --visible    descarga viendo el navegador (para probar)
  python3 descargar_jsp.py --explorar   inicia sesión, deja Chrome abierto y lista
                                        todas las páginas .jsp que se cargan
  python3 descargar_jsp.py --grabar     graba tus clics para sacar los selectores

Credenciales de Raíces (NUNCA en config.json): archivo credenciales.env junto
a este script, o variables de entorno:
  RAICES_USUARIO=mi_usuario
  RAICES_CLAVE=mi_contraseña
(en Linux: chmod 600 credenciales.env)

Requisitos: pip install playwright   (usa el Google Chrome ya instalado;
si no hay Chrome: python3 -m playwright install chromium)

Código de salida: 0 = descargado y válido, 1 = error.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
import extraer_eventos  # noqa: E402
from rutas import DATOS as DIR  # noqa: E402
import codigo2fa  # noqa: E402

# Menú de la izquierda de Raíces: Utilidades → Agenda personal
MENU_UTILIDADES = ["a:text-is('Utilidades'):visible", ":text-is('Utilidades'):visible", "text=/^\\s*Utilidades\\s*$/"]
MENU_AGENDA = [":text-is('Agenda personal'):below(:text-is('Utilidades'))",
               "a:text-is('Agenda personal'):visible", "text=/^\\s*Agenda personal\\s*$/"]

DESCARGA_POR_DEFECTO = {
    # Página de acceso de Raíces (la del botón "Acceso" de raices.madrid.org)
    "url_login": "https://raices.madrid.org/raiz_app/jsp/ComprobarMantenimiento.jsp",
    # Antes de escribir las credenciales: elegir el método "Usuario/Contraseña"
    "pasos_antes_login": [
        {"accion": "seleccionar", "selector": "select:visible", "opcion": "Usuario/Contraseña", "opcional": True, "timeout": 6},
        {"accion": "clic", "selector": ["text=/^\\s*Usuario\\s*\\/\\s*Contraseña/i"], "opcional": True, "timeout": 3}
    ],
    "selector_usuario": "input[type=text]:visible, input[type=email]:visible, input:not([type]):visible",
    "selector_clave": "input[type=password]:visible",
    "selector_entrar": [
        "button[type=submit]:visible", "input[type=submit]:visible",
        "button:has-text('Acceder'):visible", "button:has-text('Entrar'):visible",
        "input[value='Acceder']:visible", "input[value='Entrar']:visible"
    ],
    # Tras iniciar sesión: perfil "Profesorado" → Entrar → menú Utilidades → Agenda personal
    "perfil": "Profesorado",
    "pasos": [
        {"accion": "seleccionar", "selector": "select:visible", "opcion": "{perfil}", "opcional": True, "timeout": 20},
        {"accion": "clic", "selector": ["button:has-text('Entrar'):visible", "input[value='Entrar']:visible",
                                        "a:has-text('Entrar'):visible"], "opcional": True, "timeout": 8},
        {"accion": "esperar_selector", "selector": MENU_UTILIDADES, "timeout": 45},
        {"accion": "clic", "selector": MENU_UTILIDADES, "salvo_si_visible": MENU_AGENDA[0]},
        {"accion": "clic", "selector": MENU_AGENDA, "timeout": 10},
        {"accion": "esperar", "segundos": 4}
    ],
    # Si el calendario no llega a la primera: recargar la página y volver por el menú (como se hace a mano)
    "reintentos_agenda": 2,
    "pasos_volver_agenda": [
        {"accion": "esperar_selector", "selector": MENU_UTILIDADES, "timeout": 30},
        {"accion": "clic", "selector": MENU_UTILIDADES, "salvo_si_visible": MENU_AGENDA[0]},
        {"accion": "clic", "selector": MENU_AGENDA, "timeout": 10},
        {"accion": "esperar", "segundos": 3}
    ],
    # Código de verificación (solo fuera de la red del IES)
    "texto_2fa": "text=/c[oó]digo de verificaci[oó]n/i",
    "selector_codigo": ["input[autocomplete='one-time-code']", "input[type=number]", "input[type=tel]",
                        "input[type=text]", "input:not([type])"],
    "selector_verificar": ["button:has-text('Verificar'):visible", "input[value='Verificar']:visible",
                           "button:has-text('Aceptar'):visible", "button[type=submit]:visible"],
    "esperar_codigo_min": 10,
    "sesion_persistente": True,       # conserva la sesión entre descargas (menos códigos que meter)
    "patron_url": "Principal\\.jsp",
    "esperar_jsp_seg": 30,
    "navegador": "auto",
    "bloquear_imagenes": True,        # más rápido: no se descargan imágenes, fuentes ni vídeos
    "visible": False
}

INICIO = time.time()
RE_ERROR_LOGIN = re.compile(r"incorrect|err[oó]ne|no (es )?v[aá]lid|denegad|no autorizad|fallid|bloquead", re.I)
MENSAJE_2FA = ("Raíces pidió el código de verificación (2FA) y nadie lo introdujo a tiempo. Fuera de la red "
               "del IES hay que escribirlo en el programa o en Administración; dentro del centro no lo pide.")
PERFIL_NAVEGADOR = DIR / "navegador"          # sesión persistente de Raíces
CERROJO = DIR / "entrada" / ".descarga.lock"
COOKIES = DIR / "navegador_sesion.json"       # cookies de la última sesión buena (solo legible por el usuario)


def restaurar_sesion(ctx):
    try:
        estado = json.loads(COOKIES.read_text(encoding="utf-8"))
        ctx.add_cookies(estado.get("cookies", []))
        log("  (se reutiliza la sesión guardada de Raíces)")
    except FileNotFoundError:
        pass
    except Exception as e:
        log(f"  (no se pudo restaurar la sesión guardada: {e})")


def guardar_sesion(ctx):
    try:
        tmp = COOKIES.with_suffix(".tmp")
        tmp.write_text(json.dumps(ctx.storage_state(), ensure_ascii=False), encoding="utf-8")
        try:
            tmp.chmod(0o600)
        except Exception:
            pass
        tmp.replace(COOKIES)
    except Exception as e:
        log(f"  (no se pudo guardar la sesión: {e})")


def olvidar_sesion():
    """Borra la sesión guardada y el perfil del navegador (al cambiar de cuenta de Raíces)."""
    import shutil
    COOKIES.unlink(missing_ok=True)
    shutil.rmtree(PERFIL_NAVEGADOR, ignore_errors=True)


# ---------------------------------------------------------------- utilidades
def log(msg):
    print(f"{datetime.now():%d/%m %H:%M:%S}  {msg}", flush=True)


def cargar_config() -> dict:
    cfg = json.loads(json.dumps(DESCARGA_POR_DEFECTO))
    cfg["archivo_jsp"] = "entrada/Principal.jsp"
    ruta = DIR / "config.json"
    if ruta.exists():
        general = json.loads(ruta.read_text(encoding="utf-8"))
        cfg.update(general.get("descarga", {}))
        cfg["archivo_jsp"] = general.get("archivo_jsp", cfg["archivo_jsp"])
    return cfg


def credenciales_guardadas() -> tuple[str, str]:
    """Las que guardó el programa (Administrador de credenciales de Windows / llavero), para poder
    lanzar esta macro a mano sin escribir la contraseña en la consola."""
    try:
        import keyring
        u, c = keyring.get_password("TrigoTV-Raices", "usuario"), keyring.get_password("TrigoTV-Raices", "clave")
        if u and c:
            return u, c
    except Exception:
        pass
    try:
        import base64
        d = json.loads(base64.b64decode((DIR / ".credenciales_raices").read_text(encoding="utf-8")))
        return d["u"], d["c"]
    except Exception:
        return "", ""


def cargar_credenciales() -> tuple[str, str]:
    env = DIR / "credenciales.env"
    if env.exists():
        for linea in env.read_text(encoding="utf-8").splitlines():
            if "=" in linea and not linea.strip().startswith("#"):
                k, v = linea.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    usuario, clave = os.environ.get("RAICES_USUARIO", ""), os.environ.get("RAICES_CLAVE", "")
    if not usuario or not clave:
        usuario, clave = credenciales_guardadas()
    if not usuario or not clave:
        sys.exit("Faltan credenciales: define RAICES_USUARIO y RAICES_CLAVE "
                 "(archivo credenciales.env o variables de entorno)")
    return usuario, clave


def paginas(ctx):
    """Páginas abiertas, la más reciente primero (Raíces puede abrir su propia ventana)."""
    return [p for p in reversed(ctx.pages) if not p.is_closed()]


def marcos(ctx):
    for p in paginas(ctx):
        yield from p.frames


def buscar(ctx, selector, timeout: float = 15):
    """Busca el primer elemento visible que cumpla el selector (o alguno de la lista)
    en TODAS las ventanas y marcos."""
    lista = selector if isinstance(selector, list) else [selector]
    fin = time.time() + timeout
    while True:
        for sel in lista:
            for frame in marcos(ctx):
                try:
                    loc = frame.locator(sel).first
                    if loc.count() and loc.is_visible():
                        return loc
                except Exception:
                    pass
        if time.time() >= fin:
            raise TimeoutError(f"No se encontró {' / '.join(lista)} en {timeout:.0f}s")
        time.sleep(0.3)


def visible(ctx, selector) -> bool:
    try:
        buscar(ctx, selector, 0)
        return True
    except TimeoutError:
        return False


def marco(ctx, nombre: str):
    for f in marcos(ctx):
        if f.name == nombre or (nombre and nombre in f.url):
            return f
    raise LookupError(f"No existe el marco '{nombre}'")


def texto_de(ctx) -> str:
    partes = []
    for f in marcos(ctx):
        try:
            if f.locator("body").count():
                partes.append(f.locator("body").inner_text(timeout=2000))
        except Exception:
            pass
    return " ".join(partes)


def jsp_valido(texto: str) -> int:
    """Cuántos eventos trae el calendario (puede ser 0 si la agenda está vacía); -1 si no es la página del calendario."""
    try:
        return len(extraer_eventos.extraer(texto))
    except Exception:
        return -1


def esperar_carga(ctx, ms=2500):
    p = paginas(ctx)[0]
    try:
        p.wait_for_load_state("domcontentloaded", timeout=45000)
    except Exception:
        pass
    p.wait_for_timeout(ms)


# ---------------------------------------------------------------- navegador
RUTAS_CHROMIUM = ["/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser",
                  "/snap/bin/chromium", "/usr/bin/microsoft-edge"]


def abrir_navegador(p, cfg, visible_):
    """Abre un navegador instalado: Chrome, Edge (siempre está en Windows), Chromium...
    y como último recurso el Chromium propio de Playwright. Devuelve (contexto, cerrar).
    Con sesion_persistente, usa un perfil propio que conserva la sesión de Raíces."""
    pref = cfg.get("navegador", "auto")
    intentos = []
    if pref in ("auto", "chrome"):
        intentos.append(("Google Chrome", {"channel": "chrome"}))
    if pref in ("auto", "msedge", "edge"):
        intentos.append(("Microsoft Edge", {"channel": "msedge"}))
    if pref == "auto" and not sys.platform.startswith("win"):
        intentos += [(r, {"executable_path": r}) for r in RUTAS_CHROMIUM if Path(r).exists()]
    if pref not in ("auto", "chrome", "msedge", "edge"):     # ruta concreta a un ejecutable
        intentos.append((pref, {"executable_path": pref}))
    intentos.append(("Chromium de Playwright", {}))
    opciones = {"locale": "es-ES", "accept_downloads": True, "viewport": {"width": 1600, "height": 1000}}
    ultimo = None
    for nombre, extra in intentos:
        try:
            if cfg.get("sesion_persistente", True):
                PERFIL_NAVEGADOR.mkdir(parents=True, exist_ok=True)
                ctx = p.chromium.launch_persistent_context(str(PERFIL_NAVEGADOR), headless=not visible_, **extra, **opciones)
                log(f"Navegador: {nombre} (sesión persistente)")
                return ctx, ctx.close
            nav = p.chromium.launch(headless=not visible_, **extra)
            log(f"Navegador: {nombre}")
            return nav.new_context(**opciones), nav.close
        except Exception as e:
            ultimo = e
    raise RuntimeError("No se encontró ningún navegador compatible (Chrome, Edge o Chromium). "
                       f"Instala Google Chrome. Detalle: {str(ultimo).splitlines()[0] if ultimo else ''}")


def bloquear(espera_seg=900):
    """Evita dos descargas a la vez (comparten el perfil del navegador)."""
    CERROJO.parent.mkdir(parents=True, exist_ok=True)
    fin = time.time() + espera_seg
    avisado = False
    while True:
        try:
            fd = os.open(CERROJO, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            return
        except FileExistsError:
            try:
                if time.time() - CERROJO.stat().st_mtime > 1800:     # cerrojo abandonado
                    CERROJO.unlink(missing_ok=True)
                    continue
            except FileNotFoundError:
                continue
            if time.time() > fin:
                raise RuntimeError("Hay otra descarga en curso desde hace demasiado tiempo")
            if not avisado:
                log("Hay otra descarga en curso: esperando a que termine…")
                avisado = True
            time.sleep(2)


def desbloquear():
    CERROJO.unlink(missing_ok=True)


# ---------------------------------------------------------------- inicio de sesión
def ya_dentro(ctx, cfg, espera=20) -> bool:
    """Tras abrir la página de acceso: ¿la sesión anterior sigue abierta?"""
    fin = time.time() + espera
    while time.time() < fin:
        if visible(ctx, "text=/Selecci[oó]n de Perfil/i") or visible(ctx, "text=Agenda personal"):
            return True
        if visible(ctx, cfg["selector_clave"]) or visible(ctx, cfg["selector_usuario"]) or visible(ctx, "select:visible"):
            return False
        time.sleep(0.5)
    return False


def campo_codigo(ctx, cfg, usuario, espera=15):
    """El campo vacío donde va el código de verificación."""
    fin = time.time() + espera
    while time.time() < fin:
        for sel in cfg["selector_codigo"]:
            for frame in marcos(ctx):
                try:
                    loc = frame.locator(sel)
                    for k in range(loc.count()):
                        el = loc.nth(k)
                        if el.is_visible() and el.input_value() in ("",) and el.get_attribute("type") != "password":
                            return el
                except Exception:
                    pass
        time.sleep(0.5)
    raise RuntimeError("Raíces pide el código de verificación pero no se encuentra dónde escribirlo")


def verificacion_2fa(ctx, cfg, usuario):
    """Si Raíces pide el código de verificación, lo solicita (programa de escritorio o panel web)
    y lo introduce. Hasta 3 intentos."""
    espera = int(cfg.get("esperar_codigo_min", 10) * 60)
    intento = 0
    while visible(ctx, cfg["texto_2fa"]):
        intento += 1
        if intento > 3:
            raise RuntimeError("El código de verificación ha sido incorrecto tres veces")
        mensaje = ("Raíces pide el código de verificación que te ha llegado." if intento == 1
                   else "El código no era correcto (o ha caducado). Introduce el nuevo código.")
        plazo = f"{espera // 60} min" if espera >= 60 else f"{espera} s"
        log(f"Raíces pide el código de verificación (intento {intento}): esperando hasta "
            f"{plazo} a que alguien lo introduzca en el programa o en Administración")
        codigo2fa.pedir(mensaje, intento, espera)
        try:
            codigo = codigo2fa.esperar_codigo(espera)
        finally:
            codigo2fa.cancelar()
        if not codigo:
            raise RuntimeError(MENSAJE_2FA)
        log("  código recibido: introduciéndolo en Raíces")
        campo = campo_codigo(ctx, cfg, usuario)
        campo.fill(codigo)
        try:
            buscar(ctx, cfg["selector_verificar"], 5).click()
        except TimeoutError:
            campo.press("Enter")
        esperar_carga(ctx, 3000)


def describir_campo(loc) -> str:
    """Qué campo se ha rellenado (nombre/id, nunca el valor), para el registro."""
    try:
        return loc.evaluate("e => [e.tagName.toLowerCase(), e.type, e.name && 'name=' + e.name, e.id && 'id=' + e.id]"
                            ".filter(Boolean).join(' ')")
    except Exception:
        return "?"


def frases_de_error(texto_antes: str, texto_ahora: str) -> list:
    """Frases con pinta de error que NO estaban antes de pulsar «Entrar» (así no cuentan avisos fijos de la página)."""
    antes = set(l.strip() for l in texto_antes.splitlines())
    return [l.strip()[:160] for l in texto_ahora.splitlines()
            if l.strip() and l.strip() not in antes and RE_ERROR_LOGIN.search(l)]


def esperar_resultado_login(ctx, cfg, texto_antes, espera=40):
    """Tras pulsar «Entrar», espera a que pase algo: ("ok"|"2fa"|"error", detalle).
    Raíces encadena varias páginas (y a veces ventanas): no se da por fallido a la primera."""
    fin, inicio = time.time() + espera, time.time()
    while time.time() < fin:
        if visible(ctx, cfg["texto_2fa"]):
            return "2fa", ""
        if visible(ctx, "text=/Selecci[oó]n de Perfil/i") or visible(ctx, "text=Agenda personal"):
            return "ok", "pantalla de perfil o agenda"
        if visible(ctx, "iframe[src*='recaptcha'], iframe[src*='hcaptcha']"):
            return "error", "La página pide un CAPTCHA: hay que iniciar sesión a mano"
        p = paginas(ctx)[0]
        try:
            clave_en_ultima = any(f.locator(cfg["selector_clave"]).first.count() and
                                  f.locator(cfg["selector_clave"]).first.is_visible() for f in p.frames)
        except Exception:
            clave_en_ultima = True
        if not clave_en_ultima and time.time() - inicio > 3:
            return "ok", "ha desaparecido el formulario de acceso"
        errores = frases_de_error(texto_antes, texto_de(ctx))
        if errores and time.time() - inicio > 2:
            return "error", errores[0]
        time.sleep(0.7)
    return "error", "tras pulsar «Entrar» la página de acceso sigue igual"


def iniciar_sesion(ctx, cfg, usuario, clave):
    page = paginas(ctx)[0]
    log(f"Abriendo {cfg['url_login']}")
    page.goto(cfg["url_login"], wait_until="domcontentloaded", timeout=60000)
    if cfg.get("sesion_persistente", True) and ya_dentro(ctx, cfg):
        log("La sesión anterior de Raíces sigue abierta: no hace falta iniciar sesión")
        return
    if visible(ctx, cfg["selector_clave"]):
        log("  formulario de acceso ya a la vista")
    else:
        ejecutar_pasos(ctx, cfg, cfg.get("pasos_antes_login", []), "acceso")

    log("Introduciendo usuario y contraseña")
    campo_usuario = buscar(ctx, cfg["selector_usuario"], 30)
    campo_clave = buscar(ctx, cfg["selector_clave"])
    log(f"  campo de usuario: {describir_campo(campo_usuario)} · campo de contraseña: {describir_campo(campo_clave)}")
    campo_usuario.fill(usuario)
    campo_clave.fill(clave)
    texto_antes = texto_de(ctx)
    try:
        boton = buscar(ctx, cfg["selector_entrar"], 5)
        log(f"  botón: {describir_campo(boton)}")
        boton.click()
    except TimeoutError:
        log("  (sin botón de entrar reconocible: se pulsa Intro)")
        campo_clave.press("Enter")

    resultado, detalle = esperar_resultado_login(ctx, cfg, texto_antes)
    if resultado == "error":
        try:
            p = paginas(ctx)[0]
            log(f"  página: «{p.title()}» {p.url.split('?')[0]}")
        except Exception:
            pass
        log(f"  motivo: {detalle}")
        raise RuntimeError(f"Inicio de sesión fallido: {detalle}")
    if resultado == "2fa":
        verificacion_2fa(ctx, cfg, usuario)
        if visible(ctx, cfg["selector_clave"]) and not visible(ctx, "text=/Selecci[oó]n de Perfil/i"):
            raise RuntimeError("Inicio de sesión fallido después del código de verificación")
    log(f"Sesión iniciada ({detalle or 'código de verificación correcto'})")


# ---------------------------------------------------------------- pasos
def seleccionar(loc, opcion: str):
    """Elige en un <select> la opción cuyo texto contiene `opcion` (sin distinguir mayúsculas)."""
    valor = loc.evaluate("""(sel, buscado) => {
        const n = s => s.normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase().trim();
        const o = [...sel.options].find(o => n(o.text).includes(n(buscado)));
        return o ? o.value : null; }""", opcion)
    if valor is None:
        raise LookupError(f"No hay ninguna opción '{opcion}'")
    loc.select_option(value=valor)


def ejecutar_paso(ctx, cfg, paso: dict, etiqueta: str):
    acc = paso.get("accion")
    sel = paso.get("selector")
    t = paso.get("timeout", 20)
    page = paginas(ctx)[0]
    desc = (sel if isinstance(sel, str) else (sel or [""])[0]) or paso.get("marco") or paso.get("tecla") or paso.get("segundos") or ""
    log(f"  paso {etiqueta}: {acc} {desc}")
    if acc == "clic" and paso.get("salvo_si_visible") and visible(ctx, paso["salvo_si_visible"]):
        log("    (ya está desplegado: no hace falta)")
        return
    if acc == "clic":
        buscar(ctx, sel, t).click()
    elif acc == "escribir":
        buscar(ctx, sel, t).fill(paso["texto"])
    elif acc == "seleccionar":
        seleccionar(buscar(ctx, sel, t), paso["opcion"].replace("{perfil}", cfg.get("perfil", "")))
    elif acc == "tecla":
        page.keyboard.press(paso["tecla"])
    elif acc == "esperar":
        page.wait_for_timeout(paso.get("segundos", 2) * 1000)
    elif acc == "esperar_selector":
        buscar(ctx, sel, paso.get("timeout", 30))
    elif acc == "recargar":
        if paso.get("marco"):
            marco(ctx, paso["marco"]).evaluate("location.reload()")
        else:
            page.reload()
    else:
        raise ValueError(f"Acción desconocida: {acc}")


def ejecutar_pasos(ctx, cfg, pasos, nombre, parar_si=lambda: False):
    for i, paso in enumerate(pasos, 1):
        if parar_si():
            log("  agenda ya capturada: no hacen falta más pasos")
            return
        try:
            ejecutar_paso(ctx, cfg, paso, f"{nombre} {i}")
        except Exception as e:
            if paso.get("opcional"):
                log(f"    (opcional, se omite: {str(e).splitlines()[0][:120]})")
                continue
            raise
        esperar_carga(ctx, 300)


def esperar_calendario(ctx, patron, capturado, segundos):
    fin = time.time() + segundos
    inicio = time.time()
    while not capturado["texto"] and time.time() < fin:
        time.sleep(0.5)
        if time.time() - inicio > 5:
            leer_de_la_pagina(ctx, patron, capturado)
    if not capturado["texto"]:
        leer_de_la_pagina(ctx, patron, capturado)
    return bool(capturado["texto"])


def volver_a_la_agenda(ctx, cfg, intento):
    """Volver a entrar en la agenda por el menú (Utilidades → Agenda personal). No se recarga la página:
    la agenda llega por un formulario y recargar obligaría a «reenviar» los datos."""
    log(f"  no ha llegado el calendario: se vuelve a entrar en la agenda por el menú (intento {intento})")
    try:
        ejecutar_pasos(ctx, cfg, cfg.get("pasos_volver_agenda", []), f"reintento {intento}.")
    except Exception as e:
        log(f"    (no se pudo volver a la agenda: {str(e).splitlines()[0][:100]})")


def leer_de_la_pagina(ctx, patron, capturado):
    """Plan B: se lee el calendario directamente de lo que se ve en pantalla. Raíces carga la agenda
    con un formulario (POST) dentro de PuestosOrigenPerfil.jsp, así que no siempre llega como
    «Principal.jsp»: se miran primero los marcos con ese nombre y después todos los demás."""
    todos = list(marcos(ctx))
    orden = [f for f in todos if f.url and patron.search(f.url)] + [f for f in todos if not (f.url and patron.search(f.url))]
    for f in orden:
        try:
            texto = f.content()
        except Exception:
            continue
        if "timeFormat" not in texto or "events" not in texto:
            continue
        n = jsp_valido(texto)
        if n >= 0:
            capturado.update(texto=texto, eventos=n)
            donde = (f.url or "").split("?")[0].rsplit("/", 1)[-1] or "la página"
            log(f"  calendario leído de la página {donde} ({n} eventos)")
            return True
    return False


# ---------------------------------------------------------------- principal
def guardar_diagnostico(ruta, red):
    try:
        ruta.write_text("Páginas y peticiones cargadas durante la descarga (sin parámetros ni contraseñas)\n\n"
                        + "\n".join(red[-400:]) + "\n", encoding="utf-8")
        log(f"Diagnóstico de lo que se ha cargado en {ruta}")
    except Exception:
        pass


def descargar(cfg, visible: bool, explorar: bool = False) -> bool:
    from playwright.sync_api import sync_playwright

    usuario, clave = cargar_credenciales()
    destino = DIR / cfg["archivo_jsp"]
    destino.parent.mkdir(parents=True, exist_ok=True)
    patron = re.compile(cfg["patron_url"], re.I)
    capturado = {"texto": None, "eventos": 0}
    red = []                     # lo que se ha cargado (sin parámetros de la URL), para diagnosticar

    def al_responder(resp):
        url = resp.url
        try:
            tipo = resp.request.resource_type
        except Exception:
            tipo = "?"
        if tipo in ("document", "xhr", "fetch") or re.search(r"\.(jsp|do)\b", url, re.I):
            marca = ""
            try:
                if resp.status == 200 and tipo in ("document", "xhr", "fetch"):
                    b = resp.body()
                    marca = f" {len(b)} bytes" + ("  <<< CALENDARIO >>>" if b"timeFormat" in b and b"events" in b else "")
            except Exception:
                pass
            linea = f"{datetime.now():%H:%M:%S} {resp.status} {tipo:8} {url.split('?')[0]}{marca}"
            red.append(linea)
            if explorar:
                log("    [red] " + linea)
        nombre = url.split('?')[0].rsplit('/', 1)[-1]
        if not patron.search(url):
            # otro .jsp: solo se mira si trae dentro el calendario (FullCalendar)
            if capturado["texto"] or resp.status != 200 or not re.search(r"\.jsp", url, re.I) \
                    or "html" not in (resp.headers.get("content-type") or "html"):
                return
            try:
                cuerpo = resp.body()
            except Exception:
                return
            if b"timeFormat" not in cuerpo or b"events" not in cuerpo:
                return
            texto = cuerpo.decode("utf-8", errors="replace") if b"\xc3" in cuerpo else cuerpo.decode("latin-1")
            n = jsp_valido(texto)
            if n >= 0:
                capturado.update(texto=texto, eventos=n)
                log(f"  calendario encontrado en {nombre} con {n} eventos")
            return
        if resp.status != 200:
            log(f"    {nombre}: respuesta {resp.status} (se ignora)")
            return
        try:
            cuerpo = resp.body()
        except Exception as e:
            log(f"    {nombre}: no se pudo leer la respuesta ({str(e).splitlines()[0][:80]}); se leerá de la página")
            return
        try:
            texto = cuerpo.decode("utf-8")
        except UnicodeDecodeError:
            texto = cuerpo.decode("latin-1")
        n = jsp_valido(texto)
        if n >= 0:
            capturado.update(texto=texto, eventos=n)
            log(f"  capturado {nombre} con {n} eventos")
        else:
            log(f"    {nombre} recibido ({len(cuerpo)} bytes) pero sin calendario dentro")

    bloquear()
    try:
        ok = _descargar(cfg, visible, explorar, usuario, clave, destino, patron, capturado, al_responder)
        if explorar or not ok:
            guardar_diagnostico(destino.parent / "diagnostico_red.txt", red)
        return ok
    except Exception:
        guardar_diagnostico(destino.parent / "diagnostico_red.txt", red)
        raise
    finally:
        desbloquear()
        codigo2fa.cancelar()


def _descargar(cfg, visible, explorar, usuario, clave, destino, patron, capturado, al_responder):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        ctx, cerrar = abrir_navegador(p, cfg, visible)
        ctx.on("response", al_responder)
        if cfg.get("bloquear_imagenes", True):
            ctx.route("**/*", lambda ruta: ruta.abort() if ruta.request.resource_type in ("image", "media", "font")
                      else ruta.continue_())
        if cfg.get("sesion_persistente", True):
            restaurar_sesion(ctx)
        if not ctx.pages:
            ctx.new_page()
        ctx.on("page", lambda pg: log("  (Raíces ha abierto otra ventana: se sigue en ella)"))
        try:
            iniciar_sesion(ctx, cfg, usuario, clave)
            ejecutar_pasos(ctx, cfg, cfg["pasos"], "", parar_si=lambda: bool(capturado["texto"]) and not explorar)

            if explorar:
                log("Modo explorar: navega a mano; se listan los .jsp que se cargan. Cierra el navegador para terminar.")
                while paginas(ctx):
                    time.sleep(1)
                return False

            esperar_calendario(ctx, patron, capturado, min(15, cfg["esperar_jsp_seg"]))
            for intento in range(1, int(cfg.get("reintentos_agenda", 2)) + 1):
                if capturado["texto"]:
                    break
                volver_a_la_agenda(ctx, cfg, intento)
                esperar_calendario(ctx, patron, capturado, cfg["esperar_jsp_seg"])
            if not capturado["texto"]:
                for f in marcos(ctx):
                    if f.url and not f.url.startswith("about:"):
                        log(f"    marco abierto: {f.name or '-'} · {f.url.split('?')[0]}")
                raise RuntimeError("Se llegó a la agenda pero no se recibió el calendario (Principal.jsp)")
            if cfg.get("sesion_persistente", True):
                guardar_sesion(ctx)
        except Exception as e:
            log(f"ERROR: {str(e).splitlines()[0]}")
            captura = destino.parent / "error_descarga.png"
            try:
                paginas(ctx)[0].screenshot(path=str(captura), full_page=True)
                log(f"Captura de pantalla del error en {captura}")
            except Exception:
                pass
        finally:
            try:
                cerrar()
            except Exception:
                pass

    if not capturado["texto"]:
        log(f"No se capturó ninguna respuesta válida que coincida con '{cfg['patron_url']}'")
        return False

    tmp = destino.with_suffix(".descargando")
    tmp.write_text(capturado["texto"], encoding="utf-8")
    tmp.replace(destino)   # atómico: el servidor nunca ve un archivo a medias
    log(f"Guardado en {destino} ({capturado['eventos']} eventos) en {time.time() - INICIO:.0f} s")
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description="Descarga el Principal.jsp de Raíces")
    ap.add_argument("--visible", action="store_true", help="ver el navegador mientras trabaja")
    ap.add_argument("--explorar", action="store_true", help="iniciar sesión y listar los .jsp que se cargan")
    ap.add_argument("--grabar", action="store_true", help="grabar tus clics para obtener los selectores")
    args = ap.parse_args(argv)
    cfg = cargar_config()

    if args.grabar:
        log("Se abre Chrome con el grabador: haz el recorrido a mano y copia los selectores "
            "a config.json → descarga → pasos")
        orden = [sys.executable, "-m", "playwright", "codegen", "--target", "python"]
        if cfg.get("navegador") in ("auto", "chrome"):
            orden += ["--channel", "chrome"]
        subprocess.run(orden + [cfg["url_login"]])
        return

    ok = descargar(cfg, visible=args.visible or args.explorar or cfg.get("visible", False), explorar=args.explorar)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
