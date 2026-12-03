"""
Usuarios, sesiones y protección contra fuerza bruta del kiosko.

- Contraseñas guardadas con PBKDF2-SHA256 (600 000 iteraciones y sal aleatoria):
  ni siquiera el administrador puede verlas.
- Sesiones con token aleatorio de 256 bits en cookie HttpOnly + SameSite=Strict.
  En disco solo se guarda el hash del token, así que robar sesiones.json no
  sirve para entrar.
- Tras 5 intentos fallidos desde una IP se bloquea esa IP 15 minutos. Contra un mismo
  usuario el límite es 20 (más alto para que nadie pueda bloquear al administrador a propósito).

Roles:
  "admin"    ve el kiosko y el panel de administración
  "usuario"  solo ve el kiosko
"""
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from pathlib import Path

ITERACIONES = 600_000
ROLES = ("admin", "usuario")
RE_NOMBRE = re.compile(r"^[a-zA-Z0-9._-]{3,32}$")
MIN_CLAVE = 8

MAX_FALLOS_IP = 5
MAX_FALLOS_USUARIO = 20
BLOQUEO_SEG = 15 * 60
VENTANA_FALLOS_SEG = 15 * 60


def _hash_clave(clave: str, sal: bytes = None, iteraciones: int = ITERACIONES) -> str:
    sal = sal or secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", clave.encode("utf-8"), sal, iteraciones)
    return f"pbkdf2_sha256${iteraciones}${sal.hex()}${h.hex()}"


def _verificar_clave(clave: str, guardado: str) -> bool:
    try:
        _, it, sal, h = guardado.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", clave.encode("utf-8"), bytes.fromhex(sal), int(it))
        return hmac.compare_digest(calc.hex(), h)
    except Exception:
        return False


# Hash ficticio para que comprobar un usuario inexistente tarde lo mismo
# que uno existente (no revela qué usuarios existen)
_HASH_FICTICIO = _hash_clave(secrets.token_hex(16))


def _guardar(ruta: Path, datos):
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        tmp.chmod(0o600)
    except Exception:
        pass
    tmp.replace(ruta)


def validar_clave(clave: str):
    if len(clave or "") < MIN_CLAVE:
        raise ValueError(f"La contraseña debe tener al menos {MIN_CLAVE} caracteres")


# ======================================================================
class Usuarios:
    def __init__(self, ruta: Path):
        self.ruta = ruta
        self._lock = threading.Lock()
        self._datos = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}

    def vacio(self) -> bool:
        return not self._datos

    def listar(self) -> list[dict]:
        with self._lock:
            return [{"nombre": n, "rol": d["rol"], "creado": d.get("creado", ""), "ultimo_acceso": d.get("ultimo_acceso", "")}
                    for n, d in sorted(self._datos.items())]

    def rol(self, nombre: str):
        d = self._datos.get(nombre)
        return d["rol"] if d else None

    def crear(self, nombre: str, clave: str, rol: str):
        if not RE_NOMBRE.match(nombre or ""):
            raise ValueError("Nombre de usuario no válido (3-32 caracteres: letras, números, . _ -)")
        if rol not in ROLES:
            raise ValueError("Rol no válido")
        validar_clave(clave)
        with self._lock:
            if nombre in self._datos:
                raise ValueError("Ese usuario ya existe")
            self._datos[nombre] = {"rol": rol, "clave": _hash_clave(clave), "creado": time.strftime("%Y-%m-%d %H:%M")}
            _guardar(self.ruta, self._datos)

    def cambiar_clave(self, nombre: str, clave: str):
        validar_clave(clave)
        with self._lock:
            if nombre not in self._datos:
                raise ValueError("No existe ese usuario")
            self._datos[nombre]["clave"] = _hash_clave(clave)
            _guardar(self.ruta, self._datos)

    def cambiar_rol(self, nombre: str, rol: str):
        if rol not in ROLES:
            raise ValueError("Rol no válido")
        with self._lock:
            if nombre not in self._datos:
                raise ValueError("No existe ese usuario")
            if rol != "admin" and self._datos[nombre]["rol"] == "admin" and self._num_admins() <= 1:
                raise ValueError("Debe quedar al menos un administrador")
            self._datos[nombre]["rol"] = rol
            _guardar(self.ruta, self._datos)

    def borrar(self, nombre: str):
        with self._lock:
            if nombre not in self._datos:
                raise ValueError("No existe ese usuario")
            if self._datos[nombre]["rol"] == "admin" and self._num_admins() <= 1:
                raise ValueError("No se puede borrar el último administrador")
            del self._datos[nombre]
            _guardar(self.ruta, self._datos)

    def comprobar(self, nombre: str, clave: str) -> bool:
        d = self._datos.get(nombre)
        ok = _verificar_clave(clave, d["clave"] if d else _HASH_FICTICIO)
        if ok and d:
            with self._lock:
                d["ultimo_acceso"] = time.strftime("%Y-%m-%d %H:%M")
                _guardar(self.ruta, self._datos)
        return bool(ok and d)

    def _num_admins(self):
        return sum(1 for d in self._datos.values() if d["rol"] == "admin")


# ======================================================================
class Sesiones:
    def __init__(self, ruta: Path, duracion_h: float, recordar_dias: float):
        self.ruta = ruta
        self.duracion = duracion_h * 3600
        self.recordar = recordar_dias * 86400
        self._lock = threading.Lock()
        self._datos = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
        self._limpiar()

    @staticmethod
    def _h(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def crear(self, usuario: str, recordar: bool, dur_s: float = None) -> tuple[str, int]:
        token = secrets.token_urlsafe(32)
        dur = dur_s or (self.recordar if recordar else self.duracion)
        with self._lock:
            self._datos[self._h(token)] = {"usuario": usuario, "expira": time.time() + dur, "dur": dur}
            self._limpiar()
            _guardar(self.ruta, self._datos)
        return token, int(dur)

    def usuario(self, token: str):
        if not token:
            return None
        s = self._datos.get(self._h(token))
        if not s or s["expira"] < time.time():
            return None
        # renovación deslizante: mientras se use, no caduca
        if s["expira"] - time.time() < s["dur"] / 2:
            with self._lock:
                s["expira"] = time.time() + s["dur"]
                _guardar(self.ruta, self._datos)
        return s["usuario"]

    def cerrar(self, token: str):
        with self._lock:
            if self._datos.pop(self._h(token or ""), None):
                _guardar(self.ruta, self._datos)

    def cerrar_de_usuario(self, usuario: str, salvo_token: str = None):
        salvo = self._h(salvo_token) if salvo_token else None
        with self._lock:
            antes = len(self._datos)
            self._datos = {k: v for k, v in self._datos.items() if v["usuario"] != usuario or k == salvo}
            if len(self._datos) != antes:
                _guardar(self.ruta, self._datos)

    def _limpiar(self):
        ahora = time.time()
        self._datos = {k: v for k, v in self._datos.items() if v["expira"] > ahora}


# ======================================================================
class Bloqueos:
    """Limita los intentos de inicio de sesión por IP y por usuario."""

    def __init__(self):
        self._fallos: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _recientes(self, clave):
        ahora = time.time()
        lista = [t for t in self._fallos.get(clave, []) if ahora - t < VENTANA_FALLOS_SEG]
        self._fallos[clave] = lista
        return lista

    def bloqueado(self, ip: str, usuario: str) -> int:
        """Segundos que quedan de bloqueo (0 si no está bloqueado)."""
        with self._lock:
            peor = 0
            for clave, maximo in ((f"ip:{ip}", MAX_FALLOS_IP), (f"u:{usuario.lower()}", MAX_FALLOS_USUARIO)):
                lista = self._recientes(clave)
                if len(lista) >= maximo:
                    peor = max(peor, int(lista[-1] + BLOQUEO_SEG - time.time()))
            return max(0, peor)

    def fallo(self, ip: str, usuario: str):
        with self._lock:
            for clave in (f"ip:{ip}", f"u:{usuario.lower()}"):
                self._fallos.setdefault(clave, []).append(time.time())

    def exito(self, ip: str, usuario: str):
        with self._lock:
            self._fallos.pop(f"ip:{ip}", None)
            self._fallos.pop(f"u:{usuario.lower()}", None)
