# Qué es cada cosa en esta carpeta

```
trigotv\
├── TrigoTV.bat          ← ABRIR TrigoTV en Windows (doble clic). La primera vez instala lo necesario
├── TrigoTV.sh           ← ABRIR TrigoTV en Linux (./TrigoTV.sh)
├── LEEME.md
├── app\                 ← el programa (no hace falta tocarlo)
├── herramientas\        ← crear actualizaciones, compilar el .exe, reinstalar librerías
├── docs\                ← manual e instrucciones
├── datos_centro\        ← (aparece al usarlo) los datos del centro: no compartir, no subir a GitHub
└── .venv\               ← (oculta) Python y librerías: se rehace sola
```

Para usar TrigoTV **solo necesitas `TrigoTV.bat`** (Windows) **o `TrigoTV.sh`** (Linux). Cada `.bat` tiene su `.sh` igual para Linux.

## 🧩 `app\` — el programa
| Archivos | Qué son |
|---|---|
| `*.py` | El código de TrigoTV (servidor, parte, huelgas, horario, actualizador…) |
| `*.html`, `icono.png`, `icono.ico`, `iconos\` | Las páginas (panel, tablet, pantallas, login) y los iconos |
| `version.py` | La versión. La cambia sola `herramientas\crear_actualizacion.bat` |
| `config.json` | Plantilla de configuración (la del centro está en `datos_centro\config.json`) |

## 🛠 `herramientas\`
| Archivo | Para qué |
|---|---|
| `publicar.bat` / `.sh` | Abre la ventana **Publicar TrigoTV** (`publicar_app.py`): comprueba Git, GitHub y la firma, enseña qué cambia y, con un botón, crea la actualización, sube el código y publica el `.ttu` en Releases. Con un texto (`publicar.bat "qué cambia"`) lo hace sin ventana |
| `crear_actualizacion.bat` / `.sh` | Crear una actualización: cada una en su carpeta nueva dentro de `actualizaciones\` |
| `compilar_windows.bat` | Crear el `.exe` y el instalador (salen en `dist\`) |
| `instalar_dependencias.bat` / `.sh` | Volver a instalar Python y las librerías (lo hace solo `TrigoTV.bat`/`.sh` la primera vez) |
| `requisitos.txt` | Lista de librerías |
| `TrigoTV.spec`, `instalador_windows.iss` | Recetas para compilar (las usa `compilar_windows.bat`) |
| `compilar_linux.sh` | Crear el paquete `.deb` para Linux (el «instalador» de Linux) |
| `trigotv.service` | Arrancar TrigoTV como servicio en un servidor Linux |
| `credenciales.env.ejemplo` | Plantilla del usuario de Raíces (solo modo servidor) |
| `ordenar_carpeta.py` | Pasa una carpeta antigua (todo suelto) a este orden |

## 🔒 `datos_centro\` (no tocar, no compartir, no subir a GitHub)
| Dentro | Qué guarda |
|---|---|
| `usuarios.json`, `sesiones.json`, `PRIMER_ACCESO.txt` | Usuarios del panel y sesiones abiertas |
| `profesores.json`, `pin_clave.bin` | Profesorado y sus claves (cifradas) |
| `config.json` | La configuración del centro |
| `cuadrante.json`, `horario.json`, `franjas.json`, `puesta.json`, `huelgas.json`… | Guardias, horarios, sesiones, huelgas |
| `partes\` | El parte de cada día |
| `datos\` (y `datos\copias\`) | Agenda, noticias, tiempo y **copias de seguridad** |
| `entrada\`, `navegador\` | La agenda de Raíces y la sesión del navegador que la descarga |
| `programa\` | Versiones instaladas desde el panel (actualizaciones) |
| `kiosko.log` | Registro de lo que hace TrigoTV |

Para pasar los datos a otro ordenador, no copies esta carpeta: usa una **copia de seguridad (.ttv)** desde
Configuración › Copias.

## 🧹 Se generan solos (se pueden borrar; vuelven a crearse)
`__pycache__\`, `build\` (restos de compilar) y `.venv\` (se rehace sola al abrir `TrigoTV.bat`).
`dist\` tiene el programa compilado: **guarda el instalador que estés usando**.
`actualizaciones\` tiene una carpeta por cada actualización creada (el `.ttu`, `CAMBIOS.txt` con lo que cambia y
una copia de los archivos cambiados). No la borres: sirve de historial y para comparar con la siguiente.
`_programa_antiguo\` (si existe) es el código tal como estaba antes de ordenar la carpeta: cuando
compruebes que todo va bien, puedes borrarla.

## ⚠ Importante
- Si en `datos_centro\` hay un archivo `.credenciales_raices`, el **almacén de claves de Windows no está
  funcionando** en este Python y la contraseña de Raíces está guardada sin cifrar. Ejecuta
  `herramientas\instalar_dependencias.bat`, abre TrigoTV y vuelve a escribir el usuario de Raíces: se guardará en el
  Administrador de credenciales de Windows y ese archivo se borrará solo.
