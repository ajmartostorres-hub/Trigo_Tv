> 📕 **Manual completo en PDF (A4, por pantallas: jefatura, sala de profesores y hall):** [Manual_TrigoTV.pdf](Manual_TrigoTV.pdf)

<!-- portada -->
<p align="center">
  <img src="img/banner.svg" alt="TrigoTV · Parte de guardias · Manual paso a paso" width="100%">
</p>

<p align="center">
  <b>El parte de guardias, sin papel.</b><br>
  Los profesores firman en una tablet con su PIN, jefatura apunta las ausencias en el ordenador<br>
  y la pantalla de la sala muestra en todo momento quién está de guardia y qué grupos están sin profesor.<br>
  Los días de huelga, quien no la secunda lo firma en otra tablet y jefatura descarga el listado al acabar el día.
</p>

<p align="center"><img src="img/mapa_manual.svg" alt="El manual tiene cuatro partes: A Preparar, B Día a día, C En la tablet, D Huelgas" width="100%"></p>

| Si eres… | Lee | Tiempo |
|---|---|---|
| 🗂️ **Jefatura** y vas a dejarlo listo en septiembre | [Parte A · Preparar](#p-a) | 30 min, una vez |
| 🗂️ **Jefatura** en el día a día | [Parte B · Día a día](#p-b) | 2 min cada mañana |
| 👩‍🏫 **Profesor de guardia** | [Parte C · En la tablet](#p-c) (se puede imprimir aparte) | 3 min |
| ✊ **Jefatura** un día de huelga | [Parte D · Huelgas](#p-h) | 5 min ese día |
| 👩‍🏫 **Profesor** un día de huelga | [D3 · Firmar en la tablet de huelga](#p-h3) | 1 min |
| 💻 **Coordinador TIC** | [A6 · La tablet](#p-a6) y [Problemas frecuentes](#p-d) | — |
<!-- /portada -->

<a id="p-intro"></a>

## 🧭 Antes de empezar

### Cómo leer este manual

- Cada paso empieza con **para qué sirve** y **dónde está** (el área y el apartado, por ejemplo **Profesorado › Cuadrante**).
- En las capturas, los **números rojos** ①②③ son los mismos que los pasos del texto: el ① de la imagen es el paso ① que hay que hacer.
- Cada paso termina con un recuadro verde **«Comprueba que ha ido bien»**.

> [!NOTE]
> El manual parte de que **TrigoTV ya está instalado y arrancado** en el ordenador del centro y de que **Raíces ya está configurado**. Las capturas usan datos de prueba.

### Las dos direcciones que vas a usar

| Para qué | En el ordenador de TrigoTV | Desde otro equipo o la tablet |
|---|---|---|
| 🛠️ **Administración** (jefatura) | `http://localhost:8080/admin` | `http://IP-DEL-ORDENADOR:8080/admin` |
| 📱 **Parte de la tablet** (profesores) | `http://localhost:8080/parte` | `http://IP-DEL-ORDENADOR:8080/parte` |
| ✊ **Tablet de huelga** (solo días de huelga) | `http://localhost:8080/huelga` | `http://IP-DEL-ORDENADOR:8080/huelga` |

> [!TIP]
> **La IP del ordenador:** en el ordenador de TrigoTV abre `cmd`, escribe `ipconfig` y copia la **Dirección IPv4** (por ejemplo `10.229.140.141`). Pide al coordinador TIC que la reserve para que no cambie.

### Cinco palabras que salen todo el rato

| Palabra | Qué es |
|---|---|
| **Franja** | Cada hora del horario: 1ª, 2ª, 3ª, Recreo… con su hora de inicio y de fin. |
| **Cuadrante** | La tabla semanal fija de quién tiene guardia cada franja de cada día. Se carga una vez. |
| **Parte del día** | Las guardias de hoy, que TrigoTV saca solo del cuadrante, más las ausencias y las firmas de hoy. |
| **Grupo sin profesor** | Un grupo cuyo profesor falta esa hora. Alguien de guardia tiene que ir con «Voy yo». |
| **Le tocaban** | La parte justa de grupos de cada profesor: en cada hora, los grupos sin profesor ÷ los profesores de guardia presentes. Con ella se calculan las caritas. |

<p align="center"><img src="img/dia_con_el_parte.svg" alt="Un día con el parte: 08:00 jefatura apunta ausencias, 08:05 se abre la firma, 08:15 firman y van a los grupos, 08:20 aviso si un grupo sigue solo" width="88%"></p>

---

<a id="p-a"></a>

# 🔵 Parte A · Preparar TrigoTV

**Quién:** jefatura de estudios. **Cuándo:** una sola vez, al empezar el curso (por ejemplo, el 15 de septiembre). **Cuánto:** unos 30 minutos.

<a id="p-a1"></a>

## A1 · Entrar en la administración

> **Para qué sirve:** todo lo de jefatura se hace en el panel de administración.
> **Dónde:** `http://localhost:8080/admin` en el ordenador de TrigoTV.

<table><tr><td width="55%" valign="top">

① Escribe tu **usuario de TrigoTV** (no el de Raíces).

② Escribe tu **contraseña**.

③ Si es tu ordenador, marca **Mantener la sesión iniciada**.

④ Pulsa **Entrar**.

La primera vez, el usuario y la contraseña de administrador están en el archivo **`PRIMER_ACCESO.txt`** de la carpeta de TrigoTV. Después cámbiala en **Configuración › Usuarios → Mi contraseña** y borra ese archivo.

</td><td width="45%" valign="top"><img src="img/m01_login.png" alt="Inicio de sesión con los pasos numerados" width="100%"></td></tr></table>

Ya dentro, el panel está dividido en **tres áreas**, cada una con su color, más una página de inicio. Al pulsar un área, debajo aparecen sus apartados.

<p align="center"><img src="img/m02_pestanas.png" alt="Las tres áreas del panel y sus apartados" width="100%"></p>

| | Área | Qué hay dentro |
|:-:|---|---|
| ① | 🏠 **Inicio** | Resumen de hoy: ausencias, firmas, grupos sin profesor, noticias y estado. Con botones directos a lo más usado. |
| ② | 👩‍🏫 **Profesorado** (verde) | **🚀 Puesta en marcha** · **Hoy** (ausencias y parte del día) · **Cuadrante** · **Profesores y PIN** · **Horario** · **Huelgas** · **Informes** · Guardias desde archivo |
| ③ | 📣 **Anuncios** (naranja) | **Noticias** del centro · **Eventos** |
| ④ | ⚙️ **Configuración** (gris) | Estado · Pantallas · Aspecto · **Horario del centro** · **Parte y avisos** · Tiempo · Fotovoltaica · **Usuarios** · **Copias y curso nuevo** |
| ⑤ | | Los **apartados** del área elegida. El que está en color es en el que estás. |

> [!IMPORTANT]
> **Lo primero es la puesta en marcha del curso** ([A2](#p-a2) a [A5](#p-a5)). Hasta que no se confirman los cuatro pasos, el panel **solo abre la puesta en marcha**: no salen las áreas ni los apartados, y arriba pone *«Primero, la puesta en marcha del curso»*. Lo único que se puede abrir aparte es **💾 Copias de seguridad**, por si hay que cargar una copia o empezar un curso nuevo. Al confirmar el cuarto paso se abre todo el panel.

Al entrar se abre **Inicio**: tres tarjetas con lo más importante de hoy (ausencias, firmas, grupos sin profesor, noticias, estado de Raíces y de las pantallas) y botones directos a lo que más se usa, como **Apuntar una ausencia** o **+ Nueva noticia**.

<p align="center"><img src="img/m00_inicio.png" alt="Página de inicio del panel" width="100%"></p>

> [!TIP]
> **Comprueba que ha ido bien:** arriba a la derecha aparece tu nombre de usuario y el botón **Salir**.

---

<a id="p-a2"></a>

## A2 · Puesta en marcha, paso 1: las sesiones del centro

> **Para qué sirve:** los pasos A2, A3, A4 y A5 son la **puesta en marcha** del curso, y van **en orden**: 1) las sesiones del centro, 2) el profesorado, 3) el horario de cada profesor y 4) el cuadrante de guardias semanales. Es **lo primero que se hace**: hasta terminarla, el resto del panel está cerrado. Cada paso se **confirma** y hasta entonces el siguiente está cerrado con 🔒, porque cada uno se apoya en el anterior: el horario y el cuadrante se leen con las sesiones del paso 1 y con los nombres del paso 2.
> **Dónde:** **Profesorado › 🚀 Puesta en marcha** (es el primer apartado).

<p align="center"><img src="img/m36_puesta_pasos.png" alt="Puesta en marcha: los cuatro pasos y las sesiones del centro" width="100%"></p>

① Arriba están los **cuatro pasos**. Cada uno dice cómo está: **Por confirmar**, **✓ Confirmado**, **⚠ Ha cambiado** (hay que volver a confirmarlo) o **🔒 Espera al paso anterior**. Pulsa uno para abrirlo.

**Lo más seguro:** pulsa ★ **📄 Sacar las sesiones del PDF** y elige el PDF de horarios de Peñalara (el mismo del paso 3). TrigoTV lee las horas de todas las páginas, de mañana y de tarde, y rellena la tabla: las que empiezan a las 15:00 o después quedan como turno de tarde (`1ª T`, `Recreo T`…). Revísala (⑤) y confirma (⑥). Así el horario del paso 3 encaja seguro. Si prefieres hacerlo a mano:

② Elige los **turnos** del centro: **Solo mañana**, **Solo tarde (vespertino)** o **Mañana y tarde**.

③ Si quieres, **genera las sesiones de golpe**: para cada turno, a qué hora empieza, cuántos minutos dura cada sesión, cuántas sesiones hay y después de qué sesión va el recreo (si hay dos recreos, sepáralos con coma: `2,4`). Pulsa **Generar**.

④ La barra dibuja el día: en verde las de mañana, en azul las de tarde y a rayas los recreos. Así se ve enseguida si falta una o si hay un hueco raro.

⑤ Revisa la tabla y corrige lo que haga falta: **nombre**, **turno**, **tipo** (clase o recreo), **inicio** y **fin**. Con **+ Añadir sesión** se añade una y con **×** se quita.

⑥ Pulsa **Guardar y confirmar las sesiones**. Sale un resumen (cuántas de mañana, de tarde y recreos) para que lo compruebes.

> [!IMPORTANT]
> **Con turno de tarde, cada sesión tiene que tener su propio nombre.** Al generarlas, las de tarde se llaman `1ª T`, `2ª T`, `Recreo T`… Si dos sesiones se llaman igual o **se pisan** (una empieza antes de que acabe la otra), salen **en rojo** y no se puede guardar: la tablet y las pantallas tienen que saber sin dudas qué hora es en cada momento.

> [!TIP]
> **Comprueba que ha ido bien:** el paso 1 pone **✓ Confirmado**, con tu usuario y la fecha, y se abre el paso 2. Apúntate los nombres (`1ª`, `Recreo`, `1ª T`…): los usarás en el cuadrante ([A5](#p-a5)).
>
> Las sesiones también se pueden cambiar en **Configuración › Horario del centro**. Si cambian después de confirmarlas, el paso 1 vuelve a pedir confirmación y, si ya había horario y cuadrante, también los pasos 3 y 4.

---

<a id="p-a3"></a>

## A3 · Puesta en marcha, paso 2: los profesores con su PIN

> **Para qué sirve:** cada profesor firma en la tablet con su nombre y un **PIN secreto de 4 a 8 letras o cifras** (por ejemplo `4821`, o un código con letras como `017A`; da igual mayúsculas o minúsculas).
> **Dónde:** **Profesorado › 🚀 Puesta en marcha**, paso 2 (es lo mismo que **Profesorado › Profesores y PIN**). Se abre al confirmar el paso 1.

### Prepara el archivo

Una hoja de Excel o un CSV con **una fila por profesor** y estas columnas:

| Nombre | Apellidos | Codigo | PIN |
|---|---|---|---|
| Laura | González Pérez | PROF004 | 8642 |
| Daniel | Rodríguez Martín | PROF005 | 3518 |

`Nombre` y `Apellidos` son obligatorias. `Codigo` y `PIN` son muy recomendables. 📎 Ejemplo: [`ejemplos/profesores_ejemplo.csv`](ejemplos/profesores_ejemplo.csv)

### Súbelo

<p align="center"><img src="img/m04_profesores.png" alt="Profesores y PIN con los pasos numerados" width="90%"></p>

① **Arrastra el archivo** al recuadro «Arrastra aquí la lista de profesores» (o púlsalo y elígelo). Saldrá algo como *«15 profesores nuevos · PIN puesto a 15 desde el archivo»*.

② En la tabla, la columna **PIN** tiene que decir **sí** en todos. Quien tenga **falta** no podrá firmar.

❗ **No pulses «Generar PIN nuevos a todos»** salvo que quieras cambiar todos los PIN: los del archivo dejarían de valer.

> [!IMPORTANT]
> **Cada profesor tiene que tener un PIN distinto.** En la tablet de huelga se entra **solo con el PIN**, sin buscar el nombre, así que el PIN es lo que dice quién es.
> - Los PIN que genera TrigoTV nunca se repiten, y si pones a mano un PIN que ya tiene otro, no te deja.
> - Si en tu archivo hay dos profesores con el mismo PIN, al subirlo sale un aviso, y en el comprobador aparece **«⚠ Hay profesores con el mismo PIN»** con sus nombres. Dale a uno de ellos un PIN nuevo con **Editar**.

> [!TIP]
> **Comprueba que ha ido bien:** prueba el PIN de un profesor en el comprobador, justo debajo:
>
> ① busca al profesor · ② escribe su PIN · ③ pulsa **Comprobar** → debe decir *«✓ El PIN es el de…»*.
> ④ muestra los últimos intentos fallidos de la tablet · ⑤ **Quitar bloqueos** desbloquea a quien haya fallado 5 veces.
>
> <img src="img/m05_comprobar_pin.png" alt="Comprobador de PIN" width="100%">

> [!CAUTION]
> El archivo tiene los PIN a la vista. TrigoTV los guarda **cifrados** y no guarda el archivo: después de subirlo, guárdalo bajo llave o bórralo. **Nunca lo subas a GitHub.**

### Firmar con el código (opcional)

Si preferís que cada profesor firme con **su código** (`0173`, `017A`, `225H`…) en lugar de un PIN secreto, pulsa **🔤 Usar el código de cada uno como clave**. La clave admite letras y cifras (de 4 a 8, sin distinguir mayúsculas) y la tablet tiene el botón **ABC** para escribir letras. Si a alguien no se le puede poner (su código es muy corto o ya es la clave de otro), sale en una lista debajo.

> [!WARNING]
> Los códigos salen en el PDF de horarios y en las listas del centro: **cualquiera que conozca el código de un compañero podría firmar por él**. Con un PIN secreto eso no pasa. Decidid en el centro qué preferís.

### Sustitutos

Cuando un profesor está de baja y llega quien le sustituye, pulsa **Sustituto** en su fila (o abre **🔁 Poner un sustituto**):

1. **Profesor al que se sustituye** (ya sale si pulsaste el botón de su fila), **desde** y, si se sabe, **hasta**.
2. **Sustituto nuevo:** su nombre, su código si lo tiene y **su propia clave**. O **Ya está en la lista**, si ya estaba dado de alta.
3. Pulsa **Poner sustituto**.

Mientras dura la sustitución:

| | Qué pasa |
|---|---|
| **Guardias** | El sustituto sale de guardia donde la tenía el titular (con 📚 si era de biblioteca) y **firma con su propia clave** |
| **Horario** | El sustituto tiene el horario del titular: si falta, sus grupos y aulas se rellenan solos ([B1](#p-b1)) |
| **Huelgas** | Cuenta el sustituto, con el horario del titular. El titular sale como «No está en el centro: le sustituye…» |
| **En la lista** | El titular lleva la etiqueta «de baja · le sustituye…» y el sustituto «🔁 sustituye a…» con las fechas |

Cuando vuelve el titular, pulsa **Terminar sustitución** en la fila del sustituto: termina **ayer** y desde hoy el titular recupera su horario y sus guardias. Los días pasados se quedan como fueron. Poner o quitar sustitutos **no** obliga a reconfirmar la puesta en marcha.


**Para terminar el paso 2**, pulsa **Confirmar el profesorado**. Si alguien no tiene PIN, te lo dice con sus nombres: puedes darles uno con **Generar PIN a quien no tenga** o confirmar igualmente (esos no podrán firmar en la tablet). Si más adelante se añade o se quita un profesor, el paso 2 vuelve a pedir confirmación.

---

<a id="p-a4"></a>

## A4 · Puesta en marcha, paso 3: el horario de cada profesor

> **Para qué sirve:** que TrigoTV sepa qué grupo y qué aula tiene cada profesor cada hora. Con el horario, **al apuntar una ausencia se rellenan solos sus grupos** ([B1](#p-b1)) y, **los días de huelga, quien no firma sale ausente en el parte hora a hora** ([D4](#p-h4)).
> **Dónde:** **Profesorado › 🚀 Puesta en marcha**, paso 3 (es lo mismo que **Profesorado › 🕒 Horario**). Se abre al confirmar los pasos 1 y 2: hasta entonces TrigoTV **no deja subir el PDF**, porque lo lee con esas sesiones y esos nombres.

### Prepara el archivo

El PDF **«Horario semanal: Profesores»** de **Peñalara GHC**, con todo el claustro, tal cual sale del programa:

- **una página por plaza**, con la cabecera `código-turno-Nombre Apellidos - Departamento-Cuerpo` (por ejemplo `0173-D-Ana García López - Educación Física-…`);
- los días en columnas (Lunes…Viernes) y las horas a la izquierda («8:15 9:10»), **de mañana y de tarde**;
- en cada casilla, la **materia**, el **grupo** (`1AFDM02`, `2ELEB01-A`…) y el **aula** (`Aula B103`, `C201`, `D301_Pintura`…). Las casillas de varias horas (una clase doble o triple) cuentan en todas sus horas.

TrigoTV reconoce a cada profesor por el **código** del principio de la cabecera (si la lista del paso 2 lleva la columna `Codigo` con esos códigos) o, si no, por su **nombre**.

> [!NOTE]
> **Plazas compartidas.** Si en la cabecera van dos nombres separados por «/» (`1115-V-Pedro Sánchez Ruiz/ Marta Gil Soto - …`), el horario se pone **a las dos personas**. Las dos tienen que estar en la lista del paso 2; si falta una, se avisa.

> [!IMPORTANT]
> **Mañana y tarde.** Cada fila del PDF se une a la sesión del paso 1 que tiene **las mismas horas**. Si en el PDF hay horas que no son ninguna sesión (por ejemplo, las de la tarde, si en el paso 1 solo pusiste la mañana), sale el aviso **«⚠ Estas horas del PDF no coinciden con ninguna sesión del centro»** con esas horas, y el paso 3 **no se puede confirmar**. Lo más fácil es sacar las sesiones del mismo PDF en el paso 1 ([A2](#p-a2)).

> [!WARNING]
> Tiene que ser el PDF **que genera Peñalara** (con texto), no una foto o un escaneo, ni un horario de otro programa.

### Súbelo y revísalo

<p align="center"><img src="img/m27_horario_subir.png" alt="Subir el PDF del horario y revisar lo leído" width="90%"></p>

① **Arrastra el PDF** al recuadro (o púlsalo y elígelo). Tarda unos segundos.

② **Revisa los números:** cuántos profesores ha encontrado de los que hay en la lista y cuántas clases ha leído.

③ **Revisa los avisos:**
- **Sin horario en el PDF:** profesores de la lista cuyo nombre no aparece en ninguna página. Comprueba que el nombre de la lista y el del PDF son el mismo.
- **Páginas sin reconocer:** páginas en las que no hay ningún profesor de la lista (una portada, un profesor que ya no está…).

④ Si está bien, pulsa **Guardar el horario**. Hasta entonces no se guarda nada. Si no, pulsa **Descartar**, corrige y vuelve a subirlo.

<p align="center"><img src="img/m28_horario_profesor.png" alt="Horario leído de un profesor" width="90%"></p>

Debajo puedes ver lo que ha leído de cada profesor: ① elígelo en la lista · ② cada casilla con su **grupo**, **aula** y materia · ③ sus **guardias**, en otro color. Mira dos o tres profesores antes de guardar.

> [!TIP]
> **Comprueba que ha ido bien:** arriba pone **«✓ Horario guardado: N profesores»**. Si a mitad de curso cambian los horarios, sube el PDF nuevo: sustituye al anterior.


### Confirma el paso 3: las ausencias

<p align="center"><img src="img/m37_puesta_horario.png" alt="Paso 3: para qué sirve el horario y confirmarlo" width="100%"></p>

① El recuadro rojo **🚫 Para qué sirve el horario: las ausencias** recuerda lo importante: con el horario, al apuntar que alguien falta, sus grupos y aulas se rellenan solos ([B1](#p-b1)).

② Si a algún profesor de la lista **no se le ha encontrado horario**, sale aquí con su nombre: a ese no se le podrán rellenar solas las ausencias (se pueden apuntar igual, escribiendo el grupo a mano). Suele ser que su nombre no es igual en la lista y en el PDF.

③ Pulsa **Confirmar el horario**. Se abre el paso 4, el cuadrante de guardias ([A5](#p-a5)).

> [!NOTE]
> Si cambian las sesiones después de guardar el horario, el paso 3 avisa de cuántas horas del horario han quedado en sesiones que ya no existen y **no deja confirmarlo** hasta que vuelvas a subir el PDF.

---

<a id="p-a5"></a>

## A5 · Puesta en marcha, paso 4: el cuadrante de guardias ★

> **Para qué sirve:** es el paso más importante. **No hay que crear las guardias cada día:** cargas una vez el cuadrante semanal (CSV o Excel) y TrigoTV prepara solo, cada mañana, el parte del día copiando la columna que toca.
> **Dónde:** **Profesorado › 🚀 Puesta en marcha**, paso 4 (es lo mismo que **Profesorado › Cuadrante**). Se abre al confirmar el paso 3.

Arriba del cuadrante salen **dos formas de hacerlo**; elige una:

### A · Propuesta desde el horario (paso 3)

TrigoTV mira las casillas **GUARDIA** del horario de cada profesor y te **propone** el cuadrante: cada uno en su día y su hora, de mañana y de tarde (también los de plaza compartida).

① Marca **qué guardias cuentan para el parte**, es decir, las de los profesores que cubren grupos sin profesor. Salen como las escribe Peñalara, con cuántas hay a la semana: **SEC-FP - Guardias**, **Biblioteca -B-** y **Guardias de recreo**.

② Pulsa **Hacer la propuesta**. La tabla se rellena con un **borde naranja de puntos** y arriba pone *«Propuesta sacada del horario: N guardias… Todavía no está guardada»*.

③ Revísala: en cada casilla puedes quitar a alguien con **×** o añadirlo escribiendo su nombre.

Las guardias de **biblioteca** salen en **morado** con 📚; las de aula, normales. Si alguna está mal, pulsa el **📚** de ese nombre para cambiarla de aula a biblioteca o al revés.

④ Pulsa **✓ Aceptar la propuesta** (arriba o abajo de la tabla) y queda guardada; sustituye al cuadrante que hubiera. Con **Descartar** se vuelve a lo que había, sin cambiar nada.

> [!NOTE]
> **Biblioteca o aula.** TrigoTV distingue las dos y lo enseña con la etiqueta **📚 Biblioteca** en el parte de Profesorado › Hoy, en la tablet, en la pantalla de la sala de profesores y en la hoja impresa. Por lo demás funcionan igual: quien está de guardia de biblioteca puede cubrir grupos sin profesor («Voy yo» y reparto automático) y cuenta igual para la carita y la cuota.

### B · Subir un CSV o Excel

<p align="center"><img src="img/flujo_cuadrante.svg" alt="Del cuadrante semanal al parte de cada día" width="92%"></p>

### Prepara el archivo: elige UNO de estos dos formatos

<table>
<tr><th width="50%">Formato tabla (el más cómodo en Excel)</th><th width="50%">Formato lista</th></tr>
<tr valign="top"><td>

Una **fila por hora** y una **columna por día**. Varios profesores en una casilla, separados con `;`.

| Hora | Lunes | Martes |
|---|---|---|
| 1ª | Ana Ejemplo Uno; Luis Ejemplo Dos | Marta Ejemplo Tres |
| 2ª | Marta Ejemplo Tres | |
| Recreo | | Ana Ejemplo Uno |

📎 [`ejemplos/cuadrante_tabla_ejemplo.csv`](ejemplos/cuadrante_tabla_ejemplo.csv)

</td><td>

Una **fila por guardia** con las columnas `Dia`, `Hora` y el profesor (`Nombre` + `Apellidos`, o `Profesor`, o `Codigo`).

| Dia | Hora | Nombre | Apellidos |
|---|---|---|---|
| Lunes | 1ª | Ana | Ejemplo Uno |
| Lunes | 1ª | Luis | Ejemplo Dos |
| Martes | Recreo | Ana | Ejemplo Uno |

📎 [`ejemplos/cuadrante_lista_ejemplo.csv`](ejemplos/cuadrante_lista_ejemplo.csv)

</td></tr>
</table>

> [!WARNING]
> **Guardias de biblioteca:** pon `(Biblioteca)` detrás del nombre, por ejemplo `Ana Ejemplo Uno (Biblioteca)`. La plantilla que se descarga ya lo trae así.
>
> **Que no falte la columna Hora.** Sin ella, TrigoTV pone a cada profesor de guardia **todas las horas** de su día (y te avisa al cargarlo).
> Las horas, con los mismos nombres del paso A2 (`1ª`, `Recreo`…). Los nombres de profesor, como en el paso A3 (da igual mayúsculas y tildes).

### Súbelo y revísalo

<p align="center"><img src="img/m06_cuadrante.png" alt="Cuadrante semanal con los pasos numerados" width="90%"></p>

① ¿Sin archivo todavía? Pulsa **Descargar plantilla con las horas del centro**: trae ya las filas 1ª, 2ª, Recreo… y solo hay que rellenar las casillas en Excel.

② **Arrastra el archivo** al recuadro «Arrastra aquí el cuadrante». Saldrá *«Cuadrante cargado: N guardias»*. Cargar un cuadrante **sustituye** al anterior.

③ Revisa la tabla: una fila por hora, una columna por día y los nombres en cada casilla. Un nombre **en rojo** no está en la lista del paso A3: corrígelo y vuelve a subirlo. También puedes escribir un nombre en una casilla o quitarlo con **×**.

④ Si has cambiado algo a mano, pulsa **Guardar cuadrante**.

<a id="p-a5-confirmar"></a>

### Confirma el paso 4

<p align="center"><img src="img/m38_puesta_cuadrante.png" alt="Paso 4: confirmar el cuadrante y puesta en marcha terminada" width="100%"></p>

① Encima del cuadrante salen los **avisos**: horas de clase **sin nadie de guardia** (si en vuestro centro es así, se puede confirmar igualmente), profesores del cuadrante que **no están en la lista** (en rojo) u horas en sesiones que **ya no existen**. Con estos dos últimos no deja confirmar hasta corregirlos.

② Abajo sale el resumen (cuántas guardias hay a la semana y cuántos profesores tienen guardia). Pulsa **Confirmar el cuadrante**.

③ Con los cuatro pasos confirmados sale arriba **✅ Puesta en marcha terminada**, con el botón **🚫 Apuntar una ausencia**: desde ahora, lo del día a día son las ausencias ([Parte B](#p-b)).

> [!TIP]
> **Comprueba que ha ido bien:** los cuatro pasos ponen **✓ Confirmado**, vuelven a salir las áreas del panel (Inicio, Profesorado, Anuncios, Configuración) y en la tablet (`/parte`) salen hoy los profesores de guardia de cada hora.
>
> Si más adelante cambia algo (por ejemplo, llega un profesor nuevo), ese paso pone **⚠ Ha cambiado** y hay que volver a confirmarlo, pero **el panel no se cierra**: las ausencias del día no pueden esperar. Solo se vuelve a cerrar todo al **empezar un curso nuevo** ([A8](#p-a8)).

**¿Y si un día cambia algo?**

| Situación | Qué hacer |
|---|---|
| Cambia el cuadrante para el resto del curso | Edítalo aquí. Cambian hoy y los días siguientes; los días pasados se quedan como estaban. |
| Un cambio **solo para hoy** (permuta, salida) | En el parte del día, **Cambiar** en esa hora (paso B2). |
| Alguien sustituye a un compañero | Firma en la tablet con **«No estoy en la lista»** (paso C3). |

---

<a id="p-a6"></a>

## A6 · Preparar la tablet de la sala

> **Para qué sirve:** en la tablet firman los profesores. No hay que instalar nada: es una página web.
> **Dónde:** **Profesorado › Hoy**, botón **📱 Preparar la tablet de guardias**.

### Lo más fácil: con el código QR

1. Conecta la tablet a la **red del centro**.
2. En el panel, pulsa **📱 Preparar la tablet de guardias**. Sale un **código QR**.
3. Abre la **cámara de la tablet** y apunta al código. Se abre sola la página del parte **con la sesión ya iniciada**: no hay que escribir usuario, contraseña ni dirección, ni ahora ni después.
4. Para abrirla con un toque: en el navegador, **⋮ → Añadir a pantalla de inicio**.

El código sirve **una sola vez** y durante **15 minutos**. Para otra tablet, pulsa **Otro código**. Si se pierde o se cambia una tablet, **Desconectar las tablets de este tipo** cierra la sesión de todas las preparadas así (luego se vuelven a preparar con un código nuevo).

### Si prefieres hacerlo a mano

Crea un usuario `tablet` en **Configuración › Usuarios** (tipo **Usuario normal**), entra en la tablet en `http://IP-DEL-ORDENADOR:8080/parte` e inicia sesión con **Mantener la sesión iniciada**. Tras entrar, vuelve sola a la página del parte.

<p align="center"><img src="img/m12_usuarios.png" alt="Crear el usuario tablet" width="70%"></p>

> [!WARNING]
> **¿La tablet no carga la página (y en el ordenador sí)?** Es el cortafuegos de Windows. En el ordenador de TrigoTV abre **cmd como administrador** y pega:
>
> ```
> netsh advfirewall firewall add rule name="TrigoTV" dir=in action=allow protocol=TCP localport=8080
> ```
>
> Si aún no carga, la wifi de la tablet es otra red: habla con el coordinador TIC.

> [!TIP]
> **Comprueba que ha ido bien:** la tablet muestra la hora actual marcada como **AHORA** y los profesores de guardia de esa hora.

---

<a id="p-a7"></a>

## A7 · Avisos y ajustes del curso

> **Para qué sirve:** decidir cuándo se avisa de un grupo sin profesor, a quién le llega el aviso y el informe mensual, y si se ven las caritas.
> **Dónde:** **Configuración › Parte y avisos**.

<p align="center"><img src="img/m11_avisos.png" alt="Avisos e informe mensual con los pasos numerados" width="90%"></p>

① **Avisar a los … minutos** de empezar la hora (5 por defecto). Debajo: pitido en la tablet y si avisar a jefatura.

② **Correo:** servidor SMTP, puerto, usuario, contraseña, remitente y destinatarios. Con EducaMadrid o Gmail usa una **contraseña de aplicación**.

③ **Telegram** (opcional): crea un bot con **@BotFather**, añádelo al grupo de jefatura y pega el token y el número del chat.

④ Marca **Enviar el informe del mes anterior automáticamente** (por defecto, el día 1 a las 08:00).

⑤ Pulsa **Guardar** y después **Enviar un mensaje de prueba**.

> [!TIP]
> **Comprueba que ha ido bien:** te llega el mensaje de prueba. Si no, abre **Últimos envíos**: ahí sale el error exacto.

<p align="center"><img src="img/m09_curso.png" alt="Ajustes del parte de guardias" width="90%"></p>

Debajo, en **Ajustes del parte de guardias**: ① la **fecha de inicio** desde la que se cuenta todo · ② si se ven las **caritas** en la tablet y en las pantallas · ③ **Firmar a cualquier hora (pruebas)**, para probar por la tarde. **Desmárcalo antes de usarlo de verdad.**

> [!NOTE]
> La contraseña del correo y el token de Telegram se guardan en el almacén de claves de Windows, nunca en `config.json`. La pantalla de la sala la ve todo el claustro: decidid entre todos si queréis que salgan las caritas allí.

---

<a id="p-a8"></a>

## A8 · Copias de seguridad, curso nuevo y actualizaciones

> **Para qué sirve:** no perder nunca los datos (si se estropea el ordenador, se recupera todo con un archivo), pasar TrigoTV a otro ordenador, y empezar cada curso desde cero.
> **Dónde:** **Configuración › 💾 Copias y curso nuevo**.

### Descargar una copia

<p align="center"><img src="img/m33_copia_descargar.png" alt="Descargar la copia de seguridad" width="90%"></p>

① **Descargar copia (.ttv):** un solo archivo con todo (usuarios, configuración, pantallas, profesores y PIN cifrados, cuadrante, horario, partes, huelga, noticias, eventos, informes e imágenes). ② La versión **sin imágenes ni vídeos** ocupa mucho menos.

Guárdala **fuera de este ordenador** (un USB, la nube del centro). La copia **no lleva** la contraseña de Raíces, la del correo de avisos ni el token de Telegram: si la cargas en otro ordenador, vuelve a ponerlas.

> [!TIP]
> TrigoTV hace además **una copia automática cada día** (guarda las últimas 14) y otra **antes de cargar una copia o de empezar un curso**. Están en **Copias automáticas**, en este mismo apartado, y se pueden descargar. Aun así, **descarga tú una copia cada semana y guárdala fuera**: si se estropea el disco, las automáticas se pierden con él.

### Cargar una copia

<p align="center"><img src="img/m34_copia_cargar.png" alt="Cargar una copia .ttv" width="90%"></p>

② **Arrastra el archivo .ttv** al recuadro. TrigoTV lo comprueba: si no es una copia de TrigoTV, está dañada o no tiene ningún administrador, la rechaza. Después te enseña **de qué fecha es y qué trae** (profesores, días de parte, usuarios…). ③ Si es la buena, pulsa **Cargar esta copia**.

Sustituye **todos** los datos actuales por los de la copia, sin tener que reiniciar. Antes se guarda una copia de lo que había, por si hay que volver atrás.

### Empezar un curso nuevo

<p align="center"><img src="img/m35_curso_nuevo.png" alt="Empezar un curso nuevo" width="90%"></p>

En septiembre, antes de la puesta en marcha del nuevo curso ([A2](#p-a2)):

1. **Descarga una copia** del curso que termina y guárdala.
2. ① Marca si quieres borrar también las **noticias y eventos propios**.
3. ② Escribe **Alzheimer** en la casilla (da igual mayúsculas o minúsculas).
4. ③ Pulsa **Empezar un curso nuevo**.

| Se borra | Se queda |
|---|---|
| Profesores y PIN · cuadrante de guardias · horario del profesorado · todos los partes (y con ellos las caritas y estadísticas) · huelga · informes | Usuarios · configuración · pantallas · horario del centro (franjas) · apariencia · avisos (y, si no lo marcas, noticias y eventos) |

> [!TIP]
> **Comprueba que ha ido bien:** en **Copias automáticas** aparece *«Antes del curso nuevo»* y el panel te lleva solo a la **puesta en marcha**, con el resto cerrado hasta que confirmes los cuatro pasos ([A2](#p-a2)).

### Actualizar el programa (sin reinstalar)

Cuando se cambia TrigoTV en el ordenador donde se programa, no hace falta llevar carpetas ni volver a instalar:

1. En ese ordenador, en la carpeta del programa, ejecuta **`herramientas\crear_actualizacion.bat`** (o `python app\crear_actualizacion.py --notas "qué cambia"`). Crea una carpeta nueva en `actualizaciones\` (con la fecha y lo que cambia en el nombre) con el archivo `TrigoTV-actualizacion-AAAA.MM.DD.HHMM.ttu` y `CAMBIOS.txt`, y dice su **firma** (por ejemplo `1568 21DD 04B1 8085`).
2. En TrigoTV, **Configuración › ⬆️ Actualizar programa**, arrastra ese archivo. Se comprueba y sale la versión, qué cambia y la firma.
3. Pulsa **Instalar y reiniciar**. Se hace una copia de seguridad, TrigoTV se reinicia solo y la página se recarga sola en unos segundos. Las pantallas y las tablets se reconectan solas.

> [!IMPORTANT]
> **La firma.** La primera actualización que instales fija la firma de tu ordenador: desde entonces, TrigoTV **solo acepta paquetes firmados con esa misma clave**, aunque alguien entre como administrador. La clave privada está en tu ordenador, en la carpeta `.trigotv_firma` de tu usuario: **haz una copia en un pendrive** y no la subas nunca a GitHub. Si la pierdes, en el ordenador de TrigoTV hay que borrar a mano `programa\clave_publica.txt` de la carpeta de datos.

#### Que se instale sola desde GitHub

Si el ordenador de TrigoTV tiene salida a internet, no hace falta subir nada:

1. Crea el paquete y publícalo a la vez: `herramientas\crear_actualizacion.bat "qué cambia" usuario/repositorio` (necesita el programa **gh** de GitHub). O súbelo a mano en GitHub › tu repositorio › **Releases**.
2. En **Configuración › ⬆️ Actualizar programa › Actualizaciones automáticas desde GitHub**: enciende el interruptor, pon el **repositorio** (`usuario/repositorio`), el **token** solo si es privado, y elige **instalarla sola a una hora** (por ejemplo las 22:00) o **solo avisar**. Pulsa **Guardar** y **🔎 Buscar ahora** para comprobar que llega.
3. TrigoTV mira cada 6 horas. Si hay una versión nueva, la descarga, **comprueba tu firma** y la instala a esa hora; avisa por correo o Telegram si están configurados.

La **primera** actualización nunca se instala sola: se confirma en el panel para fijar la firma. Si una versión no arranca y vuelve atrás, no se vuelve a instalar sola.

> [!NOTE]
> **Si algo sale mal:** si la versión nueva no llega a arrancar, TrigoTV **vuelve solo a la anterior** al segundo intento. También puedes pulsar **↩ Volver a la versión anterior**. No se aceptan paquetes dañados, de otra clave, más antiguos que el que hay, con errores en el código o que necesiten librerías nuevas: para esto último (y para cambiar `rutas.py` o `actualizar.py`) hace falta el instalador completo.

---

<a id="p-b"></a>

# 🟣 Parte B · El día a día de jefatura

**Quién:** jefatura de estudios. **Cuándo:** cada mañana, antes de la 1ª hora. **Cuánto:** un par de minutos. Las guardias ya salen solas del cuadrante: **solo hay que apuntar las ausencias**.

<a id="p-b1"></a>

## B1 · Apuntar una ausencia

> **Dónde:** **Profesorado › Hoy**: es el recuadro rojo **🚫 Ausencias del profesorado**, lo primero de la página. Arriba de todo dice quién falta ya hoy («Hoy faltan 2 profesores: …», cada uno con sus horas y el botón **Quitar**); debajo se apunta una nueva. En **Inicio**, la primera línea de la tarjeta de Profesorado es **🚫 Ausencias de hoy**, en rojo si hay alguna, con los nombres debajo.

<p align="center"><img src="img/m07_ausencia.png" alt="Formulario de ausencia con los pasos numerados" width="90%"></p>

① **Profesor ausente:** escribe el nombre o el apellido y elígelo de la lista.

② **Nota** (opcional): «TD», «desde las 12:20», «médico»…

③ **Marca las horas en las que falta.** Si no marcas ninguna, falta **todo el día**.

④ En las horas en que **tenía clase**, escribe el **grupo** y el **aula** (y la tarea, si quieres). En las horas **sin clase** (por ejemplo, su guardia) **deja el grupo vacío**.

⑤ Pulsa **Apuntar ausencia**.

| Si en una hora… | Escribes grupo y aula | Lo que pasa |
|---|:-:|---|
| Tenía clase | ✅ Sí | Su grupo sale como **grupo sin profesor** en la tablet y en la pantalla |
| No tenía clase (o era su guardia) | ❌ No | Solo cuenta como ausente: sale «Ausente», sin X roja |

> [!TIP]
> **Comprueba que ha ido bien:** justo debajo, en «Parte de guardias del día», aparece el profesor en la lista de ausentes y sus grupos en la hora que toca.

### Con el horario cargado, se rellena solo

Si has cargado el horario del profesorado ([A4](#p-a4)), al elegir al profesor ① TrigoTV marca **sus horas de clase de ese día** con su **grupo y aula** ②, y te lo dice debajo ③. Solo tienes que **desmarcar las horas en que sí está** y pulsar **Apuntar ausencia** ④.

<p align="center"><img src="img/m29_ausencia_horario.png" alt="Ausencia rellenada con el horario del profesor" width="88%"></p>

---

<a id="p-b2"></a>

## B2 · Revisar y corregir el día

> **Dónde:** **Profesorado › Hoy**, debajo de «Apuntar una ausencia».

<p align="center"><img src="img/m08_dia.png" alt="Parte del día con los pasos numerados" width="100%"></p>

① **Resumen:** cuántos han firmado y cuántos grupos están atendidos. · ② **Ausentes de hoy** (con **Quitar** si alguno es un error). · ③ Cada hora: profesores de guardia con su firma. · ④ Grupos sin profesor y quién va. · ⑤ **Imprimir hoja** con el formato de la de papel.

| Quieres… | Haz esto |
|---|---|
| Un profesor **olvidó firmar** | **Marcar firmada** junto a su nombre (queda «(jefatura)») |
| Anular una firma | **Quitar firma** |
| Mandar tú a alguien a un grupo | Escribe su nombre en **Buscar quién acude…** |
| Dejar un grupo otra vez sin cubrir | **Quitar** junto a quien lo atiende |
| Cambiar quién está de guardia **solo hoy** | **Cambiar** en esa hora → añade o quita → **Guardar** |
| Ver otro día | Elige la fecha arriba (**Hoy** vuelve a hoy) |

---

<a id="p-b3"></a>

## B3 · Cuando un grupo se queda sin profesor

**No hay que hacer nada para que avise:** si una hora lleva 5 minutos empezada (lo puedes cambiar en A7) y un grupo sigue sin profesor, TrigoTV avisa solo, en tres sitios a la vez:

| Dónde | Qué se ve |
|---|---|
| 📱 **Tablet** | Una franja roja arriba («Un grupo sigue sin profesor en 1ª: 2ESOB (B012)»), el grupo parpadea en rojo y suena un pitido |
| 📺 **Pantalla de la sala** | La tarjeta del grupo pasa a **⚠ Sin profesor**, en rojo y parpadeando |
| ✉️ **Jefatura** | Un correo o un mensaje de Telegram con el grupo, el aula, quién falta y quién está de guardia |

<p align="center"><img src="img/m17_pantalla.png" alt="Pantalla de la sala con un grupo sin profesor" width="100%"></p>

El aviso a jefatura llega **una sola vez por grupo**. En cuanto alguien pulsa **Voy yo**, el rojo desaparece de la tablet y de la pantalla.

### Reparto automático de grupos (opcional)

> **Para qué sirve:** que los grupos sin profesor se repartan solos y de forma **equitativa**, en vez de que vaya siempre el mismo.
> **Dónde:** **Profesorado › Hoy**, encima de «Parte de guardias del día». Se activa y desactiva con el interruptor.

<p align="center"><img src="img/m31_reparto_interruptor.png" alt="Interruptor del reparto automático" width="92%"></p>

**Cómo reparte:**

1. Los profesores de guardia **firman antes de que empiece la hora**, como siempre.
2. **Al empezar la hora**, cada grupo sin profesor se asigna al profesor de guardia que **ya ha firmado**, está libre y **va más por debajo de su cuota**: grupos a los que ha ido frente a los que le tocaban desde el inicio de curso (lo mismo que miden las caritas).
3. Si hay empate, al que menos grupos lleva; si siguen igual, cada vez a uno distinto.
4. Si durante la hora aparece un grupo nuevo o alguien firma tarde, se asigna en ese momento.

| Si… | Pasa esto |
|---|---|
| Al profesor le toca un grupo y **no puede ir** | Pulsa **Dejar** en la tablet: el grupo pasa al siguiente y a él no se le vuelve a dar |
| Alguien prefiere elegir | **Voy yo** sigue funcionando: si va a un grupo libre, se lo queda |
| **Jefatura** cambia o quita a mano quién cubre un grupo | El reparto ya no toca ese grupo |
| No ha firmado nadie | No se asigna nada: el grupo sale como siempre en rojo |

En la tablet y en el panel, los grupos asignados así llevan la etiqueta **⚖️ reparto automático**, y en el registro del día queda a quién se le dio cada uno y con qué cuota.

<p align="center"><img src="img/m30_reparto_tablet.png" alt="Tablet con los grupos repartidos automáticamente" width="88%"></p>

> [!TIP]
> **Comprueba que ha ido bien:** con el reparto activado, al empezar la hora los grupos sin profesor pasan a verde con el nombre de un profesor de guardia y la etiqueta «⚖️ reparto automático».

---

<a id="p-b4"></a>

## B4 · El informe mensual y las gráficas

> **Para qué sirve:** ver de un vistazo cómo han ido las guardias del mes y si el reparto es justo.
> **Dónde:** llega solo por correo cada día 1 (en PDF, con el CSV). También en **Profesorado › Informes → Informe mensual → Ver / imprimir**. Se guarda una copia en `datos/informes/`.

<p align="center"><img src="img/m13_informe.png" alt="Informe mensual de guardias" width="78%"></p>

### Cómo se lee, de arriba abajo

1. **Los cuatro números:** días con parte, horas de guardia (y cuántas se firmaron), ausencias y grupos sin profesor.
2. **Grupos sin profesor:** una barra verde (atendidos) y roja (sin cubrir). El título ya lo dice: *«De 6 grupos sin profesor, 4 se atendieron y 2 se quedaron solos»*.
3. **Resumen por profesor:** la tabla con sus firmas, los grupos que le tocaban, a los que fue y sus días de ausencia.
4. **Gráfica resumen:** una ficha por profesor (explicada justo debajo).
5. **Grupos que se quedaron sin cubrir:** día, hora, grupo y quién faltaba.

### La gráfica de cada profesor

<p align="center"><img src="img/m10_grafica.png" alt="Gráfica resumen por profesor" width="92%"></p>

Cada profesor tiene **dos barras**:

- **Fue a** (de color): los grupos a los que fue de verdad.
- **Le tocaban** (gris): su parte justa.

Si la barra de color es **igual o más larga** que la gris, ha hecho su parte. A la derecha, una frase lo dice con palabras: *«Ha hecho su parte y 1 grupo más»*, *«Le falta 1 grupo para su parte»*, *«No ha ido a ningún grupo»*. El título resume a todos: *«De 3 profesores de guardia: 1 ha hecho su parte, 1 va por debajo y 1 no ha ido a ningún grupo»*.

La misma gráfica, para todo el curso, está en **Profesorado › Informes**, debajo de la tabla del curso.

> [!NOTE]
> **¿Por qué barras y no una tarta?** Una tarta sirve para repartir un total en 3 o 4 trozos. Aquí hay que comparar a muchos profesores entre sí y cada uno con lo que le tocaba, y eso solo se ve bien con barras.

---

<a id="p-b5"></a>

## B5 · Imprimir y exportar

| Quieres… | Dónde |
|---|---|
| La hoja del día, como la de papel (o en PDF) | **Profesorado › Hoy → Imprimir hoja** |
| Todas las firmas y grupos de un periodo, en Excel | **Profesorado › Informes → Exportar → Descargar CSV (Excel)** |
| El informe de un mes | **Profesorado › Informes → Informe mensual → Ver / imprimir** |
| Quién cambió qué y cuándo | **Exportar → Registro de cambios del día** |

---

<a id="p-c"></a>

# 🟢 Parte C · En la tablet (profesores de guardia)

**Quién:** cada profesor de guardia. **Cuándo:** al empezar cada guardia. **Cuánto:** 30 segundos.

> [!IMPORTANT]
> Siempre **dos pasos y en este orden**: **1. Firmar** que estás de guardia → **2. «Voy yo»** si hay un grupo sin profesor.

<p align="center"><img src="img/m14_tablet.png" alt="Tablet con los pasos numerados" width="100%"></p>

① La hora actual (marcada **AHORA**) · ② **Firmar** junto a tu nombre · ③ **Voy yo** en el grupo que atiendes · ④ **No estoy en la lista**, si sustituyes a alguien · ⑤ el aviso rojo cuando un grupo lleva rato sin profesor.

<a id="p-c1"></a>

## C1 · Firmar la guardia

<table><tr><td width="55%" valign="top">

Busca tu nombre en **Profesores de guardia** y pulsa **Firmar** (el ② de la imagen de arriba). Se abre el teclado:

① Cada cifra del PIN rellena un punto.

② Escribe tu **PIN** en el teclado (⌫ borra). Si tu PIN lleva **letras** (por ejemplo `017A`), pulsa **ABC** para sacar las letras y **123** para volver a las cifras.

③ Pulsa **OK**.

Junto a tu nombre sale el **tick verde** y «Firmado» con la hora. ✅

**Cuándo se puede firmar:** desde **10 minutos antes** de tu hora hasta **15 minutos después** de acabar. Antes pone «Desde 08:05»; después, solo jefatura puede marcarlo.

</td><td width="45%" valign="top"><img src="img/m15_pin.png" alt="Teclado del PIN con los pasos numerados" width="100%"></td></tr></table>

<a id="p-c2"></a>

## C2 · Ir a un grupo: «Voy yo»

> [!NOTE]
> **Si jefatura ha activado el reparto automático** ([B3](#p-b3)): firma **antes de que empiece la hora** y, al empezar, mira la tablet o la pantalla: si te toca un grupo, sale con tu nombre y «⚖️ reparto automático». Si no puedes ir, pulsa **Dejar** (con tu PIN) y pasa al siguiente.

<table><tr><td width="55%" valign="top">

En **Grupos sin su profesor** (a la derecha), pulsa **Voy yo** en el grupo que vas a atender (el ③ de la imagen de arriba). Se abre esta ventana:

① Toca tu nombre. **Solo aparecen quienes ya han firmado esa hora.**

② Los que no han firmado o ya están con otro grupo salen en gris y no se pueden elegir.

Después escribe tu PIN y pulsa **OK**.

El grupo pasa a **verde con tu nombre**: ya es tuyo. ¿Te equivocaste? Pulsa **Dejar** en ese grupo (con tu PIN) y elige el correcto.

</td><td width="45%" valign="top"><img src="img/m16_voy_yo.png" alt="Elegir quién va al grupo" width="100%"></td></tr></table>

<a id="p-c3"></a>

## C3 · Casos especiales

| Me pasa que… | Qué hago |
|---|---|
| 🙋 Sustituyo a un compañero y no salgo en la lista | **No estoy en la lista** ④ → busco mi nombre → PIN. Después ya puedo usar **Voy yo** |
| ⏰ Se me olvidó firmar y ya acabó la hora | Se lo digo a jefatura: lo marca desde el panel |
| 🔢 Sale «PIN incorrecto» | Lo vuelvo a escribir. Con 5 fallos se bloquea 10 minutos |
| ✍️ Sale «Primero tienes que firmar tu guardia» | Pulso **Firmar** junto a mi nombre y después **Voy yo** |
| 🤒 Sale «Consta que faltas a esa hora» | Jefatura me apuntó ausente: que quite la ausencia |
| 👥 Sale «Ese grupo ya lo atiende…» | Otro compañero se apuntó antes: elijo otro grupo |
| 👯 Tengo que atender a dos grupos | Desde la tablet solo se puede uno: se lo pido a jefatura |

<a id="p-c4"></a>

## C4 · Qué significa cada icono

<p align="center"><img src="img/leyenda.svg" alt="Leyenda: tick verde, X roja, reloj, ausente y caritas" width="100%"></p>

**Las caritas** comparan, desde el inicio de curso, los grupos a los que ha ido cada uno con los que le tocaban (su parte justa). No cuentan las horas en que faltaba, los días sin clase ni la hora en curso.

---

<a id="p-h"></a>

# ✊ Parte D · Huelgas

**Quién:** jefatura de estudios (y cada profesor que **no** secunda la huelga). **Cuándo:** solo los días de huelga. **Cuánto:** unos minutos ese día.

La idea es sencilla: **quien NO secunda la huelga lo firma** en una tablet con su PIN. Quien no firma, la secunda. Al acabar el día, jefatura **descarga el listado** de quién ha firmado y quién no.

<p align="center"><img src="img/dia_de_huelga.svg" alt="Un día de huelga: jefatura enciende la huelga, se abre la firma, los profesores firman, jefatura revisa y descarga el listado; sin el listado no se puede abrir el día siguiente" width="88%"></p>

### Los tres tipos de huelga

Cada día puede haber **como mucho tres huelgas, una de cada tipo**. No se programan días ni se acumulan: **solo existe la huelga de hoy**.

| Tipo | Cuándo | Ejemplo |
|---|---|---|
| 🟣 **General** | Todo el día | Huelga general convocada por los sindicatos |
| 🔴 **Total** | Todo el día | Huelga de todo el sector educativo |
| 🟠 **Parcial** | Solo una parte del día, de tal hora a tal hora | Paro de 10:00 a 12:00 |

> [!IMPORTANT]
> **Cada día empieza de cero y termina con el listado descargado.** Hasta que no se descarga el listado de un día, **no se puede abrir la huelga del día siguiente** (ni en el panel ni en la tablet).

<a id="p-h1"></a>

## D1 · Preparar la tablet de huelga

> **Para qué sirve:** que los profesores firmen en una tablet aparte, sin mezclarse con la del parte de guardias.
> **Dónde:** **Profesorado › Huelgas**, botón **📱 Preparar la tablet de huelga**.

1. Conecta la segunda tablet a la red del centro.
2. Pulsa **📱 Preparar la tablet de huelga** y escanea el **código QR** con la cámara de la tablet: se abre la firma de huelga ya preparada, sin usuario ni contraseña.
3. En el navegador: **⋮ → Añadir a pantalla de inicio**.

Igual que en [A6](#p-a6), el código sirve una vez y 15 minutos. También vale hacerlo a mano con un usuario `huelga` (tipo **Usuario normal**) en `http://IP-DEL-ORDENADOR:8080/huelga`.

Los profesores usan **el mismo PIN** que en el parte de guardias. Cada uno debe tener un PIN distinto ([A3](#p-a3)).

> [!TIP]
> **Comprueba que ha ido bien:** si hoy no hay huelga, la tablet pone **«Hoy no hay ninguna huelga»**.

---

<a id="p-h2"></a>

## D2 · Encender la huelga del día

> **Para qué sirve:** decir qué huelga o huelgas hay hoy. Solo lo que esté encendido sale en la tablet.
> **Dónde:** **Profesorado › ✊ Huelgas**.

<p align="center"><img src="img/m18_huelga_hoy.png" alt="Las tres tarjetas de huelga con los pasos numerados" width="92%"></p>

① Pulsa el **interruptor** del tipo de huelga que hay hoy. Pasa a verde: **Activada hoy**. Si hay varias, enciende las que haya.

② En la **parcial**, pon primero **Desde** y **Hasta**. Sin horas no se puede encender. Debajo sale **«Horas del centro que toca: 3ª, 4ª…»**: una hora cuenta si la parcial ocupa al menos 15 minutos de ella (si la parcial es más corta, la hora en la que cae). Solo tienen que firmarla quienes tienen algo en su horario en esas horas; a los demás la tablet les dice «No te afecta». Si sale en rojo que no coincide con ninguna sesión, revisa las horas.

③ **Convocatoria** (opcional): el nombre que verán los profesores en la tablet. TrigoTV lo recuerda para la próxima vez.

④ A lo largo del día, cada tarjeta cuenta cuántos **no la secundan** (han firmado), cuántos están **sin firma** y cuántos tienen **otro motivo**.

⑤ La **dirección de la tablet** de huelga, por si hay que escribirla en otra tablet.

> [!NOTE]
> **¿Te equivocaste?** Vuelve a pulsar el interruptor para apagarla. Si ya tenía firmas, se guardan, pero nadie más podrá firmar esa huelga. La firma se abre **una hora antes de la primera clase** y cada huelga se cierra cuando acaba.

> [!TIP]
> **Comprueba que ha ido bien:** en la tablet de huelga aparece una tarjeta por cada huelga encendida, con **«firma abierta»**.

---

<a id="p-h3"></a>

## D3 · Firmar en la tablet de huelga (profesores)

**Quién:** quien **viene a trabajar** el día de huelga. Firmar significa **«estoy en el centro y no secundo esta huelga»**. Si secundas una huelga de todo el día, no vienes y no firmas nada.

<table><tr><td width="50%" valign="top">

**Paso 1 · Escribe tu PIN**

① Las huelgas de hoy.

② Cada cifra rellena un punto.

③ Escribe **tu PIN** en el teclado (con **ABC** salen las letras). **No hay que buscar tu nombre**: el PIN dice quién eres.

④ Pulsa **Entrar**.

</td><td width="50%" valign="top"><img src="img/m19_huelga_tablet.png" alt="Tablet de huelga: teclado del PIN con los pasos numerados" width="100%"></td></tr></table>

<table><tr><td width="50%" valign="top">

**Paso 2 · Marca lo que NO secundas y firma**

Arriba sale **«Hola, tu nombre»**. Si no eres tú, pulsa **No soy yo**.

① ② ③ Toca las **casillas grandes** de las huelgas que **no** secundas. Se ponen en verde con un ✓. Solo salen las huelgas que **te afectan** (las que caen en tus horas, según tu horario).

④ Debajo, una frase te dice con palabras qué vas a firmar: *«Trabajas todo el día»* o *«Trabajas, pero secundas la huelga parcial»*. **Léela.**

⑤ Pulsa **✍️ Firmar**. La pantalla se pone verde con tu nombre y la hora. ✅

</td><td width="50%" valign="top"><img src="img/m20_huelga_casillas.png" alt="Casillas grandes para marcar las huelgas que no se secundan" width="100%"></td></tr></table>

### La regla: si firmas, estás en el centro

Firmar es decir que **estás aquí trabajando**. Por eso las casillas siguen una regla sencilla:

- Si firmas algo, firmas **todas las huelgas de todo el día** (general y total) que te afectan: si estás aquí, no las secundas. Al marcar una, se marcan las demás de todo el día.
- La **parcial** sí puede quedar sin firmar: ese rato no estás, pero el resto del día sí.
- Si secundas una huelga **de todo el día**, no vienes: **no firmes nada**. Al desmarcar una de todo el día, se desmarca todo.

Con las tres huelgas encendidas, solo hay tres posibilidades:

| Tú… | Firmas | Sale en el listado |
|---|---|---|
| Trabajas todo el día | ✍️ General · ✍️ Total · ✍️ Parcial | **Trabaja: no secunda ninguna huelga** |
| Trabajas, pero secundas el paro parcial | ✍️ General · ✍️ Total | **Secunda la huelga parcial; trabaja el resto del día** |
| Secundas una huelga de todo el día | Nada (no vienes) | **Secunda: no ha venido** |

Cualquier otra combinación (por ejemplo, firmar la general y no la total) **no se puede** firmar en la tablet: si una persona comunica algo así a jefatura por otra vía, jefatura lo apunta en el panel con una nota ([D4](#p-h4)).

> [!NOTE]
> **Si una huelga no te afecta** (no tienes clase, guardia ni otra tarea en esas horas), no sale en tu tablet y abajo pone *«No te afecta: no tienes que firmarla»*. En el listado sale **«No le afecta»**, nunca como si la secundaras.

### Me sumo a la huelga (cambiar de opinión durante el día)

<p align="center"><img src="img/m32_huelga_sumarme.png" alt="Botón Me sumo a la huelga bajo cada firma" width="60%"></p>

Si firmaste por la mañana y después decides **sumarte** a una huelga (estás en tu derecho), vuelve a la tablet, escribe tu PIN y pulsa ① **Me sumo a la huelga** bajo esa huelga. Tu firma se retira **desde esa hora** y en el listado sale *«Se sumó a la huelga parcial a las 10:05 (había firmado a las 08:20)»*. Si te sumas a una de todo el día, como te vas del centro, también se retira tu firma de la parcial. Solo se puede mientras esa huelga no haya terminado.

### Casos especiales

| Me pasa que… | Qué hago |
|---|---|
| 🔁 Vuelvo a entrar después de firmar | Lo que ya firmé sale marcado y fijo, con la hora. Si ya está todo, pone «No tienes que hacer nada más» |
| ✋ Me equivoqué al firmar | Si te sumas a una huelga, usa **Me sumo a la huelga**. Para cualquier otro error, díselo a jefatura: lo corrige con una nota |
| 🚫 Sale «Si firmas, estás en el centro…» | Has marcado una huelga de todo el día y otra no. Si trabajas, marca todas las de todo el día; si secundas una, no firmes nada |
| 🕐 Llego tarde y la parcial ya ha acabado | Firma las de todo el día. Si tenías clase durante la parcial, saldrá que la secundaste; si no tenías, saldrá «No le afecta» |
| 🔢 Sale «PIN incorrecto» | Lo vuelvo a escribir. Con 20 fallos en la tablet, se bloquea 10 minutos |
| 👥 Sale «Ese PIN lo tienen varios profesores» | Pido a jefatura un PIN nuevo |
| ⏰ Sale «Ya ha terminado» | Se lo digo a jefatura: lo marca desde el panel |
| 🚶 Me voy sin terminar | No pasa nada: la ventana se cierra sola al minuto |

> [!NOTE]
> **Privacidad:** secundar o no una huelga es un dato personal. La tablet **nunca muestra quién ha firmado**: solo te confirma tu propia firma. Solo jefatura ve el registro.

---

<a id="p-h4"></a>

## D4 · Revisar las firmas (jefatura)

> **Para qué sirve:** ver quién ha firmado y corregir lo necesario **antes** de descargar el listado.
> **Dónde:** **Profesorado › ✊ Huelgas**, más abajo: **Firmas · hoy**.

<p align="center"><img src="img/m22_huelga_firmas.png" alt="Las firmas agrupadas por situación, con los botones de jefatura" width="92%"></p>

Cada profesor sale en **un solo grupo**, sin dudas:

| Grupo | Quién está | Qué hacer |
|---|---|---|
| ⚠️ **Revisar** | Falta información para decidir: no hay horario de esa persona; firmó antes de que se encendiera una huelga; o todo su horario cae dentro del paro parcial y no vino | **Pregúntale** y apúntalo con los botones y una nota. No descargues el listado con gente aquí |
| ✊ **Secundan: no han venido** | No han firmado nada y tenían horario | Nada, salvo que faltasen por otra causa (**Otro motivo**) |
| 🕒 **Secundan solo la parcial** | Firmaron las de todo el día, no la parcial | Nada |
| ↩ **Firmaron y se sumaron después** | Usaron «Me sumo a la huelga»: sale la hora | Nada |
| 🗒️ **Otras combinaciones** | Lo que solo jefatura puede apuntar (con nota) | Comprueba la nota |
| ✍️ **Trabajan: no secundan** | Firmaron todo lo que les afecta | Nada |
| ➖ **No les afecta** | No tienen horario en las horas de huelga | Nada: no cuentan |
| 📝 **Otro motivo** | Baja, permiso… | Nada: no cuentan |

**Botones de cada profesor:**
- **+ No secunda la general / la total / la parcial:** firma o quita la firma de esa huelga por él (se olvidó, no funcionaba la tablet, lo comunicó por correo…). **Siempre pide una nota** que lo explique. Aquí jefatura puede apuntar cualquier combinación.
- **Otro motivo:** baja, permiso, asuntos propios. No cuenta como huelga.
- **🗒️ Nota:** cualquier aclaración (*«se fue a las 12:00 al médico»*, *«comunicó que se adhiere a la total»*). Sale en el listado.

> [!WARNING]
> Si **enciendes una huelga cuando ya hay gente que ha firmado** (por ejemplo, la parcial a media mañana), TrigoTV te avisa: esas personas no la han visto y saldrán en **Revisar** hasta que vuelvan a la tablet o las apuntes tú.

> [!TIP]
> **Comprueba que ha ido bien:** antes de descargar el listado, el grupo **Revisar** está vacío.

### Al parte de guardias, solo (con el horario cargado)

Si está cargado el horario del profesorado ([A4](#p-a4)), los días de huelga TrigoTV lleva las ausencias al parte de guardias **él solo, hora a hora**:

| Cuándo | Qué hace |
|---|---|
| Al **empezar cada hora** | Quien tiene **clase o guardia** en esa hora y **no ha firmado** la huelga que la afecta sale como ausente **«Huelga (sin firma)»** en esa hora. **No se generan guardias de grupo:** sus grupos no salen como «grupos sin profesor» ni se reparten. Si jefatura quiere que alguien de guardia vaya a un grupo concreto, lo añade a mano en Profesorado › Hoy |
| Si **firma más tarde** | Se le quita la ausencia **desde esa hora**. Las horas que ya pasaron se quedan como estaban |
| Si jefatura añadió a mano un grupo y alguien de guardia **ya ha ido** | Esa hora se deja como está, aunque firme |
| Si tiene **baja, permiso u «otro motivo»** | No se toca |
| Si jefatura **quita a mano** la ausencia | No se vuelve a poner |
| **Huelga parcial** | Solo en las horas del paro |

> [!IMPORTANT]
> Dile al claustro: **el día de huelga, firma en la tablet antes de tu primera clase.** La firma se abre una hora antes de empezar.

---

<a id="p-h5"></a>

## D5 · Cierre del día: descargar el listado ★

> **Para qué sirve:** guardar el registro oficial del día. **Sin este paso no se puede abrir la huelga del día siguiente.**
> **Dónde:** **Profesorado › ✊ Huelgas → Cierre del día**.

<p align="center"><img src="img/m23_huelga_cierre.png" alt="Cierre del día con los botones de descarga" width="92%"></p>

① Cuando acaba la jornada (la última clase o el final de la parcial), el recuadro avisa: **«La jornada de hoy ha terminado: descarga el listado»**.

② **Descargar listado (PDF):** el documento para archivar o imprimir.

③ **Descargar en Excel (CSV):** la misma información en una hoja de cálculo.

④ **Ver / imprimir:** abre el listado en el navegador.

⑤ **Pasar ausencias al parte:** solo aparece si **no** hay horario cargado. Apunta de golpe en el parte como ausentes «Huelga» a quienes la secundan (sin grupos). Con el horario cargado no hace falta: se hace solo, hora a hora ([D4](#p-h4)).

### Así es el listado

<p align="center"><img src="img/m26_huelga_listado.png" alt="Listado de la huelga en PDF, agrupado por quién la secunda y quién no" width="80%"></p>

Arriba, el **resumen de cada huelga** (cuántos la firman, cuántos la secundan, a cuántos no les afecta y cuántos hay que revisar). Debajo, los profesores **por grupos**, los mismos del panel ([D4](#p-h4)), con lo que firmó cada uno en cada huelga, la hora y las **notas de jefatura**.

> [!WARNING]
> - **Si lo descargas antes de que acabe la jornada**, sale marcado como **PROVISIONAL** y no cuenta como cierre: descárgalo otra vez al terminar.
> - **Si cambias algo después de descargarlo** (una firma, un «otro motivo»), hay que descargarlo de nuevo.
> - Cuando se abre la huelga del día siguiente, **las firmas del día anterior se borran de TrigoTV**. El registro es el **archivo descargado**: guárdalo en jefatura. Tiene datos personales.

### Si se te olvida descargarlo

<p align="center"><img src="img/m24_huelga_bloqueo.png" alt="Aviso: falta descargar el listado del día anterior" width="92%"></p>

Al día siguiente, el panel muestra este aviso en rojo ①, y la tablet de huelga dice **«La firma de hoy aún no está abierta»**. Revisa las firmas y pulsa ② **PDF** o ③ **CSV**. El aviso desaparece y ya puedes encender la huelga de hoy.

<p align="center"><img src="img/m25_huelga_tablet_cerrada.png" alt="La tablet de huelga bloqueada hasta que jefatura cierre el día anterior" width="70%"></p>

> [!TIP]
> **Comprueba que ha ido bien:** el recuadro de cierre se pone verde: **«✓ Listado de hoy descargado»**, con la hora y quién lo descargó.

---

<a id="p-d"></a>

# 🧯 Problemas frecuentes

> [!TIP]
> Si algo falla en la tablet, mira primero **Profesorado › Profesores y PIN → «¿Un profesor no puede firmar?»**: ahí sale el **motivo exacto** de cada intento rechazado.

| Lo que pasa | Por qué | Solución |
|---|---|---|
| «PIN incorrecto» con el PIN bueno | Se cambiaron los PIN (por ejemplo, con «Generar PIN») | Vuelve a subir la lista con la columna PIN ([A3](#p-a3)) |
| «Ese profesor aún no tiene PIN» | Se cargó la lista sin PIN | Súbela con PIN o pónselo con **Editar** ([A3](#p-a3)) |
| «Demasiados intentos» | 5 fallos seguidos del mismo profesor | Espera 10 min o pulsa **Quitar bloqueos** ([A3](#p-a3)) |
| «Ya ha terminado» o «Todavía no se puede firmar» | La firma solo se abre en su hora | Es normal. Para probar: «Firmar a cualquier hora» ([A7](#p-a7)) |
| «Sesión no iniciada» o pide usuario | La tablet perdió la sesión o se desconectó | Vuelve a prepararla con el código QR ([A6](#p-a6)) |
| La tablet no carga la página | Cortafuegos o red distinta | Comando `netsh` de [A6](#p-a6); si no, coordinador TIC |
| Un profesor sale de guardia todo el día | El cuadrante no tiene columna Hora | Añade la columna Hora y vuelve a subirlo ([A5](#p-a5)) |
| La tablet dice «Aún no hay cuadrante» | No se ha cargado el cuadrante | [A5](#p-a5) |
| Un nombre en rojo en el cuadrante | No está en la lista de profesores | Corrígelo o añade al profesor ([A3](#p-a3)) |
| No llegan los avisos ni el informe | Correo o Telegram mal configurados | Mira **Últimos envíos** y usa **Enviar un mensaje de prueba** ([A7](#p-a7)) |
| 🚀 «Antes de subir el horario hay que confirmar el paso…» | Faltan por confirmar las sesiones o el profesorado | **Profesorado › Puesta en marcha** → confirma los pasos 1 y 2 ([A2](#p-a2)) |
| 🚀 Un paso pone «⚠ Ha cambiado» | Se cambiaron las sesiones, la lista de profesores, el horario o el cuadrante después de confirmarlo | Revísalo y vuelve a confirmarlo; los siguientes se abren solos ([A2](#p-a2)) |
| 🚀 Las sesiones salen en rojo y no se guardan | Dos con el mismo nombre o que se pisan | Ponles nombres distintos (`1ª T` para la tarde) y corrige las horas ([A2](#p-a2)) |
| «El PIN debe tener de 4 a 8 letras o cifras» | El PIN tiene espacios, tildes, guiones o es demasiado corto o largo | Usa solo letras sin tilde (A–Z) y cifras, de 4 a 8 ([A3](#p-a3)) |
| 🕒 «No se ha encontrado el horario de ningún profesor» | El PDF no es el «Horario semanal: Profesores» de Peñalara, está escaneado o no hay lista de profesores | Sube ese PDF tal cual sale de Peñalara y carga antes la lista ([A4](#p-a4)) |
| 🕒 «Estas horas del PDF no coinciden con ninguna sesión del centro» | En el paso 1 faltan sesiones (por ejemplo, las de la tarde) | Sácalas del PDF en el paso 1 y vuelve a subir el horario ([A2](#p-a2)) |
| 🕒 Un profesor sale «Sin horario en el PDF» | Su nombre en la lista no coincide con el del PDF | Corrige el nombre en **Profesores y PIN** y vuelve a subir el PDF ([A4](#p-a4)) |
| 🕒 Al apuntar una ausencia no se rellenan los grupos | No hay horario cargado, o ese día no tiene clases | Carga el horario ([A4](#p-a4)) |
| ✊ Hay gente en **Revisar** | Falta información (sin horario, firmó antes de encender una huelga…) | Pregúntales y apúntalo con una nota ([D4](#p-h4)) |
| ✊ Un profesor no puede firmar solo la general | Si firma, está en el centro: las de todo el día van juntas | Si de verdad es así, apúntalo jefatura con una nota ([D3](#p-h3)) |
| ⬆️ «Este paquete está firmado con otra clave» | Se ha creado en otro ordenador o con otra clave | Créalo en el ordenador de siempre (con su carpeta `.trigotv_firma`) ([A8](#p-a8)) |
| ⬆️ «El paquete necesita librerías que este TrigoTV no tiene» | La versión nueva usa una librería nueva | Hace falta el instalador completo una vez ([A8](#p-a8)) |
| 💾 «La copia tiene un archivo que no corresponde» o «no es una copia de TrigoTV» | El archivo no es un .ttv de TrigoTV o está dañado | Usa otra copia (las automáticas están en [A8](#p-a8)) |
| ✊ «Ese PIN lo tienen varios profesores» | Dos profesores comparten PIN | Dale a uno un PIN nuevo con **Editar** ([A3](#p-a3)) |
| ✊ La tablet de huelga dice «La firma de hoy aún no está abierta» | No se descargó el listado del día anterior | Descárgalo en **Profesorado › Huelgas** ([D5](#p-h5)) |
| ✊ No puedo encender la huelga de hoy | Falta el listado del día anterior | Mismo caso: descárgalo ([D5](#p-h5)) |
| ✊ La tablet de huelga dice «Hoy no hay ninguna huelga» | No hay ninguna encendida | Enciéndela con su interruptor ([D2](#p-h2)) |
| ✊ No se puede encender la parcial | Faltan las horas | Pon **Desde** y **Hasta** antes ([D2](#p-h2)) |
| ✊ La tablet dice que la parcial «No te afecta» | Ese profesor no tiene nada en su horario en las horas que toca la parcial | Es correcto. Mira en **Huelgas** qué horas toca la parcial ([D2](#p-h2)) |
| ✊ «Demasiados PIN incorrectos en esta tablet» | 20 fallos en 10 minutos | Espera 10 min o pulsa **Quitar bloqueos** ([A3](#p-a3)) |
| En el panel pone «Hay que reiniciar TrigoTV» | Se actualizaron archivos y sigue el servidor antiguo | Cierra TrigoTV y ábrelo otra vez |

---

<a id="p-e"></a>

# 📌 Chuleta

<table>
<tr><th>🔵 Una vez, en septiembre (jefatura)</th></tr>
<tr><td>

- [ ] **Configuración › Copias y curso nuevo:** descargar la copia del curso pasado → **Empezar un curso nuevo**
- [ ] **Profesorado › 🚀 Puesta en marcha, paso 1:** turnos (mañana / tarde / los dos) → generar o revisar las sesiones → **Guardar y confirmar las sesiones**
- [ ] **Paso 2:** subir la lista de profesores con PIN → todos con PIN «sí» → **Confirmar el profesorado**
- [ ] **Paso 3:** subir el PDF del horario → revisar → **Guardar el horario** → **Confirmar el horario**
- [ ] **Paso 4:** **Hacer la propuesta** desde el horario (elegir qué guardias cuentan) → revisar → **Aceptar la propuesta**; o subir el CSV o Excel **con columna Hora** → **Confirmar el cuadrante** → ✅ Puesta en marcha terminada
- [ ] **Configuración › Usuarios:** crear `tablet` → dejar la tablet en `/parte` con la sesión iniciada
- [ ] **Configuración › Parte y avisos:** correo o Telegram → **Enviar un mensaje de prueba**
- [ ] **Configuración › Parte y avisos:** fecha de inicio de curso → desmarcar «Firmar a cualquier hora»
- [ ] Repartir a cada profesor su PIN, en privado

</td></tr>
<tr><th>🟣 Cada mañana (jefatura)</th></tr>
<tr><td>

**Profesorado › Hoy** → recuadro rojo **🚫 Ausencias** → profesor ausente → horas (grupo y aula si tenía clase) → **Apuntar ausencia** · (opcional) interruptor **Reparto automático de grupos** · Cada semana: **Configuración › Copias** → descargar una copia y guardarla fuera

</td></tr>
<tr><th>🟢 Cada guardia (profesor)</th></tr>
<tr><td>

Tablet → **Firmar** → PIN → ✅ · ¿Grupo sin profesor? → **Voy yo** → tu nombre → PIN

</td></tr>
<tr><th>✊ Un día de huelga</th></tr>
<tr><td>

- [ ] **Jefatura, por la mañana:** **Profesorado › Huelgas** → encender la general, la total o la parcial (con sus horas)
- [ ] **Profesor que viene a trabajar:** tablet de huelga → **PIN** → **Entrar** → marcar casillas → **Firmar** (si después se suma: **Me sumo a la huelga**)
- [ ] **Jefatura, durante el día:** revisar las firmas → vaciar **Revisar** · firmar (con nota) por quien se olvidó · «Otro motivo» a bajas y permisos
- [ ] **Jefatura, al acabar:** **Descargar listado (PDF)** y guardarlo. Sin esto, mañana no se puede abrir otra huelga

</td></tr>
</table>

<p align="center"><sub>TrigoTV · IES Felipe Trigo · Móstoles · Las capturas usan datos de prueba</sub></p>
