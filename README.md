# Login Control 3.0

Una ventana en Python para ver y manejar varios teléfonos Android desde un PC. Todas las pantallas se ven en vivo **dentro de la misma ventana**, en una cuadrícula. Claude puede manejar los teléfonos a través de esa ventana con un servidor MCP.

Sigue el modo "USB con ADB" que describe el análisis técnico de Panda. La app copia a cada teléfono el servidor de video de **scrcpy** (Apache-2.0) y lo ejecuta con **adb**. Después recibe el video H.264 y lo decodifica con **FFmpeg** (vía PyAV). No hay servidores externos. Probado con 29 Samsung (S9 y S20) a la vez: unos 10 cuadros por segundo por teléfono, con la mitad de un núcleo de CPU.

## Pantallas (derecha de la ventana)

- Clic = tocar · mantener = pulsación larga · arrastrar = deslizar · rueda = desplazar.
- **abrir_perfil_facebook.bat** (doble clic) abre el perfil de Facebook de Login Project en todos los teléfonos conectados y al final lista los que no lo muestran. Para otro enlace: `.venv-local-<NOMBRE DEL PC>\Scripts\python.exe abrir_enlace.py <enlace> [paquete de la app] [texto que debe verse]`.
- Con "Repetir en todos los teléfonos seleccionados" (pestaña Control), cada gesto se repite en los seleccionados, ajustado a la pantalla de cada uno. Los toques pasan de un teléfono al siguiente con una pausa al azar de 0.1 a 0.5 s. Lo que hagas después (deslizar, escribir, una tecla) espera en cada teléfono a que le llegue ese toque, así nada se adelanta.
- Clic derecho o Ctrl+clic = seleccionar o quitar un teléfono (borde azul). El último tocado tiene borde naranja.
- **Teclado del PC**: tras hacer clic en una pantalla, lo que escribes va a ese teléfono (y a los seleccionados si "Repetir" está activado). La pestaña Control muestra "⌨ el teclado del PC escribe aquí" mientras está conectado. Las letras seguidas se mandan juntas (cada 150 ms) para no ir con retraso. Enter, Borrar, Supr, Tab, flechas, Inicio/Fin y RePág/AvPág van como teclas; Esc = atrás; Ctrl+V pega el portapapeles del PC; otros atajos con Ctrl no se mandan. Al hacer clic en otro sitio de la ventana, el teclado vuelve a ser del PC. Se activa o desactiva en la pestaña Control ("Escribir con el teclado del PC", `pc_keyboard` en `config.json`). Si estás grabando una macro, lo escrito queda como pasos de texto y tecla. Las tildes, la ñ y los emojis necesitan ADBKeyBoard (ver abajo); sin él se escribe lo demás y el Registro avisa.
- **Doble clic en una pantalla = agrandarla**: ese teléfono se ve en grande y en calidad alta, y los demás de la página quedan en una franja a la derecha (siguen en vivo y se pueden tocar). Otro doble clic en el mismo vuelve a la cuadrícula; en otro, agranda ese. El doble clic no manda toques al teléfono. Por eso un clic simple espera 0,3 s antes de tocar, por si llega el segundo clic.
- Clic en el nombre bajo la pantalla = ver ese teléfono solo (sin los demás) y en calidad alta. Otro clic vuelve a la cuadrícula.
- Zoom adaptativo (casilla en la pestaña Teléfonos, activado por defecto): al seleccionar algunos teléfonos, se ven en grande y el resto pasa a una franja al lado, que se ensancha según cuántos queden. Con 1 o 2 destacados, se espejan en calidad alta. Sin selección, o con todos seleccionados, vuelve la cuadrícula pareja.
- **⚙ Configuración** (arriba a la izquierda) → "Mejorar la resolución cuando haya 4 teléfonos espejados o menos", con la resolución a elegir (720, 1080, 1280 o 1600 px de lado mayor). Con 5 o más pantallas espejadas, la cuadrícula vuelve sola a la calidad normal, y al ocultar pantallas hasta quedar 4 o menos pasa otra vez a la alta. Al cambiar de calidad, cada pantalla se reconecta (un segundo sin imagen). Junto al botón se ve cuántas pantallas hay espejadas y qué calidad se usa. La opción se guarda en `config.json` (`hd_small_grid`, `hd_max_size`, `hd_max_fps`, `hd_bit_rate`).

## Pestañas (izquierda)

Ordenadas por uso (3-12-2026, auditoría 16), en tres bloques: lo de cada día, lo que corre solo o con Claude, y lo ocasional.

| Pestaña | Funciones |
| --- | --- |
| Teléfonos | Lista de teléfonos (USB y Wi-Fi, cada 2 s) y servidores adb en uso. Ver u ocultar pantallas, captura al PC, activar ADB por Wi-Fi y desconectar. Grupos de teléfonos con nombre (ver "Grupos"). |
| Control | Repetir en seleccionados, botones Atrás, Inicio, Recientes, Encender y volumen, y envío de texto al teléfono activo. Ubicación de prueba para apps propias (ver [docs/ubicacion_de_prueba.md](docs/ubicacion_de_prueba.md)). |
| Scripts | Rutinas `.py` de `scripts/` (rondas, envío de mensaje, Ronda completa) con su configuración, Historial, Horarios y el botón **Programación**. Ver "Scripts (sin Claude)". |
| Macros | Grabar lo que haces en las pantallas, guardarlo como macro y reproducirlo en los seleccionados (repeticiones, pausa y velocidad). Tareas programadas que lanzan una macro a una hora, ciertos días y N veces, y **Ver toda la programación (Macros y Scripts)…**. Ver "Macros y tareas programadas". |
| Claude | Tres sub-pestañas: **Permisos** (los tres interruptores y la orden para conectar Claude Code), **Chat** (el asistente con la API de Anthropic) y **Actividad** (cada acción de Claude). Ver "Asistente con la API de Claude" y "Conectar Claude Code". |
| Archivos | Instala APK en lote, envía archivos a una carpeta del teléfono y abre una app por su paquete. |
| Red | Escanea la subred (tabla ARP y luego /24) buscando el puerto 5555, busca por mDNS, conecta a mano y empareja con código (Android 11+). |
| Consola | Ejecuta cualquier orden de adb en los seleccionados, o una vez sin `-s`. |

## Instalar en el otro PC

La carpeta lleva todo lo necesario dentro de `tools\`:

| Carpeta | Contenido |
| --- | --- |
| `tools\scrcpy` | adb, scrcpy y `scrcpy-server` 5.0.1 (video y control de los teléfonos) |
| `tools\gnirehtet` | `gnirehtet.exe` (puente en el PC) y `gnirehtet.apk` (app de los teléfonos) para el internet por USB |
| `tools\paquetes` | Paquetes de Python para instalar sin internet (Python 3.12 y 3.13) |

1. Instala **Python 3.12 o 3.13** de python.org (marca "Add Python to PATH"). Con otra versión también funciona, pero la primera vez necesita internet para bajar los paquetes.
2. Copia la carpeta entera. Los entornos `.venv-local-*` son de cada PC: no hace falta copiarlos.
3. Haz doble clic en `iniciar.bat`. La primera vez crea el entorno de ese PC con los paquetes de `tools\paquetes`, sin internet.

No hace falta instalar scrcpy, adb ni gnirehtet aparte.

En cada teléfono, activa **Opciones de desarrollador → Depuración USB**, conéctalo y acepta el aviso "¿Permitir depuración USB?".

### Si no aparecen los teléfonos

En Windows, cada teléfono queda tomado por **un solo servidor adb**. Otros programas abren el suyo: Panda usa el puerto 5038 y ADBDeviceFarm el 5037. Los teléfonos pueden quedar repartidos entre ellos. La app busca todos los servidores adb abiertos en el PC y manda cada orden al servidor que tiene ese teléfono, así que funciona con esos programas abiertos. La línea superior de la pestaña Teléfonos muestra cuántos hay en cada servidor.

**Si no aparece ningún teléfono**, puede que el servidor adb se haya colgado (pasa tras muchas horas con decenas de pantallas). La app lo detecta, lo avisa en la lista y lo reinicia sola en unos 30 s. También puedes pulsar **↻ Reiniciar ADB** (pestaña Teléfonos, junto a la lista). Al reiniciarlo, las pantallas y el internet por USB vuelven solos en unos segundos.

Si aun así falta alguno, cierra los otros programas de teléfonos (Panda, ADBDeviceFarm) y vuelve a conectar el cable. Para usar un único servidor, pon `"adb_port": 5037` en `config.json`.

La app solo arranca un servidor adb propio en el 5037 (o en `adb_port`), y solo si no hay ninguno. Cada `adb.exe` también escucha en puertos altos al azar, uno por pantalla espejada (`adb forward`); esos no se toman como servidores. Si algo falla por dentro, el detalle queda en `logs\errores.log` y una línea en el Registro.

Para escribir con tildes o emojis, instala [ADBKeyBoard](https://github.com/senzhk/ADBKeyBoard) en el teléfono y elígelo como teclado. Sin él, el texto solo puede ser ASCII.

## Internet por USB (gnirehtet)

Los teléfonos navegan con el internet de este PC por el mismo cable USB. Usa gnirehtet (Genymobile), que va en `tools\gnirehtet`.

- **Botón 🌐 Internet por USB** (arriba, junto a Configuración): un clic conecta todos los teléfonos USB. Cuando está activo se ve en verde ("Internet USB: activo"); otro clic pregunta si quieres volver a Wi-Fi.
- Pestaña **Red → Internet por USB**: **Conectar internet por USB**, **Volver a Wi-Fi**, **Comprobar internet** y **Reintentar conexión USB**.
- Al conectar, en cada teléfono: instala la app de gnirehtet si falta, autoriza su VPN (sin aviso en pantalla), abre el túnel, apaga el Wi-Fi (si está marcada la casilla) y comprueba con una petición web real que haya internet. El Registro dice cuántos quedaron con internet y qué falló en los demás.
- Cada 45 s la app revisa los túneles y vuelve a levantar los que se caen (teléfono reconectado, app de gnirehtet cerrada).
- Los teléfonos que se conecten después también se conectan solos y, tras pulsar Conectar, se les apaga el Wi-Fi.
- **Al cerrar la ventana se cierran todos los túneles**, no solo los que abrió esa ventana:
  - Internet por USB: se corta el túnel de gnirehtet en cada teléfono conectado (aunque lo haya abierto una sesión anterior u otro programa) y se cierran **todos** los `gnirehtet.exe` del PC, también el que se abre a mano desde `C:\Users\DATA\gnirehtet`. A esos teléfonos se les vuelve a encender el Wi-Fi para que no se queden sin internet.
  - adb: se quitan los túneles de video de las pantallas y del lector de pantalla, también los que quedaron de una ventana cerrada a la fuerza.
  - Tarda unos segundos (la ventana se oculta mientras tanto). Cada cierre deja una línea en `logs\cierre.log` con cuántos túneles cerró. Si adb está colgado, solo se cierra lo del PC.
- Abrir la ventana nunca apaga el Wi-Fi por sí sola: solo lo hace el botón.
- Con internet por USB, "Activar ADB por Wi-Fi" no sirve (los teléfonos no tienen Wi-Fi).

## Nombres de los teléfonos

En **Teléfonos**, selecciona un dispositivo y pulsa **Cambiar nombre…**. También puedes hacer doble clic en su fila o pulsar **F2**. El nombre admite hasta 60 caracteres; al dejarlo vacío se vuelve a mostrar la serie en la lista.

El nombre se guarda en `config.json` (`device_names`) y se recuerda aunque el dispositivo se desconecte o cierres la aplicación. Se muestra en la lista, el nombre bajo la pantalla y los registros/resultados nuevos. Al seleccionar una fila se sigue mostrando su serie completa. Los grupos, macros y órdenes ADB mantienen la serie del dispositivo como identificador.

## Grupos

En la pestaña **Teléfonos**, el recuadro **Grupos** guarda conjuntos de teléfonos con nombre, por ejemplo "Samsung S9" o "Cuentas nuevas".

- **Nuevo con la selección…**: selecciona teléfonos (en la lista o con clic derecho en las pantallas) y ponle nombre al grupo.
- **Seleccionar grupo**: marca los teléfonos conectados de ese grupo. A partir de ahí, todo lo que actúa sobre los seleccionados (repetir gestos, macros, APK, archivos, consola, captura…) va a ese grupo.
- **Añadir seleccionados** / **Quitar seleccionados** cambian el grupo elegido. **Renombrar…** y **Borrar grupo** no tocan los teléfonos.
- La columna **Grupos** de la lista muestra a qué grupos pertenece cada teléfono. Uno puede estar en varios, y sigue en el grupo aunque se desconecte.

Los grupos se guardan en `grupos.json`, junto a `app.py` (se puede cambiar con `groups_file` en `config.json`).

## Macros y tareas programadas

**Grabar.** En la pestaña **Macros** pulsa **● Grabar** y haz lo de siempre en las pantallas: toques, pulsaciones largas, deslizamientos y rueda. También se graban las teclas y el texto de la pestaña Control y "Abrir una app" de la pestaña Archivos. Pulsa **■ Detener y guardar** y ponle nombre. Mientras grabas, el título de la ventana muestra "● grabando macro".

- Se graba el gesto del teléfono que tocas, una vez, aunque esté activado "Repetir en todos los seleccionados".
- Las posiciones se guardan como fracción de la pantalla, así la macro sirve en teléfonos con otra resolución. Si giraste el teléfono, cada paso recuerda si estaba en horizontal.
- Cada paso guarda la pausa que hubo antes de él (como máximo 5 minutos). La espera antes del primer paso se recorta a 2 s.
- El texto queda escrito en el archivo de la macro: no grabes contraseñas.

**Reproducir.** Elige la macro y pulsa **▶ Reproducir en seleccionados** (o doble clic). Sin selección se reproduce en todos los conectados. Cada paso se hace a la vez en todos los teléfonos. Puedes fijar cuántas veces se repite, la pausa entre repeticiones y la velocidad (0.5× a 4×). **■ Detener todo** corta después del paso en curso. Si un paso falla en un teléfono, se anota en el Registro y la macro sigue.

**Modo verificado** (interruptor arriba en la pestaña Macros; se recuerda en `config.json` como `verified_macros`). Activado:

- **Al grabar**, antes de cada toque se lee la pantalla del teléfono (uiautomator, 1-2 s) y se guarda qué botón había bajo el dedo: su texto, descripción e id. Al detener, se guarda también una huella de la pantalla final. El toque llega al teléfono después de esa lectura, así que se nota un poco de retraso. Las macros grabadas así llevan ✓ en la columna Pasos.
- **Al reproducir**, cada teléfono va a su ritmo. En cada toque busca el mismo botón (por texto o descripción; por id solo si no tenía texto), espera hasta 15 s a que aparezca y lo toca donde esté en ese teléfono. Si aparece un aviso con "Ahora no", "Cerrar", "Omitir"… lo cierra (hasta 2 por paso). Al final compara la pantalla con la grabada. Si algo no cuadra, ese teléfono se detiene en ese paso y los demás siguen.
- **Informe** en el Registro: cuántos lo completaron y, por cada fallo, el paso y el motivo. Las capturas de los fallos y un `informe.txt` quedan en `capturas\verificacion_<fecha>\`.
- El botón se busca por su nombre, así que una macro grabada en un teléfono en español falla en los que están en inglés ("Conexiones" ≠ "Connections"). Graba una por idioma.
- Las tareas programadas usan el mismo interruptor. Las macros grabadas sin el modo se reproducen a ciegas aunque esté activado, y apagado todo funciona como siempre.

**Tareas programadas.** **Nueva…** abre un diálogo con la macro, la hora (HH:MM), los días (ninguno marcado = todos), las repeticiones, la pausa, la velocidad y los teléfonos: todos los conectados a esa hora o una lista fija (botón "Usar la selección actual"). La columna Estado muestra la próxima ejecución y el resultado de la última. También puedes usar **Ejecutar ahora**, **Activar / pausar**, **Detener** y **Borrar**.

- Una tarea corre una vez por día, solo con la ventana abierta y dentro de los 10 minutos siguientes a su hora. Si el PC estaba apagado, ese día se salta y no corre tarde.
- Si la ejecución anterior sigue en curso, la nueva se salta. Los teléfonos de la lista que no estén conectados se anotan en el Registro.

Las macros se guardan como JSON en `macros\` (`macro_dir` en `config.json`). Las tareas, desde el 3-12-2026, en `programacion.json` junto a `app.py`, con los Horarios de Scripts (`programacion_file` en `config.json`; ver "Programación" más abajo). Si `programacion.json` está dañado, la ventana lo aparta como `programacion.json.dañado-<fecha>`, avisa y empieza con la lista vacía; una tarea suelta que no se puede leer se conserva tal cual en el archivo. Formato de un paso:

```json
{"tipo": "deslizar", "x1": 0.5, "y1": 0.8, "x2": 0.5, "y2": 0.2, "ms": 300, "horizontal": false, "espera": 1.4}
```

Tipos: `tocar` (x, y), `mantener` (x, y, ms), `deslizar`, `tecla` (`tecla`: atras, inicio, recientes… o KEYCODE_…), `texto` (`texto`) y `app` (`paquete`).

## Scripts (sin Claude)

La pestaña **Scripts** corre archivos `.py` de la carpeta `scripts/` en los teléfonos seleccionados, uno a la vez o todos en paralelo. No usan Claude ni la API: cada script hace exactamente lo que dice su archivo. Muestran el avance en el Registro y al final dejan una tabla de resultados, que se puede copiar a Excel.

- El motor está en `core/motor.py`. Cada script recibe un objeto `tel` con funciones para buscar elementos de la pantalla (uiautomator), esperar a que aparezcan, tocar, escribir, deslizar y guardar capturas. La guía para escribir scripts está en `scripts/LEEME.md`.
- Para el laboratorio, la app **Feed de Práctica** (`apps/feed_practica/`) es una red social de mentira, sin internet ni cuentas reales. Sirve para practicar la ronda de me gusta y repost con `scripts/ronda_feed_practica.py`. Cómo compilarla está en `apps/feed_practica/LEEME.md`.
- **Detener** corta el script en la siguiente acción. Si un script falla, se guarda una captura de la pantalla en `capturas/`.

## Mejoras de Scripts

Scripts permite guardar la configuración de cada rutina, validar los teléfonos, consultar el progreso por pasos y repetir solo los fallidos. En **Repetición y teléfonos** se puede ejecutar una vez, una cantidad de ciclos o de forma continua hasta **Detener**, con una pausa entre ciclos. Los teléfonos que fallen se apartan de los siguientes ciclos.

**Historial** conserva ejecuciones y resultados exportables; **Horarios** programa rutinas con sus parámetros y teléfonos. Las tareas requieren esta ventana abierta y usan la hora local del PC. El botón Detener permanece visible al desplazar el formulario. Más detalles en `scripts/LEEME.md`.

**Historial** (3-12-2026): columnas Rutina, Inicio, Perfil o cuentas, Estado, Teléfonos y Resultado (en la Ronda completa, ✓/✗/– por etapa). Se filtra con **Buscar**, **Estado** y **Rutina**. **Ver detalle** lo muestra en texto (parámetros con su nombre legible, teléfonos con error y su motivo); el JSON sigue en el botón «Datos técnicos (JSON)». Lo que se guarda en `logs/scripts/` no cambia.

**Ronda completa con varios perfiles** (3-12-2026): en «Perfil» se pueden escribir varios separados por coma, por ejemplo `santiago, neofitafer`. Se hacen uno tras otro: las etapas elegidas del primer perfil en todos los teléfonos, luego las del segundo, y así hasta 20. Con varios perfiles, cada etapa lleva delante su perfil («santiago · Ronda Instagram») y «Instagram/Facebook (opcional)» deben quedar vacíos. Un perfil repetido, o dos nombres de la misma cuenta, dan error antes de empezar. Con un solo perfil todo funciona como antes. Claude acepta la misma lista en `ronda_completa` y `programar_ronda`.

**Sin sesión en la Ronda completa** (4-12-2026): un teléfono con la app instalada pero sin cuenta abierta no cuenta como error. Se salta las demás etapas de esa app («sin sesión en la app de «…»: se salta»), y el detalle del Historial lo cuenta aparte («1 sin sesión»). Las demás correcciones de ese día (pausa del reel, Facebook nuevo, nombres repetidos en el envío, cuenta abierta en dos teléfonos) están en `scripts/LEEME.md`, «Correcciones del 4-12-2026».

**Programación** (botón en Scripts, o «Ver toda la programación (Macros y Scripts)…» en Macros): una sola lista con las tareas de Macros y los Horarios de Scripts, ordenada por la próxima vez que corren. Doble clic o **Editar…** abre su editor de siempre. Las dos listas se guardan juntas en `programacion.json`; la primera vez que se abre la ventana se pasan solas desde `tareas.json` (queda como `tareas.json.migrado-<fecha>`) y desde `scripts_config.json` (se guarda una copia `scripts_config.json.migrado-<fecha>` y se queda solo con las configuraciones guardadas). El Registro dice qué se pasó.

## Asistente con la API de Claude

La sub-pestaña **Chat** de la sección **Claude** es un chat dentro de la ventana. Claude (modelo `claude-opus-5-5`) ve las pantallas con capturas, lee los botones con uiautomator y toca, desliza o escribe con las mismas herramientas del servidor MCP. No hace falta Claude Code.

1. Crea una clave de API en [console.anthropic.com](https://console.anthropic.com) → API Keys. Empieza por `sk-ant-`.
2. Pégala en Claude → Chat y pulsa **Guardar**. Se guarda cifrada en el Administrador de credenciales de Windows, no en un archivo. **Borrar** la quita. También sirve la variable de entorno `ANTHROPIC_API_KEY`.
3. Escribe lo que quieres, por ejemplo "abre Ajustes en el teléfono RFCN104YL0H y dime la versión de Android", y pulsa Enter.

- Cada herramienta que usa Claude aparece en gris en el chat y en Claude → Actividad. Respeta los mismos permisos que Claude Code (ver "Permisos de Claude").
- **Detener** corta después de la acción en curso: si Claude había pedido varias herramientas en la misma respuesta, las que faltan ya no se hacen y Claude recibe «No se hizo: el usuario pulsó Detener.». **Nueva conversación** borra el historial.
- El chat muestra el costo aproximado de la conversación. Cada captura que Claude mira cuesta tokens, así que tareas concretas en pocos teléfonos salen más baratas.
- Si un filtro de seguridad rechaza una petición, la API la repite sola con el modelo de respaldo que elige Anthropic (`fallbacks: "default"`).
- En tareas largas, el asistente borra del historial las capturas viejas (deja las 3 últimas) para no llenar el contexto.
- El botón «▶ Ronda Instagram…» se retiró el 3-12-2026: la ronda se hace desde Scripts, o pidiéndole a Claude la Ronda completa.

El código está en `core/assistant.py`: bucle de herramientas sobre la API de mensajes, con caché de prompt y esfuerzo `medium`. Las herramientas salen del catálogo `core/herramientas.py`.

### Permisos de Claude

En Claude → **Permisos** hay tres interruptores. Valen para Claude Code y para el Chat, y se guardan en `config.json` al cambiarlos (`claude_control`, `claude_admin`, `claude_rutinas`):

| Interruptor | Al abrir la ventana por primera vez | Qué deja hacer |
| --- | --- | --- |
| Permitir que Claude maneje los teléfonos | activado | Ver pantallas, tocar, deslizar, escribir, abrir apps, ver cómo va una rutina y detenerla |
| Permitir también instalar APK, enviar archivos y comandos shell | apagado | `instalar_apk`, `enviar_archivo`, `comando_shell` |
| Permitir que Claude lance y programe rutinas (Ronda completa) | apagado | `ronda_completa`, `programar_ronda`, `borrar_ronda_programada`, `guardar_perfil_ronda` |

Sin el tercero, Claude recibe «hay que marcar 'Permitir que Claude lance y programe rutinas'…» y no se lanza nada.

**Teléfonos ocupados.** Mientras una rutina de Scripts, una macro o una tarea programada usa un teléfono, los toques, deslizamientos, teclas y textos de Claude no se hacen en ese teléfono: se hacen en los demás, la respuesta dice en cuáles no se hizo y el Registro lo anota con «Aviso:». Si todos los teléfonos pedidos están ocupados, Claude recibe un error. Lo que haces tú en las pantallas no se bloquea. Tampoco se lanza una rutina, macro o tarea en teléfonos que ya usa otra: se salta esos y lo avisa.

**Toques de Claude.** Cada toque, deslizamiento, tecla o texto de Claude espera a llegar al teléfono (hasta 2 minutos) antes de responder, así la captura siguiente ya muestra el resultado.

## Conectar Claude Code

1. Abre la ventana: el puente para Claude arranca solo.
2. En Claude → **Permisos**, pulsa "Copiar orden" y pégala en una terminal con Claude Code. Queda así:

    ```
    claude mcp add logincontrol -- "C:\ruta\.venv\Scripts\python.exe" "C:\ruta\mcp_server.py"
    ```

   Para Claude Desktop, añade lo mismo en `claude_desktop_config.json`, en `mcpServers`.
3. Pídele a Claude, por ejemplo: "abre Ajustes en todos los teléfonos y dime qué versión de Android tienen".

Herramientas que recibe Claude: `listar_telefonos`, `captura_pantalla`, `elementos_pantalla` (árbol de uiautomator con coordenadas), `tocar`, `deslizar`, `pulsacion_larga`, `tecla`, `escribir_texto`, `abrir_app`, `listar_apps` y `espejar_pantallas`, más las de la Ronda completa (ver cómo va, detenerla, perfiles). Las que piden un permiso extra están en "Permisos de Claude".

Todas salen de un solo catálogo, `core/herramientas.py`: nombre, descripción, parámetros, permiso y forma de la respuesta. De ahí las sacan el servidor MCP, el puente y el Chat, así no se desincronizan. El servidor que registra Claude Code en este PC (`C:\Users\DATA\Downloads\controlbot\mcp_server.py`) ya solo arranca el `mcp_server.py` de esta carpeta: no hace falta volver a registrarlo, basta con reiniciar Claude Code.

### Seguridad

El análisis de Panda encontró su API abierta a toda la red sin contraseña, telemetría cada 2 horas y reglas de firewall añadidas por el instalador. Aquí:

- El puente escucha solo en `127.0.0.1` y exige un token aleatorio por sesión, guardado en `%USERPROFILE%\.logincontrol\bridge.json`. Se borra al cerrar la ventana.
- No hay telemetría, cuentas ni conexiones a internet. Tampoco se toca el firewall.
- Claude solo actúa con la ventana abierta y el interruptor activado. Cada acción queda registrada en Claude → Actividad.
- ADB por Wi-Fi no va cifrado: úsalo solo en una red de confianza.

## Ajustes

Crea un `config.json` junto a `app.py` con solo lo que quieras cambiar (los valores por defecto están en `core/config.py`):

```json
{
  "grid_max_size": 360,
  "grid_max_fps": 8,
  "grid_bit_rate": "600K",
  "auto_start_screens": false,
  "scrcpy_path": "D:\\scrcpy\\scrcpy.exe"
}
```

Con muchos teléfonos, bajar `grid_max_size` y `grid_max_fps` reduce el uso de CPU y de USB. `auto_start_screens: false` hace que las pantallas solo se muestren al pulsar "Ver pantallas".

## Estructura

```
app.py            ventana (Tkinter): arranque, construcción, cola de eventos, Registro y cierre
core/ui_*.py      el resto de la ventana, por área (3-12-2026): ui_telefonos, ui_control, ui_macros,
                  ui_claude, ui_archivos_red, ui_pantallas (cuadrícula), ui_usb_rotacion, ui_estado
                  (cabecera y Registro); ui_comun = imports y constantes que comparten
core/ui_scripts.py, core/ui_script_tools.py  pestaña Scripts, Historial y Horarios
mcp_server.py     servidor MCP para Claude; reenvía al puente de la ventana
core/herramientas.py catálogo único de las herramientas de Claude (MCP, puente y Chat), con su permiso
core/ocupacion.py qué teléfonos usa cada rutina, macro o tarea (para no pisarse con Claude ni entre ellas)
core/programacion.py programacion.json (tareas de Macros + Horarios de Scripts) y la lista de Programación
core/historial.py textos del Historial de Scripts: perfil, resultado por etapa, filtros y detalle
core/adb.py       adb: varios servidores, dispositivos, capturas, shell persistente para toques, texto, Wi-Fi
core/stream.py    video de cada teléfono: servidor scrcpy en el teléfono + decodificación FFmpeg (PyAV)
core/controller.py operaciones en lote y escalado de coordenadas entre pantallas
core/netscan.py   escaneo de red local
core/bridge.py    API local con token para Claude (la usan el servidor MCP y el asistente)
core/assistant.py asistente con la API de Claude: herramientas, bucle y costo
core/macros.py    grabar gestos, guardar macros (JSON) y reproducirlas en varios teléfonos
core/scheduler.py tareas programadas: hora, días, repeticiones; hilo que las lanza
core/groups.py    grupos de teléfonos con nombre (grupos.json)
core/verify.py    modo verificado: buscar el botón grabado en cada teléfono, comprobar y dar informe
core/eventos.py   cola de eventos de la ventana atendida por tramos (3-12-2026)
core/secuencia.py rutinas por etapas (Ronda completa); core/ronda_claude.py: lo que Claude pide a Scripts
core/indicadores.py textos de «En curso», «lanzada por» y a cuántos teléfonos va cada botón (3-12-2026)
core/registro.py  Registro de actividad: líneas con origen, filtro y errores sin leer (3-12-2026)
```

## Pruebas

Todas las pruebas sin teléfonos, con el mismo Python que usa la ventana (`.venv-local-<PC>`, el de `iniciar.bat`):

```
.preparacion-pruebas\herramientas\probar_todo.bat
```

Hace las pruebas de `tests\` y las tres baterías de las rondas y del envío, y termina con «TODO CORRECTO» o con las que fallaron. `.venv` no tiene `uiautomator2`: con él, las 2 pruebas del lector en vivo se saltan y lo dicen. `tests\test_herramientas.py` comprueba que las 22 herramientas de Claude conservan nombre, parámetros, valores por defecto y permiso.

### Mejoras de estabilidad del 3-12-2026 (auditoría, puntos 1 a 8)

Ninguna cambia lo que hace la ventana ni las herramientas de Claude:
1. **Pantallas en vivo:** un cerrojo evita que la ventana y Claude («espejar») dejen una pantalla duplicada encendida.
2. **Cola de eventos:** se atiende por tramos de 50 ms y junta los avisos de progreso repetidos de un mismo teléfono, para que la ventana se siga redibujando con muchos teléfonos.
3. **Video:** cada pantalla reduce su video al tamaño de su celda en su propio hilo; la interfaz solo lo pega. El resultado es el mismo.
4. **`config.json` dañado:** se aparta una copia (`config.json.dañado-…`), la ventana arranca con los ajustes iniciales y avisa. Antes no arrancaba.
5. **Sin esperas a adb en la interfaz:** un toque en una pantalla usa el último tamaño conocido; el real se lee en segundo plano. El historial de Scripts se abre al momento y carga en segundo plano.
6. **Internet por USB:** ya no se queda «ocupado» para siempre tras un error inesperado.
7. **Transferencias:** instalar APK y enviar archivos tienen su propio grupo de hilos y no ocupan el de las demás acciones.
8. **Pruebas:** las 13 que fallaban eran de versiones anteriores de la ronda y ahora piden lo que hace hoy. Hay pruebas nuevas (`test_auditoria.py`, `test_cuadricula.py`) y una que comprueba que las herramientas de Claude coinciden en los dos `mcp_server.py`, el puente y el asistente.

### Interfaz más clara del 3-12-2026 (auditoría, puntos 11 a 15)

Solo cambia lo que se ve: las herramientas de Claude, sus parámetros y sus respuestas siguen igual, y las claves de los parámetros de los scripts no cambian.
11. **«En curso» en la cabecera:** debajo de los botones de arriba se ve qué corre (rutina de Scripts con etapa o ciclo y %, quién la lanzó, macros, tareas programadas, «Validar ahora») y, a la derecha, la última orden de Claude y hace cuánto. **■ Detener** usa las mismas paradas de siempre: el Detener de Scripts y el de Macros.
12. **Scripts:** bajo el selector, «▶ En curso · lanzada por Claude / el horario «…» / ti a las HH:MM». Si arriba está elegida otra rutina, dice cuál corre. Mientras corre, ese aviso ocupa el sitio de la descripción; al terminar queda «Última ejecución … HH:MM–HH:MM».
13. **Parámetros con nombre y secciones:** cada script puede tener `ETIQUETAS` (clave → nombre legible) y `SECCIONES` (título → claves). Sin ellos se ve como antes. Las rondas, el envío de mensaje y la Ronda completa ya los traen.
14. **Cuántos teléfonos:** los botones dicen a cuántos van («Instalar APK en todos (39)…», «Ver pantallas (3)», «▶ Ejecutar en 2 seleccionados»), y Teléfonos explica qué pasa sin selección.
15. **Registro:** visible al abrir, con filtro (Todo, Errores, Claude, Scripts) y «⚠ N errores sin leer», que lleva a los errores. «Ocultar» se recuerda (`registro_visible` en `config.json`). En una pantalla de 1080 px al 125 %, el Registro visible deja la tabla de Seguimiento en 1 fila; oculto, en 3.

El texto de los avisos está en `core/indicadores.py` y el Registro en `core/registro.py`, sin widgets; las pruebas, en `tests\test_interfaz.py`.

### Orden, catálogo y protecciones del 3-12-2026 (auditoría, puntos 9, 10 y 16 a 25)

Los nombres, parámetros y respuestas de las herramientas de Claude no cambian. Los puntos 19 a 25 cambian cómo se comporta la ventana; se aprobaron uno por uno.
9. **Un solo catálogo de herramientas** (`core/herramientas.py`). El `mcp_server.py` de controlbot ya solo arranca el de esta carpeta.
10. **`app.py` repartido** en `core/ui_*.py` por área, con el mismo código (comprobado función por función).
16. **Navegación por uso:** Teléfonos y Control; Scripts, Macros y Claude; Archivos, Red y Consola. El antiguo «Asistente» pasa a Claude → Chat.
17. **Programación:** una sola vista con las tareas de Macros y los Horarios de Scripts (ver "Mejoras de Scripts").
18. **Historial más legible:** perfil, resultado por etapa, filtros y detalle en texto.
19. **Teléfonos ocupados:** Claude no toca teléfonos que usa una rutina, macro o tarea, y avisa; las rutinas, macros y tareas no se pisan entre ellas. Lo que haces tú no se bloquea.
20. **Los toques de Claude esperan a llegar** al teléfono antes de responder.
21. **Permisos recordados** en `config.json`, y uno nuevo para lanzar y programar rutinas, apagado de entrada (ver "Permisos de Claude").
22. **adb no se reinicia a mitad de una rutina:** si se cuelga mientras corre algo, el Registro avisa y se reinicia al terminar (o con **Reiniciar ADB** en Teléfonos).
23. **Fuera el botón «▶ Ronda Instagram…»** del Asistente (y sus claves `ronda_instagram_*` de `config.json`).
24. **Detener en el Chat** corta también las herramientas que Claude había pedido en la misma respuesta.
25. **`programacion.json`:** tareas de Macros y Horarios de Scripts en un solo archivo, con migración automática.

La copia de los archivos de antes está en `.preparacion-pruebas\respaldo_auditoria_9a25\`.

## Próximas fases

Siguen los modos y funciones del análisis, en orden de esfuerzo:

1. ~~Grabar y reproducir acciones y lista de tareas con hora y repeticiones~~: hecho (pestaña Macros).
2. **Distribución de texto y archivos distintos por teléfono** y frases rápidas.
3. **USB sin modo desarrollador**: scrcpy ya trae `--otg` (teclado y ratón HID por AOA, sin video). Con video, como Panda, hace falta una app propia de accesorio USB.
4. **Wi-Fi sin ADB con app asistente**: una app Android con MediaProjection y accesibilidad que se conecte al PC. Si se hace, debe usar un canal con autenticación y cifrado, y no aceptar órdenes de otras apps (los dos fallos que encontró el análisis).
5. **Control por el canal de scrcpy** en vez de `adb shell input`: toques con menos retraso, como hace Panda.
6. **Interfaz Tauri**, si Tkinter se queda corto con más teléfonos.
7. **Root con Magisk**: el análisis lo usa para un servicio ADB permanente e invisible. Si se añade, que sea visible y fácil de quitar.
