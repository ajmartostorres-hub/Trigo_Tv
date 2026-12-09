"""
Copias de seguridad de TrigoTV (archivo .ttv), cargar una copia y empezar un curso nuevo.

Un .ttv es un ZIP con un manifest.json y los datos del programa (nunca el código). Lleva:
  usuarios (contraseñas cifradas), configuración, apariencia, pantallas, horario del centro, profesores y PIN (cifrados),
  cuadrante, horario del profesorado, partes de guardias, huelga, noticias y eventos propios, informes y, si se pide,
  las imágenes y vídeos subidos.
No lleva secretos que no hacen falta para recuperar el centro: la contraseña de Raíces, la del correo de avisos y el
token de Telegram (están en el almacén de claves de Windows), ni las sesiones abiertas.

Antes de cargar una copia o de empezar un curso nuevo se guarda SIEMPRE una copia automática del estado actual
en datos/copias/, para poder deshacerlo. Además se hace una copia automática cada día (se guardan las últimas 14).
"""
import json
import re
import shutil
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

FORMATO = 1
ARCHIVOS = ["config.json", "usuarios.json", "apariencia.json", "pantallas.json", "franjas.json", "guardias.json",
            "noticias_centro.json", "eventos_centro.json", "profesores.json", "cuadrante.json", "parte_ajustes.json",
            "huelgas.json", "horario.json", "puesta.json", "pin_clave.bin", "tablets.json", "sorpresas.json", "logos.json"]
CARPETAS = ["partes", "informes"]
MEDIOS = "medios"
# lo que se borra al empezar un curso nuevo (la configuración del centro se queda)
DEL_CURSO_ARCHIVOS = ["profesores.json", "cuadrante.json", "horario.json", "huelgas.json", "guardias.json", "puesta.json",
                      "horario_penalara.pdf", "horario_penalara.json"]
DEL_CURSO_CARPETAS = ["partes", "informes"]
ANUNCIOS = ["noticias_centro.json", "eventos_centro.json"]
# en config.json, lo que es de este ordenador y no se cambia al cargar una copia de otro
CONFIG_LOCAL = {"puerto", "comando_descarga_jsp", "https_certificado", "https_clave", "detras_de_proxy_https"}
MAX_DESCOMPRIMIDO = 3 * 1024 ** 3
GUARDAR_AUTO = 14
RE_NOMBRE = re.compile(r"^[\w.\-]{1,80}\.ttv$")


def _permitido(nombre: str, con_medios=True) -> bool:
    if nombre in ARCHIVOS:
        return True
    partes = nombre.split("/")
    if len(partes) < 2 or any(p in ("", ".", "..") for p in partes) or nombre.startswith("/") or "\\" in nombre:
        return False
    return partes[0] in CARPETAS or (con_medios and partes[0] == MEDIOS)


class Copias:
    def __init__(self, carpeta: Path, version="", centro=lambda: ""):
        self.dir = carpeta
        self.dir_copias = carpeta / "datos" / "copias"
        self.dir_copias.mkdir(parents=True, exist_ok=True)
        self.version = version
        self.centro = centro
        self.pendiente = None                      # copia subida, revisada y a la espera de «Cargar»

    # ------------------------------------------------------------ crear
    def _lista(self, con_medios=True):
        out = [n for n in ARCHIVOS if (self.dir / n).is_file()]
        for c in CARPETAS + ([MEDIOS] if con_medios else []):
            base = self.dir / c
            if base.is_dir():
                out += [p.relative_to(self.dir).as_posix() for p in sorted(base.rglob("*")) if p.is_file() and not p.name.endswith(".tmp")]
        return out

    def crear(self, destino: Path, con_medios=True, motivo="manual") -> dict:
        """Escribe la copia en «destino». Devuelve el manifiesto."""
        archivos = self._lista(con_medios)
        manifest = {"programa": "TrigoTV", "formato": FORMATO, "version": self.version, "centro": self.centro(),
                    "creada": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "motivo": motivo, "con_medios": con_medios,
                    "archivos": len(archivos), "resumen": self.resumen_actual()}
        tmp = destino.with_suffix(".parcial")
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=1))
            for n in archivos:
                z.write(self.dir / n, "datos/" + n)
        tmp.replace(destino)
        return manifest

    def resumen_actual(self) -> dict:
        def contar(nombre):
            try:
                return len(json.loads((self.dir / nombre).read_text(encoding="utf-8")))
            except Exception:
                return 0
        try:
            hor = len(json.loads((self.dir / "horario.json").read_text(encoding="utf-8")).get("profesores", {}))
        except Exception:
            hor = 0
        partes = sorted(p.stem for p in (self.dir / "partes").glob("*.json")) if (self.dir / "partes").is_dir() else []
        return {"profesores": contar("profesores.json"), "usuarios": contar("usuarios.json"), "horario_profesores": hor,
                "partes": len(partes), "desde": partes[0] if partes else None, "hasta": partes[-1] if partes else None}

    def nombre_descarga(self) -> str:
        return f"TrigoTV_copia_{datetime.now():%Y-%m-%d_%H%M}.ttv"

    def copia_interna(self, motivo: str, con_medios=False) -> str:
        """Copia guardada en datos/copias (antes de cargar una copia o de empezar un curso, y la diaria)."""
        nombre = f"{motivo}_{datetime.now():%Y-%m-%d_%H%M%S}.ttv"
        self.crear(self.dir_copias / nombre, con_medios=con_medios, motivo=motivo)
        return nombre

    def automatica(self) -> str | None:
        """Una al día (sin imágenes ni vídeos, para que no ocupe mucho). Se guardan las últimas 14."""
        hoy = datetime.now().strftime("%Y-%m-%d")
        if any(p.name.startswith(f"diaria_{hoy}") for p in self.dir_copias.glob("diaria_*.ttv")):
            return None
        nombre = self.copia_interna("diaria")
        for viejo in sorted(self.dir_copias.glob("diaria_*.ttv"))[:-GUARDAR_AUTO]:
            viejo.unlink(missing_ok=True)
        return nombre

    def listar(self) -> list:
        out = []
        for p in sorted(self.dir_copias.glob("*.ttv"), key=lambda p: p.stat().st_mtime, reverse=True):
            out.append({"nombre": p.name, "tamano": p.stat().st_size, "fecha": datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
                        "motivo": p.name.split("_")[0]})
        return out

    def ruta_guardada(self, nombre) -> Path:
        if not RE_NOMBRE.match(nombre or "") or not (self.dir_copias / nombre).is_file():
            raise ValueError("Esa copia no existe")
        return self.dir_copias / nombre

    # ------------------------------------------------------------ cargar
    def revisar(self, ruta: Path) -> dict:
        """Comprueba que el archivo es una copia de TrigoTV válida y segura. Devuelve su manifiesto."""
        try:
            z = zipfile.ZipFile(ruta)
        except zipfile.BadZipFile:
            raise ValueError("Ese archivo no es una copia de TrigoTV (.ttv) o está dañado")
        with z:
            try:
                manifest = json.loads(z.read("manifest.json").decode("utf-8"))
            except (KeyError, ValueError):
                raise ValueError("Ese archivo no es una copia de TrigoTV: le falta el manifiesto")
            if manifest.get("programa") != "TrigoTV":
                raise ValueError("Ese archivo no es una copia de TrigoTV")
            if int(manifest.get("formato", 0)) > FORMATO:
                raise ValueError("Esa copia es de una versión más nueva de TrigoTV: actualiza el programa antes de cargarla")
            total, nombres = 0, []
            for info in z.infolist():
                if info.filename == "manifest.json" or info.is_dir():
                    continue
                if not info.filename.startswith("datos/") or not _permitido(info.filename[6:]):
                    raise ValueError(f"La copia tiene un archivo que no corresponde («{info.filename[:60]}»): no se carga por seguridad")
                total += info.file_size
                nombres.append(info.filename[6:])
            if total > MAX_DESCOMPRIMIDO:
                raise ValueError("La copia es demasiado grande")
            if "usuarios.json" not in nombres:
                raise ValueError("La copia no tiene usuarios: no se carga (te quedarías sin poder entrar)")
            try:
                usuarios = json.loads(z.read("datos/usuarios.json").decode("utf-8"))
                if not any((u or {}).get("rol") == "admin" for u in (usuarios.values() if isinstance(usuarios, dict) else usuarios)):
                    raise ValueError
            except Exception:
                raise ValueError("La copia no tiene ningún administrador: no se carga (te quedarías sin poder entrar)")
        return {**manifest, "nombres": len(nombres), "con_medios": any(n.startswith(MEDIOS + "/") for n in nombres)}

    def guardar_pendiente(self, ruta_tmp: Path) -> dict:
        m = self.revisar(ruta_tmp)
        destino = self.dir_copias / "subida_pendiente.ttv.part"
        shutil.move(str(ruta_tmp), destino)
        self.pendiente = {"ruta": destino, "manifest": m}
        return m

    def restaurar_pendiente(self) -> dict:
        """Carga la copia subida: guarda antes una copia del estado actual y sustituye los datos."""
        if not self.pendiente or not self.pendiente["ruta"].exists():
            raise ValueError("No hay ninguna copia subida para cargar: súbela otra vez")
        ruta, m = self.pendiente["ruta"], self.revisar(self.pendiente["ruta"])
        seguridad = self.copia_interna("antes_de_cargar", con_medios=False)
        with zipfile.ZipFile(ruta) as z:
            nombres = [i.filename[6:] for i in z.infolist() if i.filename.startswith("datos/") and not i.is_dir()]
            # se vacía lo que la copia sustituye (si la copia no trae medios, los actuales se quedan)
            for n in ARCHIVOS:
                if n == "config.json":
                    continue
                (self.dir / n).unlink(missing_ok=True)
            for c in CARPETAS + ([MEDIOS] if m["con_medios"] else []):
                shutil.rmtree(self.dir / c, ignore_errors=True)
            for n in nombres:
                if n == "config.json":
                    self._fusionar_config(json.loads(z.read("datos/config.json").decode("utf-8")))
                    continue
                destino = self.dir / n
                destino.parent.mkdir(parents=True, exist_ok=True)
                with z.open("datos/" + n) as origen, open(destino, "wb") as f:
                    shutil.copyfileobj(origen, f)
        ruta.unlink(missing_ok=True)
        self.pendiente = None
        return {"seguridad": seguridad, "manifest": m}

    def _fusionar_config(self, nueva: dict):
        ruta = self.dir / "config.json"
        try:
            actual = json.loads(ruta.read_text(encoding="utf-8"))
        except Exception:
            actual = {}
        for k, v in nueva.items():
            if k not in CONFIG_LOCAL:
                actual[k] = v
        tmp = ruta.with_suffix(".tmp")
        tmp.write_text(json.dumps(actual, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(ruta)

    def descartar_pendiente(self):
        if self.pendiente:
            self.pendiente["ruta"].unlink(missing_ok=True)
        self.pendiente = None

    # ------------------------------------------------------------ curso nuevo
    def curso_nuevo(self, anuncios=False) -> dict:
        """Borra los datos del curso (profesores y PIN, cuadrante, horario, partes, huelga, informes) y deja la
        configuración del centro (usuarios, pantallas, horas, apariencia, avisos). Antes guarda una copia completa."""
        seguridad = self.copia_interna("antes_de_curso_nuevo", con_medios=True)
        borrados = []
        for n in DEL_CURSO_ARCHIVOS + (ANUNCIOS if anuncios else []):
            if (self.dir / n).exists():
                (self.dir / n).unlink()
                borrados.append(n)
        for c in DEL_CURSO_CARPETAS:
            if (self.dir / c).is_dir():
                shutil.rmtree(self.dir / c, ignore_errors=True)
                borrados.append(c + "/")
        # ajustes del parte: se queda todo salvo la fecha de inicio de curso (se calcula sola) y el reparto
        ruta = self.dir / "parte_ajustes.json"
        try:
            aj = json.loads(ruta.read_text(encoding="utf-8"))
            aj["inicio_curso"] = ""
            ruta.write_text(json.dumps(aj, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception:
            pass
        return {"seguridad": seguridad, "borrados": borrados}


def archivo_temporal(carpeta: Path) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    fd, nombre = tempfile.mkstemp(suffix=".ttv", dir=carpeta)
    import os
    os.close(fd)
    return Path(nombre)
