# TrigoTV · IES Felipe Trigo (Móstoles)

> 📘 **Manual del parte de guardias** (paso a paso, con capturas): [docs/manual](docs/manual/README.md)

Tablón informativo con dos listas, **próximos eventos** (sacados de la agenda de
Raíces) y **noticias** (sacadas de una web). Se actualiza solo y está protegido
con inicio de sesión para poder abrirlo al exterior.

Se puede usar de dos formas:

- **Como programa de escritorio** (`.exe` para Windows o `.deb` para Linux):
  pide una vez las credenciales de Raíces, arranca solo al encender el
  ordenador y se controla desde el icono junto al reloj. **Cómo compilarlo e
  instalarlo: [COMPILAR.md](COMPILAR.md).**
- **Como script** en un servidor: `python3 app/servidor.py` (lo que se explica abajo).

## Cómo funciona

```
 descargar_jsp.py (Chrome) ──► entrada/Principal.jsp ─┐
                                                      ├─► servidor.py ──► pantallas y navegadores
 web de noticias (RSS o HTML) ────────────────────────┘     (con login)
```

- **Eventos:** el servidor lanza la macro cada 30 minutos. La macro entra en
  Raíces con usuario y contraseña, pulsa "Agenda" y captura el `Principal.jsp`
  del tráfico de red (lo que harías con F12). Las pantallas se actualizan al
  instante, sin recargar.
- **Noticias:** se descargan cada 15 minutos (RSS si la web lo tiene, si no el HTML).
- Si algo falla, se siguen mostrando los últimos datos buenos.

## Panel de administración (`/admin`)

> **Al empezar el curso: Profesorado › 🚀 Puesta en marcha.** Cuatro pasos en orden, y cada
> uno se confirma antes de abrir el siguiente: **1) sesiones del centro** (turno de mañana,
> de tarde/vespertino o los dos; se pueden generar de golpe; no se admiten nombres repetidos
> ni sesiones que se pisen; las de tarde se llaman «1ª T», «Recreo T»…), **2) profesorado**
> (lista y PIN), **3) horario de cada profesor** (PDF) y **4) cuadrante de guardias semanales**
> (CSV o Excel; no se confirma si tiene profesores fuera de la lista o sesiones que ya no existen). El PDF no se puede subir hasta
> confirmar los pasos 1 y 2. Cada confirmación guarda una huella (`puesta.json`): si después
> cambian las sesiones, los profesores, el horario o el cuadrante, ese paso vuelve a pedir confirmación y
> los siguientes esperan. Al terminar, el panel lleva a lo diario: **las ausencias**, que
> salen destacadas en Inicio y en Profesorado › Hoy.
> **Hasta terminarla por primera vez (y tras «Empezar un curso nuevo») el panel solo abre la
> puesta en marcha** y Copias de seguridad. Después, un cambio pide reconfirmar ese paso, pero
> no cierra el panel. La palabra para confirmar «Empezar un curso nuevo» es **Alzheimer**.

Seis pestañas:

- **Estado:** agenda, descarga de Raíces, noticias de la web, pantallas
  conectadas y registro de actividad. Botones para actualizar al momento.
  Si Raíces pide el **código de verificación**, aparece aquí arriba un aviso
  para escribirlo (también en el programa de escritorio).
- **Eventos:** dos listas.
  - *Eventos del centro*: los creados desde aquí (título, descripción,
    fechas, todo el día u horas, y tipo: prioridad alta, media, baja o
    festivo). **Se pueden modificar y borrar.**
  - *Eventos de Raíces* 🔒: **solo lectura**. Se ven, pero no se pueden
    modificar ni borrar desde TrigoTV (ni desde el panel ni por la API);
    para cambiarlos hay que hacerlo en Raíces. Encima, en una misma barra:
    **cada cuánto se actualiza** (de 15 minutos a 24 horas; se aplica al
    momento y se guarda), el botón **Actualizar ahora** (con un minuto de
    espera entre pulsaciones y sin lanzar dos descargas a la vez) y la
    última y próxima descarga.
  En las pantallas salen todos juntos, ordenados por fecha y hora.
- **Guardias:** se arrastra el archivo con las guardias del día (Excel
  `.xlsx` o `.csv`) y las pantallas muestran, según la hora, los profesores
  de guardia y dónde están, más quién viene después; la franja cambia sola de
  una hora a otra y desaparece cuando no hay guardias.
  - De entrada se ven en un **panel grande** (40 % del alto de la pantalla,
    ajustable del 20 al 65 %) con una tarjeta por profesor; si hay pocos, las
    tarjetas se agrandan, y si no caben todos, van pasando por páginas. En
    Apariencia → Guardias se puede cambiar a una **franja compacta** de una
    línea, ponerla arriba o abajo, u ocultarla.
  - El archivo se reconoce por los títulos de las columnas: *Hora* (o
    *Desde*/*Hasta*), *Profesor de guardia*, *Lugar*/*Aula*/*Zona*,
    *Grupo*, *Observaciones*… La hora puede ser «08:30», «8.30»,
    «08:30-09:25» o una franja («1ª», «2ª hora», «Recreo»). También vale
    una tabla con una columna por zona (*Planta 1*, *Patio*…).
  - Varios profesores en una celda: sepáralos con `;` o en líneas distintas
    (la coma no separa, para respetar «Apellidos, Nombre»).
  - Hay una **plantilla de ejemplo** descargable y un **horario de franjas**
    editable (al cambiarlo, las guardias cargadas se recalculan solas).
  - El panel muestra qué columnas ha reconocido, avisa de las filas que no
    entiende y de si el archivo es de otro día, y enseña qué sale ahora en
    pantalla.
  - **Privacidad:** si el archivo incluye a quién se cubre (profesor
    ausente), eso **no se envía a las pantallas** salvo que se active en
    Apariencia → Guardias.
- **Tiempo:** el tiempo en la cabecera de las pantallas (temperatura, cielo,
  máxima y mínima de hoy, humedad, viento, lluvia y previsión de 3 días).
  - Fuente principal: la estación de **Meteoclimatic Móstoles-SW**
    (ESMAD2800000028935E), en el mismo código postal que el instituto. Sus
    datos tienen licencia Creative Commons no comercial: las pantallas citan
    la estación y Meteoclimatic. Se puede poner otra estación en la pestaña Tiempo.
  - Si falla, con una **clave gratuita de AEMET OpenData**
    (https://opendata.aemet.es/centrodedescargas/altaUsuario) usa los datos
    reales de la **estación de AEMET más cercana** al instituto (se elige sola
    o a mano de una lista ordenada por distancia).
  - Si tampoco, usa Open-Meteo (modelo meteorológico, no una estación). El cielo
    y la previsión vienen siempre de Open-Meteo. Se actualiza cada 15 min.
  - Por defecto **se alterna con las noticias**: cuando las noticias terminan
    una vuelta, su recuadro muestra el tiempo en grande (15 s, ajustable) y
    vuelve a las noticias. También puede ir solo en la cabecera, en los dos
    sitios o no mostrarse (Apariencia → El tiempo).
  - Se configura en la pestaña **Tiempo**; dónde se ve, en Apariencia.
- **Fotovoltaica** (pestaña *Fotovoltaica*): producción solar del centro
  alternando con las noticias y el tiempo: potencia ahora (y % de la potencia
  instalada), energía de hoy y total, consumo del centro y cuánto cubre el sol,
  CO₂ evitado (si se pone el factor de la factura) y la curva del día.
  - Fuentes preparadas: **Fronius** (API local del inversor, sin internet),
    **Fronius Solar.web** (la web de Fronius, con la Solar.web Query API: AccessKeyId,
    AccessKeyValue y «Buscar mis instalaciones»; necesita internet y el servicio de pago de Fronius),
    **SolarEdge** (portal, con identificador y clave), **cualquier JSON** (se indica en qué
    campo está cada dato y, si la plataforma pide clave, las cabeceras; «Probar la conexión»
    enseña lo que devuelve) y
    **datos de ejemplo** para ver el diseño (en pantalla pone «DATOS DE EJEMPLO»).
  - Viene desactivada: se activa al tener acceso a los datos del inversor.
  - Las claves (Solar.web, SolarEdge, cabeceras) se guardan en el almacén de claves del sistema,
    no en config.json, así que no van en las copias de seguridad.
- **Parte de guardias digital** (pestaña *Parte de guardias* y página `/parte`
  para la tablet de la sala de profesores): sustituye a la hoja «Guardias de aula».
  - Jefatura carga una vez el **cuadrante semanal** (buscando a cada profesor
    por su nombre, por hora y día) y cada día se genera solo el parte.
  - Jefatura apunta las **ausencias** (profesor, nota como «TD» o «desde 12:20»
    y, por hora, grupo y aula).
  - En la **tablet**, cada profesor de guardia **firma** y se apunta como
    **profesor que acude** a un grupo buscando su nombre y con su **PIN** (4–8 letras o cifras,
    guardado cifrado; 5 fallos = bloqueo de 10 min). Los PIN se generan e
    imprimen desde el panel.
  - **Firma de presencia:** tick verde si ha firmado y X roja si no (la X sale
    cuando la hora ya ha empezado; antes, un reloj gris; si falta a esa hora,
    «Ausente»). Se firma desde 10 min antes de empezar la hora hasta 15 min
    después de acabar; fuera de ese tiempo solo jefatura puede «Marcar firmada».
  - **«Voy yo»:** solo pueden apuntarse a un grupo los profesores que ya han
    firmado esa hora, con su PIN, y de uno en uno (jefatura puede asignar más).
  - **Caritas** junto al nombre según a cuántos grupos sin profesor ha ido cada
    uno este curso frente a lo que le tocaba (grupos de cada hora ÷ profesores
    de guardia presentes): 😊 su parte o más · 😐 menos, o sin ocasión aún ·
    😠 ninguno cuando le tocaba al menos uno. Tabla «Guardias del curso» en el
    panel, con fecha de inicio de curso y opción de ocultarlas en tablet o pantallas.
  - **Avisos de grupos sin cubrir:** si una hora lleva unos minutos empezada (5 por
    defecto) y un grupo sigue sin profesor, la tablet lo pone en rojo parpadeando y
    pita, las pantallas lo marcan «⚠ Sin profesor» y jefatura recibe un aviso por
    **correo** y/o **Telegram** (una sola vez por grupo; si falla, se reintenta).
  - **Informe mensual:** el día 1 (configurable) se envía el informe del mes anterior
    (PDF si está Playwright, si no HTML, más el CSV) y se guarda en `datos/informes/`.
    También se puede ver, imprimir o enviar cualquier mes desde el panel.
  - **Gráfica resumen** de barras al final de «Guardias del curso» y del informe:
    grupos atendidos por profesor frente a los que le tocaban.
  - La contraseña del correo y el token de Telegram se guardan en el almacén de
    claves de Windows (o en `avisos_claves.json`), nunca en `config.json`.
  - Las pantallas muestran en el panel de guardias los grupos sin profesor
    («Por asignar», en rojo) y quién atiende cada uno.
  - **Hoja imprimible / PDF** con el formato de la de papel y **exportación CSV**
    por fechas. Cada parte se guarda en `partes/AAAA-MM-DD.json` con su registro.
  - Si un día se sube el archivo de guardias diario, manda el archivo.
- **Reparto automático de grupos** (interruptor en Profesorado › Hoy, desactivado por
  defecto): al empezar cada hora, cada grupo sin profesor se asigna al profesor de guardia
  que ya ha firmado, está libre y va más por debajo de su cuota (grupos a los que ha ido −
  los que le tocaban desde el inicio de curso, lo mismo que las caritas). Quien pulsa
  «Dejar» no lo vuelve a recibir; lo que jefatura cambia a mano no se toca; «Voy yo» sigue
  funcionando. Queda en el registro del día con la cuota de cada uno.
- **Copias de seguridad y curso nuevo** (Configuración › Copias y curso nuevo): descarga
  todos los datos en un archivo **.ttv** (ZIP con manifiesto; sin la contraseña de Raíces,
  del correo ni el token de Telegram), carga una copia (se comprueba antes: solo archivos
  de datos, con al menos un administrador) y **empieza un curso nuevo** (borra profesores,
  cuadrante, horario, partes, huelga e informes; deja usuarios y configuración). Antes de
  cargar o borrar se guarda siempre una copia en `datos/copias/`, y cada día una
  automática (las últimas 14). No hace falta reiniciar: los datos se recargan en marcha.
- **Horario del profesorado** (Profesorado › Horario): se sube el PDF **«Horario semanal:
  Profesores» de Peñalara GHC** (es el único formato que se lee). Cada página es una plaza:
  se reconoce por el código de la cabecera (`0173-D-…`) o por el nombre; si la plaza es
  compartida («Nombre Uno/ Nombre Dos») el horario se pone a las dos personas. Las casillas
  son los rectángulos de color (una clase de varias horas cuenta en todas), con grupo
  (`1AFDM02`, `2ELEB01-A`…), aula y materia; «GUARDIA» es guardia y lo demás, otra tarea.
  Cada fila se une a la sesión del centro **por sus horas** (mañana y tarde); si hay horas
  que no son ninguna sesión, se avisa y el paso 3 no se confirma. En el paso 1 se pueden
  **sacar las sesiones del mismo PDF**. Comprobado con el PDF real del centro (108 páginas):
  clases, guardias y otras tareas cuadran con los totales que imprime Peñalara en cada página.
  Con el horario, al apuntar una ausencia se rellenan solos sus grupos y aulas, y los días
  de huelga quien no ha firmado sale ausente en el parte **hora a hora**, sin generar guardias de grupo. Además, el **cuadrante de
  guardias se puede sacar del horario** (casillas «GUARDIA»), eligiendo qué guardias cuentan
  (SEC-FP - Guardias, Biblioteca, recreo). Las guardias de **biblioteca** se distinguen de las de
  aula (`cuadrante.json` → `lugar`) y salen con la etiqueta «📚 Biblioteca» en el parte, la tablet,
  la pantalla y la hoja impresa; por lo demás funcionan igual (cubren grupos y cuentan en la cuota).
  En el CSV del cuadrante se marcan con «(Biblioteca)» detrás del nombre. Necesita `pdfplumber`.
- **Preparar las tablets con un QR** (Profesorado › Hoy y Huelgas → «📱 Preparar la tablet…»): un enlace de
  un solo uso (15 min) que se escanea con la cámara; la tablet queda con una sesión propia de 400 días solo para
  esa página, sin usuario ni contraseña. «Desconectar las tablets» las cierra todas. El QR lo genera `qr.py`
  (sin librerías). Además, al iniciar sesión se vuelve a la página que se pedía (/parte, /huelga o /admin).
- **Actualizar el programa** (Configuración › Actualizar programa): se sube un paquete `.ttu` creado con
  `crear_actualizacion.py` (firmado con Ed25519; la clave del primer paquete queda fijada). Se instala en
  `programa/actual` de la carpeta de datos y TrigoTV se reinicia solo; si la versión nueva no arranca dos veces,
  vuelve sola a la anterior. Con salida a internet, también se puede **instalar sola desde las Releases de
  GitHub** a la hora elegida (`crear_actualizacion.py --github usuario/repo`). Ver COMPILAR.md.
- **Sustitutos** (Profesorado › Profesores y PIN → «Sustituto»): el sustituto hereda el horario y las
  guardias del titular entre dos fechas (`profesores.json` → `sustituye`) y firma con su propia clave; el
  titular no sale de guardia ni cuenta en las huelgas esos días. «Terminar sustitución» la cierra hasta ayer.
  La clave de firma es **alfanumérica** (4–8 letras o cifras); con «Usar el código de cada uno como clave»
  cada profesor firma con su código (017A…), sabiendo que los códigos no son secretos.
- **Huelgas** (Profesorado › Huelgas y tablet en `/huelga`): cada día hay como mucho
  tres huelgas, una de cada tipo (general y total = todo el día; parcial = de tal hora
  a tal hora), y jefatura las **enciende o apaga** con un interruptor. No se programan
  días ni se acumulan: solo existe la huelga de hoy. En la tablet de huelga, quien NO
  la secunda **escribe solo su PIN** (no busca su nombre), marca en casillas grandes
  qué huelgas no secunda (regla de presencia: si firmas, estás en el centro, así que firmas todas las de todo el día; la parcial puede quedar sin firmar. Con el horario cargado, solo salen las huelgas que te afectan; con «Me sumo a la huelga» se retira la firma y queda la hora) y pulsa
  **Firmar**. Por eso cada profesor tiene un PIN distinto: los PIN nuevos nunca se
  repiten y el panel avisa si hay dos iguales de antes. La tablet no muestra quién ha
  firmado. Jefatura ve las firmas, marca firmas u «otro motivo» y, **al acabar la
  jornada, descarga el listado** (PDF o CSV) de quién ha firmado y quién no. **Hasta
  que no se descarga, no se puede abrir la huelga del día siguiente**; al abrirla, las
  firmas anteriores se borran del programa (el registro es el archivo descargado).
  También puede pasar las ausencias por huelga al parte de guardias.
- **Varias pantallas, cada una con lo suyo** (Configuración › Pantallas del centro):
  solo el ordenador de TrigoTV tiene el programa; cada otro ordenador abre en el
  navegador la dirección de su pantalla (`http://IP:8080/?pantalla=hall`) con un
  lanzador `.bat` que se descarga del panel y se copia en `shell:startup`.
  Vienen tres: **Jefatura** (el parte del día a pantalla completa: faltas, guardias,
  grupos sin profesor y el resto del día), **Hall** (noticias y eventos, sin datos
  del profesorado) y **Sala de profesores** (guardias de ahora más noticias y
  eventos). Si se pone la IP del ordenador de una pantalla, ese ordenador ve
  siempre esa pantalla sin iniciar sesión y el servidor no le envía nada que su
  pantalla no muestre (el hall nunca recibe ausencias ni guardias).
  - **Diseño por huecos** (en la tarjeta de cada pantalla: «Cómo se reparte la pantalla» ›
    «Por huecos» › 🎨 *Editar el diseño*): se elige una plantilla (una sola, dos columnas,
    dos filas, grande + 2 o + 3 al lado, grande arriba + 2 abajo, tres columnas, 2×2) y qué va
    en cada hueco: noticias (carrusel o lista, alternando o no con el tiempo y la fotovoltaica),
    eventos (normal o compacta), el tiempo, la fotovoltaica, un reloj grande, las guardias de
    ahora o un texto propio. Además: cabecera completa, compacta o sin cabecera; el tiempo en la
    cabecera; franja de guardias arriba o abajo; y una **cinta que pasa abajo** con los titulares,
    los próximos eventos o un texto. Con vista previa en directo. Cada pantalla tiene su diseño;
    sin diseño, se ve como siempre.
- **Noticias del centro:** crear, editar, ordenar y borrar noticias propias
  con texto, **imágenes y vídeos** (se suben arrastrándolos), **vídeos de
  YouTube**, enlace «Más información», fechas de publicación y retirada
  automáticas y opción «Destacada». Al guardar salen en las pantallas al
  instante. Se admiten JPG, PNG, GIF, WEBP, MP4 y WEBM, hasta
  `max_subida_mb` (200 MB) por archivo; se comprueba el contenido real del
  archivo, no solo la extensión.
- **Apariencia:** nombre y subtítulo, **distribución** (eventos y noticias
  lado a lado en cualquier orden, uno encima del otro o solo uno), tamaño de
  cada parte, **modo oscuro o claro**, **temas de color** (Azul, Trigo, Verde,
  Alto contraste, cada uno en versión oscura y clara) o cada color a mano,
  **colores por sección** (fondo y color destacado propios para la cabecera,
  los eventos, las noticias y las guardias; el texto se ajusta solo para que
  se lea bien),
  y el **inicio de sesión, el panel de administración y las ventanas del
  programa** usan también los colores del tema guardado, tamaño de letra, qué se muestra (reloj, leyenda,
  títulos), **cuántos eventos** se muestran (5 de entrada, los más
  próximos), noticias en **lista o carrusel** (una grande, con vídeo), de
  dónde salen (centro, web o ambas) y tiempos. Con **vista previa en
  directo**; al guardar cambian todas las pantallas a la vez.
- **Usuarios:** crear y borrar usuarios, cambiar su tipo o contraseña, y tu
  propia contraseña.

Desde un móvil u ordenador, al pulsar una noticia se abre completa con todas
sus imágenes y vídeos (en las pantallas fijas no, para que no se queden abiertas).

## Usuarios

| Tipo | Puede |
|---|---|
| **Administrador** | Ver el kiosko y entrar en `/admin`: estado, forzar actualizaciones, recargar pantallas, gestionar usuarios y ver el registro |
| **Usuario normal** | Solo ver el kiosko |

**Primer arranque:** se crea el usuario `admin` con una contraseña aleatoria,
que aparece en la consola y en `PRIMER_ACCESO.txt`. Entra en `/admin`, cámbiala
en "Mi contraseña" y borra ese archivo.

También desde la consola:

```
python3 app/servidor.py --crear-usuario NOMBRE --admin   # administrador
python3 app/servidor.py --crear-usuario NOMBRE       # usuario normal
python3 app/servidor.py --cambiar-clave NOMBRE       # si se olvida una contraseña
```

**Pantallas fijas del centro.** Dos opciones:

1. Crea un usuario normal (p. ej. `pantalla1`), entra una vez en la pantalla
   marcando "Mantener la sesión iniciada" y ya no vuelve a pedirlo (30 días,
   que se renuevan solos mientras la pantalla esté encendida).
2. O pon la red del centro en `redes_pantalla` (p. ej. `["192.168.1.0/24"]`):
   desde esas IPs se ve el kiosko sin login. **El panel de administración
   siempre pide contraseña.**

### Seguridad incluida

- Contraseñas guardadas con PBKDF2-SHA256 (nadie puede leerlas, ni el administrador).
- Bloqueo de 15 minutos tras 5 intentos fallidos desde una IP.
- Cookies de sesión `HttpOnly` y `SameSite=Strict`, y protección contra CSRF.
- Solo se sirven las páginas del kiosko: el código, `config.json`,
  `usuarios.json` y `credenciales.env` nunca son accesibles desde la web.
- Cambiar o borrar un usuario cierra sus sesiones abiertas.
- El registro (en `/admin`) anota los inicios de sesión y los intentos fallidos.

## Acceso desde el exterior

**Imprescindible usar HTTPS**: sin él, las contraseñas viajan sin cifrar.
El servidor avisa en el registro si no lo tienes activado.

**Opción A: proxy con certificado gratuito (recomendada).** Necesitas un nombre
de dominio que apunte a la IP pública del centro (p. ej. `kiosko.miies.es`).
Con [Caddy](https://caddyserver.com), el archivo `Caddyfile` es solo:

```
kiosko.miies.es {
    reverse_proxy 127.0.0.1:8080
}
```

Caddy obtiene y renueva el certificado solo. En `config.json` pon
`"detras_de_proxy_https": true`. En el router abre los puertos 80 y 443 hacia
el servidor (no el 8080).

**Opción B: HTTPS en el propio servidor.** Si ya tienes certificado, indica
los archivos en `https_certificado` y `https_clave` (`.pem`) y abre en el
router el puerto configurado.

## Configuración (`config.json`)

| Clave | Qué es |
|---|---|
| `puerto` | Puerto web (8080) |
| `comando_descarga_jsp` / `descargar_jsp_cada_min` | Macro de descarga y cada cuánto se ejecuta (el intervalo se cambia desde Administración → Eventos) |
| `url_noticias` / `noticias_cada_min` / `max_noticias` | Web de noticias |
| `duracion_sesion_horas` | Duración de una sesión normal (12 h) |
| `recordar_sesion_dias` | Duración con "Mantener la sesión iniciada" (30 días) |
| `redes_pantalla` | Redes que ven el kiosko sin login (vacío = todas piden login) |
| `https_certificado` / `https_clave` | HTTPS directo (opción B) |
| `detras_de_proxy_https` | `true` si está detrás de Caddy/nginx (opción A) |
| `descarga` | Ajustes de la macro de Raíces (ver abajo) |

## Macro de descarga de Raíces (`descargar_jsp.py`)

**Instalación (una vez):**

```
pip install playwright
python3 -m playwright install chromium      # solo si el equipo no tiene Google Chrome
cp herramientas/credenciales.env.ejemplo datos_centro/credenciales.env    # pon RAICES_USUARIO y RAICES_CLAVE
chmod 600 credenciales.env
```

**Ajustarla a la web real** (los botones de Raíces pueden llamarse distinto):

1. `python3 descargar_jsp.py --grabar` abre Chrome con un grabador: haz el
   recorrido a mano y copia los selectores a `config.json` → `descarga` → `pasos`.
2. `python3 descargar_jsp.py --explorar` inicia sesión y lista todas las
   páginas `.jsp` que se cargan, para confirmar el `patron_url`.
3. `python3 descargar_jsp.py --visible` hace la descarga completa viendo el
   navegador. Cuando funcione, ya puede ir sola.

Si falla, deja una captura en `entrada/error_descarga.png`. Desde `/admin`
puedes lanzarla al momento con "Actualizar agenda ahora".

| Acción en `pasos` | Campos | Qué hace |
|---|---|---|
| `clic` | `selector` | Pulsa un botón o enlace (lo busca en todas las ventanas y marcos) |
| `seleccionar` | `selector`, `opcion` | Elige en una lista desplegable la opción que contiene ese texto |
| `escribir` | `selector`, `texto` | Escribe en un campo |
| `tecla` | `tecla` | Pulsa una tecla, p. ej. `"Enter"` o `"F5"` |
| `esperar` | `segundos` | Espera |
| `esperar_selector` | `selector` | Espera a que aparezca algo |
| `recargar` | `marco` *(opcional)* | Recarga un marco concreto o la página entera |

En cualquier paso, `selector` puede ser una lista de alternativas (se usa la
primera que aparezca) y `"opcional": true` hace que, si no aparece, se siga
adelante.

**Recorrido configurado para Raíces** (`config.json` → `descarga`):

1. Página de acceso → método *Usuario/Contraseña* → usuario y contraseña → *Acceder*.
2. *Selección de Perfil* → `perfil` (por defecto **Profesorado**) → *Entrar*.
3. Portada → enlace *Ver todos* del bloque **Agenda**.
4. Se captura el `Principal.jsp` de la *Agenda personal*.

**Código de verificación (2FA):** dentro de la red del centro Raíces no lo
pide. Fuera, lo pide tras la contraseña: la macro espera hasta
`esperar_codigo_min` (10) minutos a que alguien lo escriba en la ventana que
abre el programa de escritorio o en el aviso de Administración, y lo vuelve a
pedir si era incorrecto (hasta 3 veces).

**Sesión guardada:** la macro conserva la sesión de Raíces entre descargas
(perfil `navegador/` y `navegador_sesion.json` en la carpeta de datos, solo
legibles por el usuario), así que no hay que volver a entrar ni meter el
código cada vez: solo cuando Raíces la caduca. Al cerrar la sesión de Raíces
desde el programa, se borran.

## Archivos

```
trigotv/
├── TrigoTV.bat               ← Windows: ABRE TrigoTV (la primera vez instala Python y las librerías)
├── LEEME.md                  ← resumen
├── app/                      ← EL PROGRAMA
│   ├── kiosko_app.py         ← programa de escritorio (credenciales + icono en la bandeja)
│   ├── nucleo.py             ← credenciales, autoarranque y control del kiosko
│   ├── rutas.py              ← dónde se guardan los datos
│   ├── servidor.py           ← el servidor web (también se puede lanzar solo: python3 app/servidor.py)
│   ├── parte.py, huelgas.py, horario.py, guardias.py, puesta.py…   ← parte, huelgas, horarios, puesta en marcha
│   ├── perfiles.py, sonido.py   ← cada pantalla (diseño, pantalla de jefatura) y el sonido de guardias (/sonido.js)
│   ├── actualizar.py, version.py, crear_actualizacion.py            ← actualizaciones
│   ├── descargar_jsp.py, extraer_eventos.py, codigo2fa.py           ← agenda de Raíces
│   ├── *.html                ← kiosko, login, panel, tablets del parte y de huelga
│   ├── config.json           ← plantilla de ajustes
│   └── icono.png, icono.ico, iconos/
├── datos_centro/             ← LOS DATOS DEL CENTRO (se crea sola; no se comparte ni se sube a GitHub)
├── herramientas/             ← crear_actualizacion.bat, compilar_windows.bat, instalar_dependencias.bat, requisitos.txt,
│                               TrigoTV.spec, instalador_windows.iss, compilar_linux.sh, trigotv.service…
└── docs/                     ← este LEEME completo, COMPILAR.md, ESTRUCTURA.md y el manual
```

En `datos_centro/` se crean solos al arrancar: `usuarios.json`, `sesiones.json`, `config.json`,
`apariencia.json`, `noticias_centro.json`, `eventos_centro.json`, `guardias.json`, `franjas.json`, la carpeta `medios/` (imágenes y
vídeos subidos), `PRIMER_ACCESO.txt` y `pin_clave.bin` (clave para reconocer el PIN en la tablet de huelga: no la subas a
GitHub; si se pierde se rehace sola y los PIN siguen valiendo). Para una copia de seguridad, usa
Configuración › Copias (archivo `.ttv`). Más detalle en `ESTRUCTURA.md`.

## Sonido de guardias (voz y modo EXTREME)

En **Profesorado › Parte y avisos › 🔊 Sonido de guardias** se elige, para la tablet y para cada pantalla
que muestra el parte o las guardias (jefatura, sala de profesores), qué suena cuando un grupo sigue sin profesor
pasados los minutos de aviso:

- **Pitido** (con voz, una campanilla antes de hablar).
- **Voz**: «Atención. Segundo ESO B, en el aula B012, sigue sin profesor.»
- **EXTREME**: además dice el nombre de quien ha firmado la guardia de esa hora y no está con ningún grupo.
- **Repetir** cada 2, 3, 5 o 10 minutos mientras siga solo (o una vez). «▶ Escuchar aquí» y «📣 Probar allí».

Usa la voz en español del propio ordenador (sin internet). El hall nunca recibe sonido ni nombres: el servidor
solo manda la configuración de sonido a pantallas con guardias o parte.

La **pantalla de jefatura** también se personaliza (Pantallas del centro › 🎨 Editar la pantalla): título,
cabecera, dónde va «Faltan hoy», orden, «El resto del día», tamaño de letra, bandas de aviso y una cinta de texto.

## Todas las pantallas y tablets se personalizan

En **Configuración › Pantallas del centro** cada tarjeta tiene **🎨 Colores y aspecto**: tema, fondo claro u oscuro, color de
acento, tamaño de letra y título propios («como el resto del centro» si no se toca). Debajo, **📱 Tablets**: la tablet de
guardias y la de huelga tienen su título, tamaño de letra, un mensaje fijo arriba y sus colores (se guardan en
`datos_centro/tablets.json`).

## Publicar una actualización (ventana «Publicar TrigoTV»)

En el ordenador donde se hacen los cambios: doble clic en `herramientas\publicar.bat` (o en el acceso directo
«Publicar TrigoTV» del escritorio, que la propia ventana crea). La ventana:

1. Comprueba la clave de firma, Git, GitHub CLI con la sesión iniciada y si la última versión llegó a GitHub
   (si no, **Publicarla ahora** la sube con un clic).
2. Enseña qué archivos del programa cambian desde la última actualización.
3. Escribes qué cambia y pulsas **🚀 Publicar la actualización**: carpeta nueva en `actualizaciones\`, código a
   GitHub y `.ttu` en Releases. Al terminar dice qué ha ido bien y qué no (con «Ver detalles»).

## Actualizaciones automáticas (vienen activadas)

El servidor mira cada 6 horas las Releases de `ajmartostorres-hub/Trigo_Tv` (las publica `herramientas\publicar.bat`), descarga
la versión nueva, comprueba la firma y la instala sola a la hora elegida (22:00 por defecto; si estaba apagado, al encenderlo).
Hace copia antes y, si no arranca, vuelve a la anterior. Las pantallas y tablets se recargan solas al ver la versión nueva.
`publicar.bat` escribe `app/firma_oficial.py` con la clave **pública** de firma y el repositorio: así un servidor recién instalado
ya la conoce y no pide confirmar la primera. Se puede cambiar o desactivar en Configuración › Actualizar programa.

## Puesta en marcha

```
python3 app/servidor.py
```

Para que funcione siempre (Linux): copia la carpeta a `/opt/trigotv-servidor`, crea el
usuario `trigotv` y sigue las instrucciones de `herramientas/trigotv.service`.

En una pantalla fija del centro:

```
chromium --kiosk --noerrdialogs --disable-infobars http://IP-DEL-SERVIDOR:8080/
```
