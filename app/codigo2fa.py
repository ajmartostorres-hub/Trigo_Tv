"""
Petición del código de verificación (2FA) de Raíces.

Fuera de la red del IES, Raíces pide un código además de la contraseña.
La macro (que trabaja sin pantalla) no puede escribirlo sola, así que:

  1. La macro deja una petición en entrada/2fa_pedido.json y espera.
  2. El programa de escritorio (ventana + aviso junto al reloj) o el panel
     de Administración de la web la ven y piden el código a la persona.
  3. El código se deja en entrada/2fa_codigo.txt; la macro lo recoge,
     lo introduce en Raíces y borra los dos archivos.
"""
import json
import re
import time
from datetime import datetime
from pathlib import Path

from rutas import DATOS

CARPETA = DATOS / "entrada"
PEDIDO = CARPETA / "2fa_pedido.json"
CODIGO = CARPETA / "2fa_codigo.txt"
RE_CODIGO = re.compile(r"^[0-9A-Za-z]{4,12}$")


def _atomico(ruta: Path, texto: str):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix(ruta.suffix + ".tmp")
    tmp.write_text(texto, encoding="utf-8")
    try:
        tmp.chmod(0o600)
    except Exception:
        pass
    tmp.replace(ruta)


def pedir(mensaje: str, intento: int, espera_seg: int):
    CODIGO.unlink(missing_ok=True)
    _atomico(PEDIDO, json.dumps({
        "cuando": datetime.now().isoformat(timespec="seconds"),
        "caduca": time.time() + espera_seg,
        "mensaje": mensaje, "intento": intento,
    }, ensure_ascii=False))


def esperar_codigo(espera_seg: int):
    """Espera a que alguien deje el código. Devuelve el código o None si se agota el tiempo."""
    fin = time.time() + espera_seg
    while time.time() < fin:
        if CODIGO.exists():
            try:
                codigo = CODIGO.read_text(encoding="utf-8").strip()
            finally:
                CODIGO.unlink(missing_ok=True)
            if RE_CODIGO.match(codigo):
                return codigo
        if not PEDIDO.exists():       # alguien canceló la petición
            return None
        time.sleep(1)
    return None


def pendiente():
    """La petición en curso (dict) o None."""
    try:
        p = json.loads(PEDIDO.read_text(encoding="utf-8"))
        if p.get("caduca", 0) > time.time():
            p["quedan_seg"] = int(p["caduca"] - time.time())
            return p
    except Exception:
        pass
    return None


def responder(codigo: str):
    codigo = (codigo or "").strip().replace(" ", "")
    if not RE_CODIGO.match(codigo):
        raise ValueError("El código debe tener entre 4 y 12 letras o números")
    if not pendiente():
        raise ValueError("Raíces no está esperando ningún código ahora mismo")
    _atomico(CODIGO, codigo)


def cancelar():
    PEDIDO.unlink(missing_ok=True)
    CODIGO.unlink(missing_ok=True)
