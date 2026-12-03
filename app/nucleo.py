"""
Núcleo del programa de escritorio (sin interfaz gráfica).

- Credenciales de Raíces en el almacén seguro del sistema:
    Windows: Administrador de credenciales
    Linux:   llavero del escritorio (GNOME Keyring / KWallet)
  Si no hay llavero disponible, en un archivo solo legible por el usuario.
  Nunca se escriben en config.json ni se pasan por la línea de órdenes: la
  macro de descarga las recibe por variables de entorno.
- Autoarranque al iniciar sesión en el ordenador:
    Windows: HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run
    Linux:   ~/.config/autostart/trigotv.desktop
- Arranca y para el servidor del kiosko dentro del propio proceso.
"""
import base64
import json
import logging
import os
import shlex
import subprocess
import sys
import threading
from pathlib import Path

import codigo2fa
from rutas import CONGELADO, DATOS, PROGRAMA, RECURSOS

log = logging.getLogger("kiosko")

NOMBRE_APP = "TrigoTV"
SERVICIO_LLAVERO = "TrigoTV-Raices"
VAR_USUARIO, VAR_CLAVE = "RAICES_USUARIO", "RAICES_CLAVE"


# ======================================================================
#  Credenciales de Raíces
# ======================================================================
class AlmacenCredenciales:
    def __init__(self):
        self._archivo = DATOS / ".credenciales_raices"
        self.keyring = None
        try:
            import keyring
            from keyring.backends import fail
            if not isinstance(keyring.get_keyring(), fail.Keyring):
                self.keyring = keyring
        except Exception:
            pass

    @property
    def donde(self) -> str:
        if self.keyring:
            return "Administrador de credenciales de Windows" if sys.platform == "win32" else "llavero del sistema"
        return f"archivo protegido ({self._archivo})"

    def guardar(self, usuario: str, clave: str):
        if self.keyring:
            self.keyring.set_password(SERVICIO_LLAVERO, "usuario", usuario)
            self.keyring.set_password(SERVICIO_LLAVERO, "clave", clave)
            self._archivo.unlink(missing_ok=True)
            return
        # Respaldo: archivo legible solo por el usuario (ofuscado, NO cifrado)
        datos = base64.b64encode(json.dumps({"u": usuario, "c": clave}).encode()).decode()
        tmp = self._archivo.with_suffix(".tmp")
        tmp.write_text(datos, encoding="utf-8")
        try:
            tmp.chmod(0o600)
        except Exception:
            pass
        tmp.replace(self._archivo)
        log.warning("No hay llavero del sistema: credenciales en %s (solo legible por este usuario)", self._archivo)

    def cargar(self):
        """(usuario, clave) o None."""
        if self.keyring:
            try:
                u = self.keyring.get_password(SERVICIO_LLAVERO, "usuario")
                c = self.keyring.get_password(SERVICIO_LLAVERO, "clave")
                if u and c:
                    return u, c
            except Exception as e:
                log.warning("No se pudo leer el llavero: %s", e)
        if self._archivo.exists():
            try:
                d = json.loads(base64.b64decode(self._archivo.read_text(encoding="utf-8")))
                return d["u"], d["c"]
            except Exception:
                pass
        return None

    def borrar(self):
        if self.keyring:
            for k in ("usuario", "clave"):
                try:
                    self.keyring.delete_password(SERVICIO_LLAVERO, k)
                except Exception:
                    pass
        self._archivo.unlink(missing_ok=True)


# ======================================================================
#  Autoarranque al iniciar el ordenador
# ======================================================================
def orden_programa(*args) -> list:
    """Cómo volver a lanzar este programa (el .exe, el binario del .deb o el script)."""
    if CONGELADO:
        return [sys.executable, *args]
    # siempre el kiosko_app del programa base: él mismo pasa a la versión instalada desde el panel si la hay
    return [sys.executable, str(PROGRAMA / "kiosko_app.py"), *args]


class Autoarranque:
    def __init__(self):
        self._desktop = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart" / "trigotv.desktop"

    def _linea(self) -> str:
        orden = orden_programa("--segundo-plano")
        if sys.platform == "win32":
            return subprocess.list2cmdline(orden)
        return " ".join(shlex.quote(a) for a in orden)

    def activo(self) -> bool:
        if sys.platform == "win32":
            import winreg
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as k:
                    winreg.QueryValueEx(k, NOMBRE_APP)
                    return True
            except OSError:
                return False
        return self._desktop.exists()

    def _guardada(self) -> str:
        if sys.platform == "win32":
            import winreg
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as k:
                    return str(winreg.QueryValueEx(k, NOMBRE_APP)[0])
            except OSError:
                return ""
        try:
            return next((l[5:] for l in self._desktop.read_text(encoding="utf-8").splitlines() if l.startswith("Exec=")), "")
        except OSError:
            return ""

    def refrescar(self):
        """Si el autoarranque está puesto pero apunta a otro sitio (se ha movido la carpeta), se corrige."""
        try:
            if self.activo() and self._guardada() != self._linea():
                self.activar()
                log.info("Autoarranque actualizado a la nueva ubicación del programa")
        except Exception as e:
            log.warning("No se pudo revisar el autoarranque: %s", e)

    def activar(self):
        if sys.platform == "win32":
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run",
                                0, winreg.KEY_SET_VALUE) as k:
                winreg.SetValueEx(k, NOMBRE_APP, 0, winreg.REG_SZ, self._linea())
        else:
            self._desktop.parent.mkdir(parents=True, exist_ok=True)
            self._desktop.write_text(
                "[Desktop Entry]\n"
                "Type=Application\n"
                "Name=TrigoTV\n"
                "Comment=Tablón informativo del IES Felipe Trigo (eventos de Raíces y noticias)\n"
                f"Exec={self._linea()}\n"
                "Icon=trigotv\n"
                "Terminal=false\n"
                "X-GNOME-Autostart-enabled=true\n"
                "X-GNOME-Autostart-Delay=10\n", encoding="utf-8")
        log.info("Autoarranque activado")

    def desactivar(self):
        if sys.platform == "win32":
            import winreg
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run",
                                    0, winreg.KEY_SET_VALUE) as k:
                    winreg.DeleteValue(k, NOMBRE_APP)
            except OSError:
                pass
        else:
            self._desktop.unlink(missing_ok=True)
        log.info("Autoarranque desactivado")


# ======================================================================
#  Control del kiosko
# ======================================================================
class Nucleo:
    def __init__(self):
        import servidor as srv      # importa aquí: el registro ya está configurado
        self.srv = srv
        self.credenciales = AlmacenCredenciales()
        self.autoarranque = Autoarranque()
        self.autoarranque.refrescar()
        self.cfg = srv.cargar_config()
        self.cfg["comando_descarga_jsp"] = orden_programa("--descargar")
        self.servidor = None
        self.clave_admin_nueva = None

    # ---- servidor
    @property
    def puerto(self):
        return self.cfg["puerto"]

    def url(self, ruta="/") -> str:
        esquema = "https" if self.cfg.get("https_certificado") else "http"
        return f"{esquema}://localhost:{self.puerto}{ruta}"

    def arrancar(self):
        """Arranca el servidor. Lanza OSError si el puerto ya está en uso (¿otra copia abierta?)."""
        usuarios = self.srv.Usuarios(DATOS / "usuarios.json")
        self.clave_admin_nueva = self.srv.crear_admin_inicial(usuarios)
        self.aplicar_credenciales(self.credenciales.cargar())
        self.servidor = self.srv.arrancar(self.cfg, usuarios)
        import actualizar                                # tras instalar una versión desde el panel, se relanza solo
        actualizar.reiniciador = lambda: (self.parar_seguro(), actualizar.lanzar_de_nuevo(orden_programa()))
        threading.Thread(target=self.servidor.serve_forever, name="web", daemon=True).start()

    def parar_seguro(self):
        try:
            self.parar()
        except Exception:
            log.exception("Al parar para reiniciar")

    def parar(self):
        if self.servidor:
            self.servidor.shutdown()
            self.servidor.server_close()
            self.servidor = None
            log.info("TrigoTV detenido")

    # ---- credenciales
    def aplicar_credenciales(self, cred):
        """Pasa las credenciales a la macro (por entorno) o pone la descarga en pausa."""
        if cred:
            os.environ[VAR_USUARIO], os.environ[VAR_CLAVE] = cred
            self.srv.pausa_descarga.clear()
        else:
            os.environ.pop(VAR_USUARIO, None)
            os.environ.pop(VAR_CLAVE, None)
            self.srv.pausa_descarga.set()

    def hay_credenciales(self) -> bool:
        return self.credenciales.cargar() is not None

    def usuario_raices(self):
        c = self.credenciales.cargar()
        return c[0] if c else None

    def guardar_credenciales(self, usuario, clave):
        self.credenciales.guardar(usuario, clave)
        self.aplicar_credenciales((usuario, clave))
        self.srv.estado["descarga_jsp"] = None          # "Descargando la agenda…" hasta que termine
        log.info("Credenciales de Raíces guardadas para '%s' (%s)", usuario, self.credenciales.donde)
        self.actualizar_ahora()

    def cerrar_sesion_raices(self):
        usuario = self.usuario_raices()
        self.credenciales.borrar()
        self.aplicar_credenciales(None)
        import descargar_jsp
        descargar_jsp.olvidar_sesion()          # la sesión guardada era de la cuenta anterior
        log.info("Sesión de Raíces cerrada (%s): descarga en pausa", usuario or "-")

    def probar_credenciales(self, usuario, clave) -> tuple[bool, str]:
        """Hace una descarga real con estas credenciales, sin guardarlas. (ok, mensaje)"""
        log.info("Comprobando las credenciales de Raíces de %s…", usuario)
        entorno = {**os.environ, VAR_USUARIO: usuario, VAR_CLAVE: clave}
        extra = {"creationflags": 0x08000000} if sys.platform == "win32" else {}
        try:
            r = subprocess.run(self.cfg["comando_descarga_jsp"], cwd=DATOS, env=entorno, capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=1800, **extra)
        except subprocess.TimeoutExpired:
            return False, "Raíces no ha respondido a tiempo."
        except Exception as e:
            return False, f"No se pudo lanzar la descarga: {e}"
        salida = (r.stdout or "") + (r.stderr or "")
        # la comprobación queda en kiosko.log (la contraseña nunca se escribe en la salida)
        for linea in [l for l in salida.splitlines() if l.strip()][-25:]:
            (log.warning if r.returncode else log.info)("  [comprobación Raíces] %s", linea.replace(clave, "******") if clave else linea)
        if r.returncode == 0:
            try:
                self.srv.ev_jsp_nuevo.set()       # que las pantallas lo muestren ya
            except Exception:
                pass
            guardado = [l for l in salida.splitlines() if "Guardado en" in l]
            n = guardado[-1].rsplit("(", 1)[-1].rstrip(")") if guardado else ""
            return True, f"Conexión correcta con Raíces. Agenda descargada{(': ' + n) if n else ''}."
        errores = [l.split("ERROR:", 1)[1].strip() for l in salida.splitlines() if "ERROR:" in l]
        lineas = [l for l in salida.strip().splitlines() if l.strip()]
        return False, errores[-1] if errores else (lineas[-1] if lineas else "Error desconocido")

    # ---- código de verificación (2FA) fuera de la red del IES
    def pedido_2fa(self):
        return codigo2fa.pendiente()

    def enviar_codigo_2fa(self, codigo):
        codigo2fa.responder(codigo)
        log.info("Código de verificación de Raíces introducido desde el programa")

    def cancelar_2fa(self):
        codigo2fa.cancelar()

    # ---- acciones
    def actualizar_ahora(self):
        self.srv.ev_descarga.set()

    def estado_texto(self) -> str:
        d = self.srv.estado.get("descarga_jsp")
        e = self.srv.estado.get("eventos")
        if self.srv.pausa_descarga.is_set():
            return "En pausa: faltan credenciales de Raíces"
        if codigo2fa.pendiente():
            return "Raíces pide el código de verificación"
        if self.srv.programa.get("freno_2fa"):
            return "Raíces en pausa: pidió el código y nadie lo metió (pulsa Actualizar ahora)"
        if not d:
            return "Descargando la agenda…"
        hora = d["cuando"][11:16]
        if d["ok"]:
            return f"Agenda al día ({e['total'] if e and e.get('ok') else '?'} eventos, {hora})"
        return f"Error en la descarga ({hora})"

    def ultimo_error(self):
        d = self.srv.estado.get("descarga_jsp")
        return d.get("error") if d and not d["ok"] else None
