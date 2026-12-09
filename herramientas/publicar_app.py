#!/usr/bin/env python3
"""
Publicar TrigoTV · la ventana para crear y publicar una actualización (en vez del .bat).

  1. Comprueba que está todo listo: clave de firma, Git, GitHub (programa gh y sesión iniciada) y si la última
     versión llegó a publicarse en GitHub (si no, la publica con un botón).
  2. Enseña qué archivos del programa cambian desde la última actualización.
  3. Escribes qué cambia, pulsas «Publicar» y hace lo mismo que herramientas/publicar.bat:
       carpeta nueva en actualizaciones/ con el .ttu firmado → código a GitHub → .ttu en Releases.
     Los servidores lo descargan e instalan solos a la hora elegida (22:00 por defecto).

Se abre con herramientas/publicar.bat (doble clic) o con el acceso directo «Publicar TrigoTV» del escritorio.
No va dentro de los paquetes de actualización: es solo para el ordenador donde se hacen los cambios.
"""
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
APP = RAIZ / "app"
sys.path.insert(0, str(APP))
import crear_actualizacion as CA  # noqa: E402

WIN = sys.platform == "win32"
SIN_VENTANA = subprocess.CREATE_NO_WINDOW if WIN else 0
C = {"fondo": "#0f1720", "panel": "#17222e", "panel2": "#1f2c3a", "borde": "#2e3d4f", "texto": "#eef3f8",
     "suave": "#9fb0c2", "acento": "#f2b134", "ok": "#3fcf95", "error": "#ff7b7b", "aviso": "#f2b134"}
FUENTE = "Segoe UI" if WIN else "DejaVu Sans"


def python_consola() -> str:
    """El python.exe de al lado (pythonw no deja leer lo que escribe el proceso)."""
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe" and (exe.parent / "python.exe").exists():
        return str(exe.parent / "python.exe")
    return str(exe)


def correr(cmd, timeout=40):
    try:
        r = subprocess.run(cmd, cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, creationflags=SIN_VENTANA)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except Exception as e:
        return 99, str(e)


def archivos_programa():
    return sorted(p for p in APP.glob("*.py") if p.name not in CA.NO_VAN) + [APP / n for n in CA.OTROS]


def comprobar() -> dict:
    """Todo lo que la ventana enseña arriba. Tarda unos segundos (git y gh)."""
    import hashlib
    e = {"version": "", "repo": "", "git": bool(shutil.which("git")), "gh": CA.buscar_gh(), "gh_usuario": "",
         "firma": "", "cripto": True, "ultima": None, "ultima_en_github": None, "cambian": [], "quitados": [],
         "otros_git": 0, "historial": []}
    try:
        from version import VERSION
        e["version"] = VERSION
    except Exception:
        pass
    try:
        import cryptography  # noqa: F401
    except ImportError:
        e["cripto"] = False
    ruta_clave = CA.CARPETA_CLAVE / "clave_privada.pem"
    if ruta_clave.exists() and e["cripto"]:
        try:
            import base64
            from cryptography.hazmat.primitives import serialization
            k = serialization.load_pem_private_key(ruta_clave.read_bytes(), password=None)
            e["firma"] = CA.huella(base64.b64encode(k.public_key().public_bytes(
                serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode())
        except Exception:
            e["firma"] = "?"
    if e["git"]:
        e["repo"] = CA.repo_de_git()
        cod, out = correr(["git", "status", "--porcelain", "--untracked-files=all"])
        if cod == 0:
            e["otros_git"] = len([l for l in out.splitlines() if l.strip()])
    if e["gh"]:
        cod, out = correr([e["gh"], "auth", "status", "--hostname", "github.com"])
        if cod == 0:
            m = re.search(r"account\s+(\S+)", out) or re.search(r"as\s+(\S+)", out)
            e["gh_usuario"] = (m.group(1) if m else "sí").strip("()")
    base = RAIZ / "actualizaciones"
    nombre, man = CA._anterior(base)
    if man:
        e["ultima"] = {"carpeta": nombre, "version": man.get("version", ""), "notas": man.get("notas", ""),
                       "fecha": man.get("fecha", "")}
        if e["gh"] and e["gh_usuario"] and e["repo"]:
            cod, _ = correr([e["gh"], "release", "view", "v" + e["ultima"]["version"], "--repo", e["repo"], "--json", "tagName"])
            e["ultima_en_github"] = cod == 0
    ahora = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in archivos_programa() if p.exists() and p.name != "version.py"}
    antes = {k: v for k, v in ((man or {}).get("archivos") or {}).items() if k != "version.py"}
    e["cambian"] = sorted(n for n in ahora if antes.get(n) != ahora[n]) if man else ["(primera actualización: todo el programa)"]
    e["quitados"] = sorted(n for n in antes if n not in ahora)
    if base.is_dir():
        for c in sorted((x for x in base.iterdir() if x.is_dir()), key=lambda x: x.name, reverse=True)[:8]:
            try:
                m = json.loads((c / "manifest.json").read_text(encoding="utf-8"))
                e["historial"].append((m.get("version", ""), m.get("fecha", ""), m.get("notas", ""), c.name))
            except Exception:
                pass
    return e


class Ventana:
    def __init__(self):
        import tkinter as tk
        from tkinter import ttk
        self.tk, self.ttk = tk, ttk
        if WIN:
            try:
                import ctypes
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except Exception:
                pass
        self.root = tk.Tk()
        self.root.title("Publicar TrigoTV")
        self.root.configure(bg=C["fondo"])
        self.root.minsize(760, 640)
        try:
            self._ico = tk.PhotoImage(file=str(APP / "icono.png")).subsample(4, 4)
            self.root.iconphoto(True, self._ico)
        except Exception:
            self._ico = None
        self._estilos()
        self.cola = queue.Queue()
        self.E = None
        self.trabajando = False
        self.resultado = {}
        self._montar()
        self.refrescar()
        self.root.after(120, self._leer_cola)

    # ------------------------------------------------------------------ aspecto
    def _estilos(self):
        s = self.ttk.Style(self.root)
        try:
            s.theme_use("clam")
        except Exception:
            pass
        s.configure(".", background=C["panel"], foreground=C["texto"], fieldbackground=C["panel2"], bordercolor=C["borde"],
                    font=(FUENTE, 10))
        s.configure("Fondo.TFrame", background=C["fondo"])
        s.configure("TFrame", background=C["panel"])
        s.configure("TLabel", background=C["panel"], foreground=C["texto"])
        s.configure("Fondo.TLabel", background=C["fondo"])
        s.configure("Suave.TLabel", foreground=C["suave"])
        s.configure("FondoSuave.TLabel", background=C["fondo"], foreground=C["suave"])
        s.configure("Titulo.TLabel", background=C["fondo"], font=(FUENTE, 17, "bold"))
        s.configure("Seccion.TLabel", font=(FUENTE, 11, "bold"), foreground=C["acento"])
        s.configure("Ok.TLabel", foreground=C["ok"], font=(FUENTE, 12, "bold"))
        s.configure("Mal.TLabel", foreground=C["error"], font=(FUENTE, 12, "bold"))
        s.configure("Aviso.TLabel", foreground=C["aviso"], font=(FUENTE, 12, "bold"))
        s.configure("Grande.TLabel", font=(FUENTE, 12, "bold"))
        s.configure("TCheckbutton", background=C["panel"], foreground=C["texto"])
        s.map("TCheckbutton", background=[("active", C["panel"])])
        s.configure("TButton", background=C["panel2"], foreground=C["texto"], padding=(12, 6), borderwidth=1)
        s.map("TButton", background=[("active", C["borde"]), ("disabled", C["panel"])], foreground=[("disabled", C["suave"])])
        s.configure("Primario.TButton", background=C["acento"], foreground="#1a1205", font=(FUENTE, 12, "bold"), padding=(18, 10))
        s.map("Primario.TButton", background=[("active", "#ffc85a"), ("disabled", C["borde"])], foreground=[("disabled", C["suave"])])
        s.configure("Horizontal.TProgressbar", background=C["acento"], troughcolor=C["panel2"])
        s.configure("Treeview", background=C["panel2"], fieldbackground=C["panel2"], foreground=C["texto"], rowheight=24)
        s.configure("Treeview.Heading", background=C["panel"], foreground=C["suave"], font=(FUENTE, 9, "bold"))

    def _caja(self, padre, titulo):
        f = self.ttk.Frame(padre, padding=14)
        f.pack(fill="x", pady=(0, 10))
        self.ttk.Label(f, text=titulo.upper(), style="Seccion.TLabel").pack(anchor="w", pady=(0, 6))
        return f

    # ------------------------------------------------------------------ ventana
    def _montar(self):
        tk, ttk = self.tk, self.ttk
        exterior = ttk.Frame(self.root, style="Fondo.TFrame", padding=(18, 14))
        exterior.pack(fill="both", expand=True)
        cab = ttk.Frame(exterior, style="Fondo.TFrame")
        cab.pack(fill="x", pady=(0, 12))
        if self._ico:
            ttk.Label(cab, image=self._ico, style="Fondo.TLabel").pack(side="left", padx=(0, 12))
        t = ttk.Frame(cab, style="Fondo.TFrame")
        t.pack(side="left", fill="x", expand=True)
        ttk.Label(t, text="Publicar una actualización de TrigoTV", style="Titulo.TLabel").pack(anchor="w")
        self.sub = ttk.Label(t, text="Comprobando…", style="FondoSuave.TLabel")
        self.sub.pack(anchor="w")

        # 1. antes de publicar
        f = self._caja(exterior, "1 · Antes de publicar")
        self.filas = {}
        for k in ("firma", "git", "gh", "ultima"):
            fila = ttk.Frame(f)
            fila.pack(fill="x", pady=2)
            ic = ttk.Label(fila, text="…", width=2, style="Suave.TLabel")
            ic.pack(side="left")
            tx = ttk.Label(fila, text="", wraplength=520, justify="left")
            tx.pack(side="left", fill="x", expand=True)
            bt = ttk.Button(fila, text="")
            self.filas[k] = (ic, tx, bt)
        ttk.Button(f, text="⟳ Volver a comprobar", command=self.refrescar).pack(anchor="e", pady=(6, 0))

        # 2. qué cambia
        f = self._caja(exterior, "2 · Qué cambia")
        self.lbl_cambian = ttk.Label(f, text="", wraplength=700, justify="left", style="Suave.TLabel")
        self.lbl_cambian.pack(anchor="w", pady=(0, 6))
        ttk.Label(f, text="Escribe en una frase qué cambia (sale en el panel de los servidores y en GitHub):").pack(anchor="w")
        self.notas = tk.Text(f, height=3, wrap="word", bg=C["panel2"], fg=C["texto"], insertbackground=C["texto"],
                             relief="flat", font=(FUENTE, 11), padx=8, pady=6, highlightthickness=1,
                             highlightbackground=C["borde"], highlightcolor=C["acento"])
        self.notas.pack(fill="x", pady=(4, 8))
        self.notas.bind("<KeyRelease>", lambda e: self._estado_boton())
        self.v_git = tk.BooleanVar(value=True)
        self.v_rel = tk.BooleanVar(value=True)
        ttk.Checkbutton(f, text="Subir el código a GitHub (git add, commit y push)", variable=self.v_git).pack(anchor="w")
        ttk.Checkbutton(f, text="Publicarla en GitHub para que los servidores se actualicen solos (Releases)",
                        variable=self.v_rel).pack(anchor="w")
        fila = ttk.Frame(f)
        fila.pack(fill="x", pady=(10, 0))
        self.b_publicar = ttk.Button(fila, text="🚀  Publicar la actualización", style="Primario.TButton", command=self.publicar)
        self.b_publicar.pack(side="left")
        self.prog = ttk.Progressbar(fila, mode="indeterminate", length=180)
        self.paso = ttk.Label(fila, text="", style="Suave.TLabel")
        self.paso.pack(side="left", padx=12)

        # 3. resultado
        self.f_res = ttk.Frame(exterior, padding=14)
        self.lbl_res = ttk.Label(self.f_res, text="", style="Grande.TLabel", wraplength=700, justify="left")
        self.lbl_res.pack(anchor="w")
        acc = ttk.Frame(self.f_res)
        acc.pack(anchor="w", pady=(8, 0))
        self.b_carpeta = ttk.Button(acc, text="📂 Abrir la carpeta", command=self.abrir_carpeta)
        self.b_github = ttk.Button(acc, text="🌐 Ver en GitHub", command=self.ver_github)
        self.b_detalles = ttk.Button(acc, text="Ver detalles", command=self.ver_detalles)
        for b in (self.b_carpeta, self.b_github, self.b_detalles):
            b.pack(side="left", padx=(0, 8))
        self.log = tk.Text(self.f_res, height=10, wrap="word", bg="#0b1118", fg=C["suave"], relief="flat",
                           font=("Consolas" if WIN else "DejaVu Sans Mono", 9), padx=8, pady=6)

        # 4. historial
        f = self._caja(exterior, "Últimas actualizaciones")
        self.tabla = ttk.Treeview(f, columns=("v", "f", "n"), show="headings", height=5)
        for c, t, w in (("v", "Versión", 130), ("f", "Fecha", 130), ("n", "Qué cambia", 420)):
            self.tabla.heading(c, text=t)
            self.tabla.column(c, width=w, anchor="w")
        self.tabla.pack(fill="x")

        pie = ttk.Frame(exterior, style="Fondo.TFrame")
        pie.pack(fill="x", pady=(4, 0))
        ttk.Button(pie, text="Crear acceso directo en el escritorio", command=self.acceso_directo).pack(side="left")
        ttk.Button(pie, text="Cerrar", command=self.root.destroy).pack(side="right")

    # ------------------------------------------------------------------ comprobar
    def refrescar(self):
        self.sub.configure(text="Comprobando Git, GitHub y la clave de firma…")
        threading.Thread(target=lambda: self.cola.put(("estado", comprobar())), daemon=True).start()

    def _fila(self, k, estado, texto, boton=None, accion=None):
        ic, tx, bt = self.filas[k]
        ic.configure(text={"ok": "✓", "mal": "✗", "aviso": "!"}[estado],
                     style={"ok": "Ok.TLabel", "mal": "Mal.TLabel", "aviso": "Aviso.TLabel"}[estado])
        tx.configure(text=texto)
        if boton:
            bt.configure(text=boton, command=accion)
            bt.pack(side="right")
        else:
            bt.pack_forget()

    def pintar_estado(self, e):
        self.E = e
        self.sub.configure(text=f"Versión en este ordenador: {e['version'] or '?'}  ·  Repositorio: {e['repo'] or 'sin configurar'}  ·  {RAIZ}")
        if not e["cripto"]:
            self._fila("firma", "mal", "Falta la librería «cryptography». Ejecuta herramientas\\instalar_dependencias.bat.")
        elif e["firma"]:
            self._fila("firma", "ok", f"Clave de firma: {e['firma']}  (guárdala con copia; los servidores solo aceptan esta)",
                       "Abrir su carpeta", lambda: self._abrir(CA.CARPETA_CLAVE))
        elif CA.clave_ya_publicada():
            self._fila("firma", "mal", "Falta la clave de firma del centro en este ordenador. Copia (con un pendrive) la carpeta «.trigotv_firma» "
                       "del ordenador desde el que ya se publica a la carpeta que se abre con el botón, y pulsa «Volver a comprobar».",
                       "Abrir la carpeta", lambda: self._abrir(CA.CARPETA_CLAVE.parent))
        else:
            self._fila("firma", "aviso", "Aún no hay clave de firma: se creará al publicar la primera vez. Después, haz una copia en un pendrive.")
        if not e["git"]:
            self._fila("git", "mal", "Falta Git: sin él no se puede subir el código.", "Descargar Git",
                       lambda: webbrowser.open("https://git-scm.com/download/win"))
        elif not e["repo"]:
            self._fila("git", "mal", "Esta carpeta no está conectada a un repositorio de GitHub (git remote origin).")
        else:
            pend = e["otros_git"]
            self._fila("git", "ok", f"Git conectado a {e['repo']}" + (f" · {pend} archivos con cambios para subir" if pend else " · nada pendiente de subir"))
        if not e["gh"]:
            self._fila("gh", "mal", "Falta GitHub CLI («gh»): sin él no se publica en Releases y los servidores no se enteran.",
                       "Descargar gh", lambda: webbrowser.open("https://cli.github.com"))
        elif not e["gh_usuario"]:
            self._fila("gh", "mal", "GitHub CLI no tiene la sesión iniciada.", "Iniciar sesión en GitHub", self.login_gh)
        else:
            self._fila("gh", "ok", f"Sesión de GitHub iniciada como {e['gh_usuario']}")
        u = e["ultima"]
        if not u:
            self._fila("ultima", "aviso", "Todavía no hay ninguna actualización creada en esta carpeta.")
        elif e["ultima_en_github"] is False:
            self._fila("ultima", "mal", f"La última ({u['version']} · «{u['notas']}») NO está publicada en GitHub: los servidores no la verán.",
                       "Publicarla ahora", lambda: self.publicar(solo=u["carpeta"]))
        elif e["ultima_en_github"]:
            self._fila("ultima", "ok", f"La última ({u['version']} · «{u['notas']}») está publicada en GitHub.")
        else:
            self._fila("ultima", "aviso", f"La última es la {u['version']} («{u['notas']}»). No se puede comprobar si está en GitHub sin gh.")
        cam = e["cambian"]
        if cam:
            txt = f"Archivos del programa que cambian desde la última ({len(cam)}): " + ", ".join(cam[:12]) + (" …" if len(cam) > 12 else "")
        else:
            txt = ("El programa no ha cambiado desde la última actualización: no se creará versión nueva, "
                   "solo se subirá a GitHub lo demás (manual, documentos)." if e["otros_git"] else
                   "No hay cambios: no hay nada que publicar.")
        if e["quitados"]:
            txt += "  ·  Se quitan: " + ", ".join(e["quitados"])
        self.lbl_cambian.configure(text=txt)
        self.tabla.delete(*self.tabla.get_children())
        for v, f, n, _ in e["historial"]:
            self.tabla.insert("", "end", values=(v, f, n))
        self._estado_boton()

    def _estado_boton(self):
        e = self.E
        listo = bool(e) and not self.trabajando and e["cripto"] and (e["cambian"] or e["otros_git"]) and \
            (bool(e["firma"]) or not CA.clave_ya_publicada()) and \
            bool(self.notas.get("1.0", "end").strip())
        self.b_publicar.state(["!disabled"] if listo else ["disabled"])

    # ------------------------------------------------------------------ publicar
    def publicar(self, solo=None):
        if self.trabajando:
            return
        notas = " ".join(self.notas.get("1.0", "end").split())[:500]
        if not solo and not notas:
            return
        cmd = [python_consola(), "-u", str(APP / "crear_actualizacion.py"), "--no-abrir", "--resumen-json"]
        if solo:
            cmd += ["--solo-release", solo, "--github", "auto"]
        else:
            cmd += ["--notas", notas] + (["--git"] if self.v_git.get() else []) + (["--github", "auto"] if self.v_rel.get() else [])
        self.trabajando = True
        self.resultado = {}
        self._estado_boton()
        self.f_res.pack_forget()
        self.log.delete("1.0", "end")
        self.prog.pack(side="left", padx=(12, 0))
        self.prog.start(12)
        self.paso.configure(text="Publicando en GitHub…" if solo else "Creando el paquete firmado…")
        threading.Thread(target=self._hilo, args=(cmd,), daemon=True).start()

    def _hilo(self, cmd):
        env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "GIT_TERMINAL_PROMPT": "0"}
        try:
            p = subprocess.Popen(cmd, cwd=RAIZ, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                 errors="replace", env=env, creationflags=SIN_VENTANA)
            for linea in p.stdout:
                self.cola.put(("linea", linea))
            p.wait()
            self.cola.put(("fin", p.returncode))
        except Exception as e:
            self.cola.put(("linea", f"*** {e}\n"))
            self.cola.put(("fin", 99))

    def _leer_cola(self):
        try:
            while True:
                tipo, dato = self.cola.get_nowait()
                if tipo == "estado":
                    self.pintar_estado(dato)
                elif tipo == "linea":
                    if dato.startswith("@@RESULTADO "):
                        try:
                            self.resultado = json.loads(dato[12:])
                        except ValueError:
                            pass
                        continue
                    self.log.insert("end", dato)
                    self.log.see("end")
                    if "Subiendo el código" in dato:
                        self.paso.configure(text="Subiendo el código a GitHub…")
                    elif "Versión " in dato and "firma" in dato:
                        self.paso.configure(text="Paquete creado. Subiendo a GitHub…")
                elif tipo == "fin":
                    self.terminar(dato)
        except queue.Empty:
            pass
        self.root.after(120, self._leer_cola)

    def terminar(self, codigo):
        self.trabajando = False
        self.prog.stop()
        self.prog.pack_forget()
        self.paso.configure(text="")
        r = self.resultado
        texto = self.log.get("1.0", "end")
        partes, bien = [], codigo == 0
        if r.get("version") and r.get("ttu"):
            partes.append(f"✓ Versión {r['version']} creada y firmada.")
        if r.get("sin_cambios"):
            partes.append("El programa no había cambiado: no se ha creado versión nueva.")
        if r.get("codigo") is True:
            partes.append("✓ Código subido a GitHub.")
        elif r.get("codigo") is False:
            partes.append("✗ No se pudo subir el código (mira los detalles).")
            bien = False
        if r.get("release") is True:
            partes.append("✓ Publicada en GitHub: los servidores la instalarán solos (a las 22:00, o al encenderse).")
        elif r.get("release") is False:
            partes.append("✗ No se pudo publicar en GitHub Releases (mira los detalles).")
            bien = False
        elif r.get("ttu") and not self.v_rel.get():
            partes.append("No se ha publicado en GitHub: súbela a mano en el panel (Actualizar programa).")
        if not partes:
            ultima = [l for l in texto.strip().splitlines() if l.strip()][-1:] or ["No se ha podido terminar."]
            partes.append("✗ " + ultima[0])
            bien = False
        self.lbl_res.configure(text="\n".join(partes), foreground=C["ok"] if bien else C["error"])
        self.b_carpeta.state(["!disabled"] if r.get("carpeta") else ["disabled"])
        self.f_res.pack(fill="x", pady=(0, 10), before=self.tabla.master)
        if not bien:
            self.ver_detalles(True)
        else:
            self.notas.delete("1.0", "end")
        self.refrescar()

    # ------------------------------------------------------------------ botones
    def _abrir(self, ruta):
        ruta = Path(ruta)
        ruta.mkdir(parents=True, exist_ok=True)
        if WIN:
            os.startfile(ruta)
        else:
            subprocess.Popen(["xdg-open", str(ruta)])

    def abrir_carpeta(self):
        if self.resultado.get("carpeta"):
            self._abrir(self.resultado["carpeta"])

    def ver_github(self):
        repo = (self.E or {}).get("repo")
        if repo:
            webbrowser.open(f"https://github.com/{repo}/releases")

    def ver_detalles(self, mostrar=None):
        visible = bool(self.log.winfo_ismapped())
        if mostrar is True or not visible:
            self.log.pack(fill="both", expand=True, pady=(10, 0))
            self.b_detalles.configure(text="Ocultar detalles")
        else:
            self.log.pack_forget()
            self.b_detalles.configure(text="Ver detalles")

    def login_gh(self):
        gh = (self.E or {}).get("gh") or "gh"
        if WIN:
            subprocess.Popen(["cmd", "/c", "start", "Iniciar sesión en GitHub", "cmd", "/k", gh, "auth", "login", "--web",
                              "--hostname", "github.com", "--git-protocol", "https"], cwd=RAIZ)
        else:
            for term in ("x-terminal-emulator", "gnome-terminal", "konsole", "xterm"):
                if shutil.which(term):
                    subprocess.Popen([term, "-e", gh, "auth", "login", "--web", "--hostname", "github.com"])
                    break
        from tkinter import messagebox
        messagebox.showinfo("GitHub", "Se ha abierto una ventana: sigue los pasos (se abre el navegador para confirmar).\n"
                            "Cuando termine, pulsa «Volver a comprobar».", parent=self.root)

    def acceso_directo(self):
        from tkinter import messagebox
        pyw = Path(sys.executable)
        if WIN and pyw.name.lower() == "python.exe" and (pyw.parent / "pythonw.exe").exists():
            pyw = pyw.parent / "pythonw.exe"
        try:
            if WIN:
                ps = ("$d=[Environment]::GetFolderPath('Desktop');"
                      "$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'Publicar TrigoTV.lnk'));"
                      f"$s.TargetPath='{pyw}';$s.Arguments='\"{Path(__file__).resolve()}\"';"
                      f"$s.WorkingDirectory='{RAIZ}';$s.IconLocation='{APP / 'icono.ico'}';"
                      "$s.Description='Crear y publicar una actualización de TrigoTV';$s.Save()")
                cod, out = correr(["powershell", "-NoProfile", "-Command", ps])
                if cod:
                    raise RuntimeError(out.strip()[-300:])
            else:
                d = Path.home() / ".local" / "share" / "applications"
                d.mkdir(parents=True, exist_ok=True)
                (d / "publicar-trigotv.desktop").write_text(
                    "[Desktop Entry]\nType=Application\nName=Publicar TrigoTV\n"
                    f"Exec={sys.executable} \"{Path(__file__).resolve()}\"\nIcon={APP / 'icono.png'}\nTerminal=false\n", encoding="utf-8")
            messagebox.showinfo("Publicar TrigoTV", "Listo: tienes «Publicar TrigoTV» en el escritorio" +
                                ("" if WIN else " (en el menú de aplicaciones)") + ".", parent=self.root)
        except Exception as e:
            messagebox.showerror("Publicar TrigoTV", f"No se pudo crear el acceso directo:\n{e}", parent=self.root)


def main():
    try:
        import tkinter  # noqa: F401
    except ImportError:
        sys.exit("Falta tkinter (en Ubuntu: sudo apt install python3-tk). Mientras, usa herramientas/publicar.sh \"qué cambia\".")
    Ventana().root.mainloop()


if __name__ == "__main__":
    main()
