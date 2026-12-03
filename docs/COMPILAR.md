# Compilar TrigoTV

Se genera un programa de escritorio que:

1. La primera vez pide el **usuario y la contraseña de Raíces**, los comprueba
   haciendo una descarga real y los guarda en el almacén seguro del sistema
   (Administrador de credenciales en Windows, llavero en Linux).
2. Arranca el kiosko en segundo plano y deja un **icono junto al reloj** con:
   Abrir TrigoTV · Administración · Actualizar agenda ahora ·
   Introducir código de verificación (cuando Raíces lo pide) ·
   **Cerrar sesión de Raíces** (e introducir otras credenciales) ·
   Iniciar con el ordenador · Abrir carpeta de datos · Salir.
3. Se **inicia solo** cada vez que se enciende el ordenador y se entra en la sesión.

> Hay que compilar **en el mismo sistema** al que va destinado: el `.exe` en
> Windows y el `.deb` en Linux (PyInstaller no compila de uno a otro).

---

## Windows → `.exe`

**Necesitas:**
- [Python 3.10 o superior](https://www.python.org/downloads/) marcando
  *Add python.exe to PATH* al instalarlo.
- *(Opcional, para tener un único instalador)* [Inno Setup 6](https://jrsoftware.org/isdl.php).

**Compilar:** doble clic en `herramientas\compilar_windows.bat` (o ejecútalo en una consola).

**Resultado:**
- `dist\TrigoTV-Instalador.exe`: instalador para repartir (si tienes Inno Setup).
  Instala sin pedir permisos de administrador, crea los accesos directos y
  al desinstalar quita también el inicio automático.
- `dist\TrigoTV\TrigoTV.exe`: el programa sin instalador (copia la carpeta entera).

**En el ordenador del kiosko** hace falta **Google Chrome o Microsoft Edge**
(Edge ya viene con Windows), que es el navegador que usa la macro de Raíces.

La primera vez, Windows preguntará si permites que el programa acceda a la
red: marca **Redes privadas** para que las pantallas del centro puedan
conectarse (y **públicas** solo si vas a dar acceso desde fuera sin proxy).

---

## Linux → `.deb` (Ubuntu, Debian, Linux Mint)

**Necesitas (una vez):**

```
sudo apt install python3-venv python3-tk python3-gi \
     gir1.2-ayatanaappindicator3-0.1 binutils dpkg-dev
```

**Compilar:**

```
chmod +x herramientas/compilar_linux.sh
./herramientas/compilar_linux.sh
```

**Resultado:** `dist/trigotv_1.0.0_amd64.deb`

**Instalar en el ordenador del kiosko:**

```
sudo apt install ./trigotv_1.0.0_amd64.deb
```

Aparece como **TrigoTV** en el menú de aplicaciones. Necesita
**Google Chrome o Chromium** instalado.

**Icono de la bandeja en GNOME:** Ubuntu lo muestra de serie. En otras
distribuciones con GNOME instala la extensión *AppIndicator and
KStatusNotifierItem Support*. Si aun así no aparece, el programa abre una
pequeña ventana de control con las mismas opciones (también puedes forzarla
lanzándolo con `trigotv --ventana`).

---

## Actualizar sin reinstalar (paquetes .ttu)

Para cambios en el código (`.py`, páginas `.html`), no hace falta recompilar ni reinstalar:

```
herramientas\crear_actualizacion.bat "qué cambia"      (o python app\crear_actualizacion.py --notas "qué cambia")
```

Crea una carpeta nueva en `actualizaciones/` (por ejemplo `actualizaciones/2026-12-03 1850 - Fotovoltaica/`) con
`TrigoTV-actualizacion-<versión>.ttu`, `CAMBIOS.txt` (qué cambia y qué archivos respecto a la anterior) y
`archivos_cambiados/`. Si no ha cambiado nada desde la anterior, no la crea. El `.ttu` va firmado con la clave de `~/.trigotv_firma/clave_privada.pem`
(se crea la primera vez: **haz copia y no la subas a GitHub**). Se sube en **Configuración › Actualizar programa**:
se comprueba la firma (la del primer paquete instalado queda fijada), las huellas, que compile y que no necesite
librerías nuevas; se instala en la carpeta de datos (`programa/actual`, no hace falta ser administrador del
ordenador), se reinicia solo y, si no arranca dos veces, vuelve a la versión anterior. Librerías nuevas, `rutas.py`
y `actualizar.py` necesitan el instalador completo. Un instalador nuevo con una versión igual o posterior manda
sobre lo instalado desde el panel.

### Instalación automática desde GitHub

`python app\crear_actualizacion.py --notas "…" --github usuario/repo` (o `herramientas\crear_actualizacion.bat "…" usuario/repo`) publica el .ttu como Release (con `gh`).
En el panel (Actualizar programa › Actualizaciones automáticas) se pone el repositorio (y un token de solo lectura
si es privado; se guarda en el almacén de claves). TrigoTV consulta `api.github.com` cada 6 h, descarga el `.ttu`
más nuevo, comprueba firma y huellas y lo instala a la hora elegida (o solo avisa). Necesita salida a internet;
en una intranet aislada, súbelo a mano desde el panel.

## Dónde guarda las cosas

| | Windows | Linux |
|---|---|---|
| Programa | `%LOCALAPPDATA%\Programs\TrigoTV` | `/opt/trigotv` |
| Datos, config y registro | `%APPDATA%\TrigoTV` | `~/.local/share/trigotv` |
| Datos sin compilar (`TrigoTV.bat`, `python3 app/servidor.py`) | `datos_centro\` junto a la carpeta `app\` | `datos_centro/` |
| Credenciales de Raíces | Administrador de credenciales | Llavero (GNOME Keyring/KWallet) |
| Inicio automático | Registro: `HKCU\…\Run\TrigoTV` | `~/.config/autostart/trigotv.desktop` |

En la carpeta de datos (menú → *Abrir carpeta de datos*) están `config.json`
(puerto, web de noticias, HTTPS…), `kiosko.log` y, la primera vez,
`PRIMER_ACCESO.txt` con la contraseña del usuario `admin` de la web.
Sin compilar, los datos van en `datos_centro/` (las instalaciones antiguas, con los datos sueltos junto al
código, se ordenan solas al arrancar; queda apuntado en `ordenar_datos.log`). Ver `ESTRUCTURA.md`.

## Código de verificación (fuera de la red del IES)

En la red del centro Raíces entra solo con usuario y contraseña. Si el
ordenador está fuera, Raíces pide además un código de verificación: TrigoTV
abre una ventana para escribirlo (con aviso junto al reloj) y también lo
puedes meter desde Administración en la web. Después guarda la sesión, así
que no vuelve a pedirlo hasta que Raíces la caduque.

## Primer uso

1. Abre **TrigoTV**: pide usuario y contraseña de Raíces → *Comprobar y guardar*.
2. Aparece la contraseña del usuario `admin` de la web → *Abrir administración*
   y cámbiala en *Mi contraseña*.
3. Listo: el icono queda junto al reloj y el kiosko está en `http://<IP-de-este-equipo>:8080/`.

Para cambiar de cuenta de Raíces: icono → **Cerrar sesión de Raíces…** →
introduce las nuevas credenciales. Mientras no haya credenciales, la descarga
de la agenda queda en pausa (el kiosko sigue mostrando la última).

## Si algo falla

- **Registro:** `kiosko.log` en la carpeta de datos, o en la web: Administración → Registro.
- **Captura del error de Raíces:** `entrada/error_descarga.png` en la carpeta de datos.
- **Ajustar los botones de Raíces** (si la web cambia): edita `config.json` →
  `descarga` → `pasos`. Para obtener los selectores, ejecuta desde el código
  fuente `python3 descargar_jsp.py --grabar` (ver LEEME.md).
- **"Ya está en marcha":** solo puede haber una copia abierta; si sale este
  aviso sin estarlo, otro programa usa el puerto 8080: cámbialo en `config.json`.
