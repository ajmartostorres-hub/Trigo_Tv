#!/usr/bin/env python3
"""
TrigoTV (IES Felipe Trigo, Móstoles) — programa de escritorio.

- La primera vez pide el usuario y la contraseña de Raíces, los comprueba
  haciendo una descarga real y los guarda en el almacén seguro del sistema.
- Arranca el kiosko (servidor web + descargas) en segundo plano y deja un
  icono en la bandeja del sistema (junto al reloj) con estas opciones:
    Abrir TrigoTV · Administración · Actualizar agenda ahora ·
    Cerrar sesión de Raíces (e introducir otras credenciales) ·
    Iniciar con el ordenador · Abrir carpeta de datos · Salir
- Se registra para arrancar solo cada vez que se inicia el ordenador.

Uso:
  TrigoTV                    arranque normal
  TrigoTV --segundo-plano    arranque automático (no abre nada si ya hay credenciales)
  TrigoTV --ventana          usa una ventana de control en vez del icono de la bandeja
  TrigoTV --descargar        (uso interno) ejecuta una descarga de la agenda y termina
"""
import argparse
import json
import logging
import os
import queue
import re
import subprocess
import sys
import threading
import webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path


# ----------------------------------------------------------------------
#  Preparación (antes de importar nada del kiosko)
# ----------------------------------------------------------------------
def preparar_salida():
    """En el .exe sin consola stdout/stderr son None y cualquier print fallaría."""
    if sys.stdout is None or sys.stderr is None:
        nulo = open(os.devnull, "w", encoding="utf-8")
        sys.stdout = sys.stdout or nulo
        sys.stderr = sys.stderr or nulo
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def configurar_registro():
    from rutas import DATOS
    raiz = logging.getLogger()
    raiz.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s  %(levelname)-7s %(message)s", "%d/%m %H:%M:%S")
    archivo = RotatingFileHandler(DATOS / "kiosko.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    archivo.setFormatter(fmt)
    raiz.addHandler(archivo)
    if sys.stderr and hasattr(sys.stderr, "isatty") and sys.stderr.isatty():
        consola = logging.StreamHandler()
        consola.setFormatter(fmt)
        raiz.addHandler(consola)


def imagen_icono(estado="ok", tam=64):
    """Icono dibujado al vuelo: cuadrado amarillo 'IES' con un punto de estado."""
    from PIL import Image, ImageDraw, ImageFont
    from rutas import RECURSOS
    base = RECURSOS / "icono.png"
    if base.exists():
        img = Image.open(base).convert("RGBA").resize((tam, tam), Image.LANCZOS)
    else:
        img = Image.new("RGBA", (tam, tam), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([0, 0, tam - 1, tam - 1], radius=tam // 6, fill=(242, 177, 52, 255))
        try:
            fuente = ImageFont.load_default(size=int(tam * 0.36))
        except TypeError:
            fuente = ImageFont.load_default()
        d.text((tam / 2, tam / 2), "IES", fill=(15, 23, 32, 255), font=fuente, anchor="mm")
    color = {"ok": (111, 194, 160), "error": (224, 90, 90), "pausa": (159, 176, 194)}.get(estado)
    if color:
        d = ImageDraw.Draw(img)
        r = tam // 5
        d.ellipse([tam - r * 2 - 1, tam - r * 2 - 1, tam - 1, tam - 1], fill=color + (255,), outline=(15, 23, 32, 255), width=max(1, tam // 32))
    return img


def _luz(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4 for v in c]
    return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]


def _contraste(a, b):
    x, y = _luz(a), _luz(b)
    return (max(x, y) + .05) / (min(x, y) + .05)


def _mezclar(a, b, t):
    x = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    y = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(p + (q - p) * t):02x}" for p, q in zip(x, y))


def colores_tema(base: dict) -> dict:
    """Colores de las ventanas a partir del tema guardado en Administración → Apariencia."""
    c = dict(base)
    try:
        from rutas import DATOS
        tema = json.loads((DATOS / "apariencia.json").read_text(encoding="utf-8")).get("colores") or {}
    except Exception:
        tema = {}
    valido = lambda v: isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v)
    for propio, del_tema in (("fondo", "fondo"), ("panel", "panel"), ("panel2", "panel2"), ("borde", "borde"),
                             ("texto", "texto"), ("suave", "suave"), ("acento", "acento"), ("error", "festivo"), ("ok", "media")):
        if valido(tema.get(del_tema)):
            c[propio] = tema[del_tema].lower()
    c["sobre_acento"] = "#1a1205" if _contraste(c["acento"], "#1a1205") >= _contraste(c["acento"], "#ffffff") else "#ffffff"
    c["acento_activo"] = _mezclar(c["acento"], c["texto"], .18)
    return c


def abrir_carpeta(ruta: Path):
    if sys.platform == "win32":
        os.startfile(ruta)  # noqa
    else:
        subprocess.Popen(["xdg-open", str(ruta)])


# ----------------------------------------------------------------------
#  Interfaz
# ----------------------------------------------------------------------
class App:
    COLOR_BASE = COLOR = {"fondo": "#0f1720", "panel": "#17222e", "panel2": "#1e2b39", "borde": "#2a3a4b",
             "texto": "#eef3f8", "suave": "#9fb0c2", "acento": "#f2b134", "error": "#ff9b9b", "ok": "#6fc2a0"}

    def __init__(self, nucleo, segundo_plano=False, forzar_ventana=False):
        import tkinter as tk
        from tkinter import ttk
        self.tk, self.ttk = tk, ttk
        self.nucleo = nucleo
        self.segundo_plano = segundo_plano
        self.forzar_ventana = forzar_ventana
        self.cola = queue.Queue()
        self.icono = None
        self.ventana_control = None
        self.dialogo = None
        self.dialogo_2fa = None
        self.pedido_2fa_visto = None
        self.ultimo_aviso = None

        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("TrigoTV")
        try:
            from PIL import ImageTk
            self._foto = ImageTk.PhotoImage(imagen_icono(None, 64))
            self.root.iconphoto(True, self._foto)
        except Exception:
            pass
        self.COLOR = colores_tema(self.COLOR_BASE)
        self._estilos()

    # ---------------------------------------------------- utilidades
    def _actualizar_tema(self):
        """Si el tema guardado ha cambiado, las ventanas toman los nuevos colores."""
        nuevo = colores_tema(self.COLOR_BASE)
        if nuevo == self.COLOR:
            return False
        self.COLOR = nuevo
        self._estilos()
        for w in (self.ventana_control, self.dialogo, self.dialogo_2fa):
            try:
                if w is not None and w.winfo_exists():
                    w.configure(bg=nuevo["panel"])
            except Exception:
                pass
        return True

    def _estilos(self):
        c = self.COLOR
        s = self.ttk.Style(self.root)
        try:
            s.theme_use("clam")
        except Exception:
            pass
        s.configure(".", background=c["panel"], foreground=c["texto"], fieldbackground=c["panel2"],
                    bordercolor=c["borde"], font=("Segoe UI", 10))
        s.configure("TFrame", background=c["panel"])
        s.configure("TLabel", background=c["panel"], foreground=c["texto"])
        s.configure("Suave.TLabel", foreground=c["suave"])
        s.configure("Titulo.TLabel", font=("Segoe UI", 14, "bold"))
        s.configure("Error.TLabel", foreground=c["error"])
        s.configure("Ok.TLabel", foreground=c["ok"])
        s.configure("TCheckbutton", background=c["panel"], foreground=c["texto"])
        s.map("TCheckbutton", background=[("active", c["panel"])])
        s.configure("TEntry", foreground=c["texto"], insertcolor=c["texto"], padding=6)
        s.configure("TButton", background=c["panel2"], foreground=c["texto"], padding=(12, 7), borderwidth=1)
        s.map("TButton", background=[("active", c["borde"]), ("disabled", c["panel"])],
              foreground=[("disabled", c["suave"])])
        s.configure("Primario.TButton", background=c["acento"], foreground=c.get("sobre_acento", "#1a1205"), font=("Segoe UI", 10, "bold"))
        s.map("Primario.TButton", background=[("active", c.get("acento_activo", c["acento"])), ("disabled", c["borde"])],
              foreground=[("disabled", c["suave"])])
        s.configure("Horizontal.TProgressbar", background=c["acento"], troughcolor=c["panel2"])

    def en_interfaz(self, fn, *args):
        """Ejecuta fn en el hilo de la interfaz (los menús de la bandeja llegan desde otro hilo)."""
        self.cola.put((fn, args))

    def _atender_cola(self):
        try:
            while True:
                fn, args = self.cola.get_nowait()
                try:
                    fn(*args)
                except Exception:
                    logging.getLogger("kiosko").exception("Error en la interfaz")
        except queue.Empty:
            pass
        self.root.after(150, self._atender_cola)

    def _al_frente(self, win):
        win.deiconify()
        win.lift()
        win.attributes("-topmost", True)
        win.after(400, lambda: win.attributes("-topmost", False))
        win.focus_force()

    def _centrar(self, win):
        win.update_idletasks()
        w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        x = (win.winfo_screenwidth() - w) // 2
        y = (win.winfo_screenheight() - h) // 3
        win.geometry(f"+{x}+{y}")

    def avisar(self, titulo, texto):
        if self.icono is not None:
            try:
                self.icono.notify(texto, titulo)
                return
            except Exception:
                pass

    # ---------------------------------------------------- arranque
    def ejecutar(self):
        from tkinter import messagebox
        try:
            self.nucleo.arrancar()
        except OSError:
            messagebox.showinfo(
                "TrigoTV",
                f"TrigoTV ya está en marcha (o el puerto {self.nucleo.puerto} está ocupado por otro programa).\n\n"
                "Se abrirá TrigoTV en el navegador.")
            webbrowser.open(self.nucleo.url())
            self.root.destroy()
            return

        self.root.after(150, self._atender_cola)
        self.root.after(5000, self._vigilar)
        self.root.after(2000, self._vigilar_2fa)

        if not self.nucleo.hay_credenciales():
            self.root.after(200, lambda: self.pedir_credenciales(primera=True))
        else:
            self.root.after(200, self._tras_credenciales)

        self._iniciar_bandeja()
        self.root.mainloop()

    def _tras_credenciales(self):
        if self.nucleo.clave_admin_nueva:
            self.mostrar_admin_inicial(self.nucleo.clave_admin_nueva)
            self.nucleo.clave_admin_nueva = None
        elif not self.segundo_plano and self.icono is not None:
            self.avisar("TrigoTV", "TrigoTV está en marcha. Lo tienes en el icono junto al reloj.")

    # ---------------------------------------------------- diálogo de credenciales
    def pedir_credenciales(self, primera=False):
        self._actualizar_tema()
        tk, ttk, c = self.tk, self.ttk, self.COLOR
        if self.dialogo is not None and self.dialogo.winfo_exists():
            self._al_frente(self.dialogo)
            return
        win = self.dialogo = tk.Toplevel(self.root)
        win.title("TrigoTV · Credenciales de Raíces")
        win.configure(bg=c["panel"])
        win.resizable(False, False)

        marco = ttk.Frame(win, padding=24)
        marco.pack(fill="both", expand=True)

        cab = ttk.Frame(marco)
        cab.pack(fill="x", pady=(0, 16))
        try:
            from PIL import ImageTk
            self._logo_dialogo = ImageTk.PhotoImage(imagen_icono(None, 64))
            logo = tk.Label(cab, image=self._logo_dialogo, bg=c["panel"], bd=0)
        except Exception:
            logo = tk.Label(cab, text="TV", bg=c["acento"], fg=c["fondo"], font=("Segoe UI", 12, "bold"), width=4, height=2)
        logo.pack(side="left", padx=(0, 12))
        tit = ttk.Frame(cab)
        tit.pack(side="left", fill="x")
        ttk.Label(tit, text="Conectar con Raíces", style="Titulo.TLabel").pack(anchor="w")
        ttk.Label(tit, text="Solo hay que hacerlo una vez. Se guardan de forma segura\nen este ordenador.",
                  style="Suave.TLabel", justify="left").pack(anchor="w")

        ttk.Label(marco, text="Usuario de Raíces").pack(anchor="w")
        v_usuario = tk.StringVar(value=self.nucleo.usuario_raices() or "")
        e_usuario = ttk.Entry(marco, textvariable=v_usuario, width=40)
        e_usuario.pack(fill="x", pady=(4, 12))

        ttk.Label(marco, text="Contraseña").pack(anchor="w")
        v_clave = tk.StringVar()
        e_clave = ttk.Entry(marco, textvariable=v_clave, show="•", width=40)
        e_clave.pack(fill="x", pady=(4, 6))

        v_ver = tk.BooleanVar(value=False)
        ttk.Checkbutton(marco, text="Mostrar contraseña", variable=v_ver,
                        command=lambda: e_clave.configure(show="" if v_ver.get() else "•")).pack(anchor="w")
        v_auto = tk.BooleanVar(value=True if primera else self.nucleo.autoarranque.activo())
        ttk.Checkbutton(marco, text="Iniciar TrigoTV al encender el ordenador", variable=v_auto).pack(anchor="w", pady=(4, 0))

        estado = ttk.Label(marco, text="", style="Suave.TLabel", wraplength=360, justify="left")
        estado.pack(fill="x", pady=(14, 4))
        barra = ttk.Progressbar(marco, mode="indeterminate")

        botones = ttk.Frame(marco)
        botones.pack(fill="x", pady=(10, 0))
        b_ok = ttk.Button(botones, text="Comprobar y guardar", style="Primario.TButton")
        b_ok.pack(side="right")
        b_igual = ttk.Button(botones, text="Guardar sin comprobar")
        b_cancelar = ttk.Button(botones, text="Cancelar")
        b_cancelar.pack(side="right", padx=(0, 8))

        def bloquear(si):
            for w in (e_usuario, e_clave, b_ok, b_igual, b_cancelar):
                w.configure(state="disabled" if si else "normal")
            if si:
                barra.pack(fill="x", before=botones, pady=(0, 6))
                barra.start(12)
            else:
                barra.stop()
                barra.pack_forget()

        def guardar(u, cl):
            self.nucleo.guardar_credenciales(u, cl)
            try:
                if v_auto.get():
                    self.nucleo.autoarranque.activar()
                else:
                    self.nucleo.autoarranque.desactivar()
            except Exception as e:
                logging.getLogger("kiosko").warning("No se pudo cambiar el autoarranque: %s", e)
            self.dialogo = None
            win.destroy()
            self._refrescar_menu()
            self._tras_credenciales()

        def resultado(ok, msg, u, cl):
            if not win.winfo_exists():
                return
            bloquear(False)
            if ok:
                estado.configure(text="✓ " + msg, style="Ok.TLabel")
                win.after(900, lambda: guardar(u, cl))
            else:
                estado.configure(text="No se pudo entrar en Raíces:\n" + msg, style="Error.TLabel")
                b_igual.pack(side="left")
                e_clave.focus_set()

        def comprobar(*_):
            u, cl = v_usuario.get().strip(), v_clave.get()
            if not u or not cl:
                estado.configure(text="Escribe el usuario y la contraseña.", style="Error.TLabel")
                return
            estado.configure(text="Comprobando con Raíces… puede tardar hasta un minuto.", style="Suave.TLabel")
            b_igual.pack_forget()
            bloquear(True)
            threading.Thread(target=lambda: self.en_interfaz(resultado, *self.nucleo.probar_credenciales(u, cl), u, cl),
                             daemon=True).start()

        def guardar_igual():
            u, cl = v_usuario.get().strip(), v_clave.get()
            if u and cl:
                guardar(u, cl)

        def cancelar():
            self.dialogo = None
            win.destroy()
            if not self.nucleo.hay_credenciales():
                self.avisar("TrigoTV", "La descarga de la agenda está en pausa hasta que introduzcas las credenciales de Raíces.")
                self._refrescar_menu()
                if self.icono is None:
                    self.mostrar_ventana_control()

        b_ok.configure(command=comprobar)
        b_igual.configure(command=guardar_igual)
        b_cancelar.configure(command=cancelar)
        win.protocol("WM_DELETE_WINDOW", cancelar)
        win.bind("<Return>", comprobar)
        win.bind("<Escape>", lambda _: cancelar())

        self._centrar(win)
        self._al_frente(win)
        (e_clave if v_usuario.get() else e_usuario).focus_set()

    def cerrar_sesion_raices(self):
        from tkinter import messagebox
        usuario = self.nucleo.usuario_raices()
        if usuario and not messagebox.askyesno(
                "Cerrar sesión de Raíces",
                f"Se borrarán las credenciales guardadas de '{usuario}' y la descarga de la agenda "
                "quedará en pausa hasta que introduzcas otras.\n\n¿Continuar?", parent=self.root):
            return
        self.nucleo.cerrar_sesion_raices()
        self._refrescar_menu()
        self.pedir_credenciales()

    # ---------------------------------------------------- contraseña inicial del panel web
    def mostrar_admin_inicial(self, clave):
        self._actualizar_tema()
        tk, ttk, c = self.tk, self.ttk, self.COLOR
        win = tk.Toplevel(self.root)
        win.title("TrigoTV · Administrador")
        win.configure(bg=c["panel"])
        win.resizable(False, False)
        m = ttk.Frame(win, padding=24)
        m.pack(fill="both", expand=True)
        ttk.Label(m, text="Acceso de administrador de TrigoTV", style="Titulo.TLabel").pack(anchor="w")
        ttk.Label(m, text="Para entrar en la web de TrigoTV y en su panel de administración:",
                  style="Suave.TLabel").pack(anchor="w", pady=(6, 14))
        for etiqueta, valor in (("Usuario", "admin"), ("Contraseña", clave)):
            f = ttk.Frame(m)
            f.pack(fill="x", pady=3)
            ttk.Label(f, text=etiqueta, width=12, style="Suave.TLabel").pack(side="left")
            e = ttk.Entry(f, width=28, font=("Consolas", 12))
            e.insert(0, valor)
            e.configure(state="readonly")
            e.pack(side="left")
        ttk.Label(m, text="Apúntala o cámbiala ahora en Administración → Mi contraseña.\n"
                          "También está guardada en PRIMER_ACCESO.txt (carpeta de datos).",
                  style="Suave.TLabel", justify="left").pack(anchor="w", pady=(14, 14))
        b = ttk.Frame(m)
        b.pack(fill="x")

        def copiar():
            self.root.clipboard_clear()
            self.root.clipboard_append(clave)

        ttk.Button(b, text="Abrir administración", style="Primario.TButton",
                   command=lambda: (webbrowser.open(self.nucleo.url("/login")), win.destroy())).pack(side="right")
        ttk.Button(b, text="Copiar contraseña", command=copiar).pack(side="right", padx=(0, 8))
        self._centrar(win)
        self._al_frente(win)

    # ---------------------------------------------------- bandeja del sistema
    def _menu(self):
        import pystray
        M, S = pystray.MenuItem, pystray.Menu.SEPARATOR
        n = self.nucleo
        q = lambda fn: (lambda icon, item: self.en_interfaz(fn))
        return pystray.Menu(
            M(lambda _: n.estado_texto(), None, enabled=False),
            M("Introducir código de verificación…", q(lambda: self.pedir_codigo_2fa(n.pedido_2fa()) if n.pedido_2fa() else None),
              visible=lambda _: bool(n.pedido_2fa())),
            S,
            M("Abrir TrigoTV", lambda: webbrowser.open(n.url("/")), default=True),
            M("Administración", lambda: webbrowser.open(n.url("/admin"))),
            M("Actualizar agenda ahora", lambda: n.actualizar_ahora(),
              enabled=lambda _: n.hay_credenciales()),
            S,
            M(lambda _: f"Raíces: {n.usuario_raices() or 'sin credenciales'}", None, enabled=False),
            M(lambda _: "Cerrar sesión de Raíces…" if n.hay_credenciales() else "Introducir credenciales de Raíces…",
              q(lambda: self.cerrar_sesion_raices() if n.hay_credenciales() else self.pedir_credenciales())),
            S,
            M("Iniciar con el ordenador", q(self._alternar_autoarranque),
              checked=lambda _: n.autoarranque.activo()),
            M("Abrir carpeta de datos", lambda: abrir_carpeta(self._datos())),
            S,
            M("Salir", q(self.salir)),
        )

    def _datos(self):
        from rutas import DATOS
        return DATOS

    def _iniciar_bandeja(self):
        if self.forzar_ventana:
            self.mostrar_ventana_control()
            return
        try:
            import pystray
            self.icono = pystray.Icon("trigotv", imagen_icono("ok"), "TrigoTV", self._menu())
            fallo = []

            def correr():
                try:
                    self.icono.run()
                except Exception as e:
                    fallo.append(e)
                    self.en_interfaz(self._sin_bandeja, e)

            threading.Thread(target=correr, name="bandeja", daemon=True).start()
        except Exception as e:
            self._sin_bandeja(e)

    def _sin_bandeja(self, error):
        logging.getLogger("kiosko").warning("No se pudo crear el icono de la bandeja (%s): se usa una ventana", error)
        self.icono = None
        self.mostrar_ventana_control()

    def _refrescar_menu(self):
        if self.icono is not None:
            try:
                estado = "pausa" if not self.nucleo.hay_credenciales() else ("error" if self.nucleo.ultimo_error() else "ok")
                self.icono.icon = imagen_icono(estado)
                self.icono.title = "TrigoTV · " + self.nucleo.estado_texto()
                self.icono.update_menu()
            except Exception:
                pass
        self._actualizar_tema()
        if self.ventana_control is not None and self.ventana_control.winfo_exists():
            self._pintar_control()

    def _alternar_autoarranque(self):
        a = self.nucleo.autoarranque
        try:
            a.desactivar() if a.activo() else a.activar()
        except Exception as e:
            from tkinter import messagebox
            messagebox.showerror("TrigoTV", f"No se pudo cambiar el inicio automático:\n{e}")
        self._refrescar_menu()

    def _vigilar(self):
        """Cada pocos segundos: actualiza el icono y avisa si la descarga empieza a fallar."""
        self._refrescar_menu()
        d = self.nucleo.srv.estado.get("descarga_jsp")
        if d and not d["ok"] and d.get("cuando") != self.ultimo_aviso and self.nucleo.hay_credenciales():
            self.ultimo_aviso = d.get("cuando")
            self.avisar("TrigoTV · Error con Raíces", d.get("error") or "No se pudo descargar la agenda")
        self.root.after(10000, self._vigilar)

    # ---------------------------------------------------- código de verificación (2FA)
    def _vigilar_2fa(self):
        """Cada 2 s: si Raíces pide el código, abre la ventana; si ya no lo pide, la cierra."""
        try:
            pedido = self.nucleo.pedido_2fa()
            abierta = self.dialogo_2fa is not None and self.dialogo_2fa.winfo_exists()
            if pedido and (pedido["cuando"], pedido["intento"]) != self.pedido_2fa_visto:
                self.pedido_2fa_visto = (pedido["cuando"], pedido["intento"])
                if abierta:
                    self.dialogo_2fa.destroy()
                self.pedir_codigo_2fa(pedido)
                self.avisar("TrigoTV · Código de verificación", "Raíces pide el código de verificación que te ha llegado.")
                self._refrescar_menu()
            elif not pedido and abierta:
                self.dialogo_2fa.destroy()           # lo metieron desde la web, o se agotó el tiempo
                self.dialogo_2fa = None
                self._refrescar_menu()
        finally:
            self.root.after(2000, self._vigilar_2fa)

    def pedir_codigo_2fa(self, pedido):
        self._actualizar_tema()
        tk, ttk, c = self.tk, self.ttk, self.COLOR
        win = self.dialogo_2fa = tk.Toplevel(self.root)
        win.title("TrigoTV · Código de verificación")
        win.configure(bg=c["panel"])
        win.resizable(False, False)
        m = ttk.Frame(win, padding=24)
        m.pack(fill="both", expand=True)
        ttk.Label(m, text="Código de verificación de Raíces", style="Titulo.TLabel").pack(anchor="w")
        ttk.Label(m, text=pedido.get("mensaje", ""), style="Error.TLabel" if pedido.get("intento", 1) > 1 else "Suave.TLabel",
                  wraplength=380, justify="left").pack(anchor="w", pady=(6, 4))
        ttk.Label(m, text="Fuera de la red del IES, Raíces envía un código para confirmar que eres tú. "
                          "También se puede introducir desde Administración en la web.",
                  style="Suave.TLabel", wraplength=380, justify="left").pack(anchor="w", pady=(0, 14))
        v = tk.StringVar()
        e = ttk.Entry(m, textvariable=v, width=14, font=("Consolas", 20), justify="center")
        e.pack(pady=(0, 6))
        quedan = ttk.Label(m, text="", style="Suave.TLabel")
        quedan.pack(pady=(0, 10))
        error = ttk.Label(m, text="", style="Error.TLabel")
        error.pack()
        b = ttk.Frame(m)
        b.pack(fill="x", pady=(8, 0))
        fin = __import__("time").time() + pedido.get("quedan_seg", 600)

        def cuenta():
            if not win.winfo_exists():
                return
            resto = int(fin - __import__("time").time())
            quedan.configure(text=f"Quedan {max(0, resto) // 60}:{max(0, resto) % 60:02d} min para introducirlo")
            win.after(1000, cuenta)

        def enviar(*_):
            try:
                self.nucleo.enviar_codigo_2fa(v.get())
            except ValueError as ex:
                error.configure(text=str(ex))
                return
            win.destroy()
            self.dialogo_2fa = None
            self.avisar("TrigoTV", "Código enviado. Comprobando con Raíces…")

        def cancelar():
            self.nucleo.cancelar_2fa()
            win.destroy()
            self.dialogo_2fa = None
            self._refrescar_menu()

        ttk.Button(b, text="Enviar código", style="Primario.TButton", command=enviar).pack(side="right")
        ttk.Button(b, text="Ahora no", command=cancelar).pack(side="right", padx=(0, 8))
        win.bind("<Return>", enviar)
        win.protocol("WM_DELETE_WINDOW", cancelar)
        cuenta()
        self._centrar(win)
        self._al_frente(win)
        e.focus_set()

    # ---------------------------------------------------- ventana de control (si no hay bandeja)
    def mostrar_ventana_control(self):
        self._actualizar_tema()
        tk, c = self.tk, self.COLOR
        if self.ventana_control is not None and self.ventana_control.winfo_exists():
            self._al_frente(self.ventana_control)
            return
        win = self.ventana_control = tk.Toplevel(self.root)
        win.title("TrigoTV")
        win.configure(bg=c["panel"])
        win.resizable(False, False)
        win.protocol("WM_DELETE_WINDOW", win.iconify)     # cerrar = minimizar; para salir, el botón Salir
        self._marco_control = self.ttk.Frame(win, padding=20)
        self._marco_control.pack(fill="both", expand=True)
        self._pintar_control()
        self._centrar(win)
        if self.segundo_plano:
            win.iconify()
        else:
            self._al_frente(win)

    def _pintar_control(self):
        ttk, n = self.ttk, self.nucleo
        m = self._marco_control
        for w in m.winfo_children():
            w.destroy()
        cab = ttk.Frame(m)
        cab.pack(fill="x", pady=(0, 16))
        try:
            from PIL import ImageTk
            if getattr(self, "_logo_control", None) is None:
                self._logo_control = ImageTk.PhotoImage(imagen_icono(None, 72))
            self.tk.Label(cab, image=self._logo_control, bg=self.COLOR["panel"], bd=0).pack(side="left", padx=(0, 14))
        except Exception:
            pass
        txt = ttk.Frame(cab)
        txt.pack(side="left", fill="x", expand=True)
        ttk.Label(txt, text="TrigoTV", style="Titulo.TLabel").pack(anchor="w")
        ttk.Label(txt, text=n.estado_texto(), style="Error.TLabel" if n.ultimo_error() else "Suave.TLabel",
                  wraplength=260, justify="left").pack(anchor="w", pady=(2, 2))
        ttk.Label(txt, text=f"Raíces: {n.usuario_raices() or 'sin credenciales'}", style="Suave.TLabel").pack(anchor="w")
        for texto, accion, estilo in (
                ("Abrir TrigoTV", lambda: webbrowser.open(n.url("/")), "Primario.TButton"),
                ("Administración", lambda: webbrowser.open(n.url("/admin")), "TButton"),
                ("Actualizar agenda ahora", n.actualizar_ahora, "TButton"),
                ("Cerrar sesión de Raíces…" if n.hay_credenciales() else "Introducir credenciales de Raíces…",
                 self.cerrar_sesion_raices if n.hay_credenciales() else self.pedir_credenciales, "TButton"),
                (("✓ " if n.autoarranque.activo() else "") + "Iniciar con el ordenador", self._alternar_autoarranque, "TButton"),
                ("Abrir carpeta de datos", lambda: abrir_carpeta(self._datos()), "TButton"),
                ("Salir", self.salir, "TButton")):
            ttk.Button(m, text=texto, command=accion, style=estilo, width=34).pack(fill="x", pady=3)

    # ---------------------------------------------------- salir
    def salir(self):
        from tkinter import messagebox
        if not messagebox.askyesno("TrigoTV", "Si sales, TrigoTV deja de funcionar y las pantallas no se "
                                                 "actualizarán hasta que vuelvas a abrirlo.\n\n¿Salir?", parent=self.root):
            return
        try:
            if self.icono is not None:
                self.icono.stop()
        except Exception:
            pass
        self.nucleo.parar()
        self.root.after(100, self.root.destroy)


# ----------------------------------------------------------------------
def usar_entorno_propio():
    """Si se abre con otro Python (doble clic en el .py, «python kiosko_app.py»…) y existe la carpeta .venv
    que crea herramientas\\instalar_dependencias.bat, se vuelve a lanzar con el Python de .venv, que tiene todas las librerías."""
    if getattr(sys, "frozen", False) or os.environ.get("TRIGOTV_SIN_VENV"):
        return
    aqui = Path(__file__).resolve().parent              # .venv junto al código o, si el código está en «app», encima
    carpeta = next((c / ".venv" for c in (aqui, aqui.parent) if (c / ".venv").is_dir()), aqui / ".venv")
    if sys.platform == "win32":
        exe = carpeta / "Scripts" / ("pythonw.exe" if (carpeta / "Scripts" / "pythonw.exe").exists() else "python.exe")
    else:
        exe = carpeta / "bin" / "python"
    try:
        ya_dentro = Path(sys.prefix).resolve() == carpeta.resolve()
    except Exception:
        ya_dentro = False
    if ya_dentro or not exe.exists():
        return
    entorno = dict(os.environ, TRIGOTV_SIN_VENV="1")      # evita bucles si algo falla
    subprocess.Popen([str(exe), str(Path(__file__).resolve()), *sys.argv[1:]], env=entorno,
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0)
    sys.exit(0)


def librerias_que_faltan():
    import importlib.util
    nombres = {"pystray": "pystray", "PIL": "pillow", "playwright": "playwright", "openpyxl": "openpyxl", "keyring": "keyring"}
    return [paquete for modulo, paquete in nombres.items() if importlib.util.find_spec(modulo) is None]


def main():
    usar_entorno_propio()
    preparar_salida()
    ap = argparse.ArgumentParser(description="TrigoTV · IES Felipe Trigo")
    ap.add_argument("--segundo-plano", action="store_true", help="arranque automático al encender el ordenador")
    ap.add_argument("--ventana", action="store_true", help="ventana de control en vez de icono en la bandeja")
    ap.add_argument("--descargar", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--esperar-pid", type=int, default=0, help=argparse.SUPPRESS)   # al reiniciar tras actualizar
    args, resto = ap.parse_known_args()

    if args.esperar_pid:                     # la copia anterior se está cerrando: se espera a que suelte el puerto
        import actualizar
        actualizar.esperar_pid(args.esperar_pid)
    # versión instalada desde el panel (si la hay y es más nueva): su código pasa por delante del que trae el programa
    import actualizar
    actualizar.activar(contar_arranque=not args.descargar)
    carpeta = actualizar.en_uso()["carpeta"]
    if carpeta and __name__ == "__main__" and (carpeta / "kiosko_app.py").exists() and \
            Path(__file__).resolve().parent != Path(carpeta).resolve():
        import importlib
        return importlib.import_module("kiosko_app").main()

    if args.descargar:                       # lo lanza el propio programa para cada descarga
        import descargar_jsp
        descargar_jsp.main(resto)
        return

    configurar_registro()
    logging.getLogger("kiosko").info("TrigoTV iniciado%s (Python %s)", " (arranque automático)" if args.segundo_plano else "",
                                     sys.executable)
    faltan = librerias_que_faltan()
    if faltan and not getattr(sys, "frozen", False):
        logging.getLogger("kiosko").warning(
            "Faltan librerías: %s. Ejecuta herramientas\\instalar_dependencias.bat (Windows) o "
            "«pip install -r herramientas/requisitos.txt» y abre TrigoTV con TrigoTV.bat", ", ".join(faltan))
    from nucleo import Nucleo
    App(Nucleo(), segundo_plano=args.segundo_plano, forzar_ventana=args.ventana).ejecutar()


if __name__ == "__main__":
    main()
