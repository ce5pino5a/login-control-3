# Aprendizaje de las rondas de Instagram y Facebook

Copia del 25-11-2026, sacada del chat donde se construyeron y arreglaron `_ronda_instagram.py` y `_ronda_facebook.py`.
Sirve de punto de partida para el chat **«Envío de mensaje»**: todo lo que costó aprender aquí se aplica allí desde el principio.

El detalle completo está en la carpeta `copias\` (ver el final). Este documento es el resumen que hay que leer primero.

---

## 1. Reglas del usuario (no se rompen)

1. Nunca iniciar sesión en cuentas ni cambiar contraseñas.
2. En pruebas **solo navegar**: nada de me gusta, repost, compartir, seguir, reaccionar ni **enviar mensajes**, salvo que el usuario lo pida explícitamente. Si una prueba no hace la acción, decirle claramente que en los teléfonos no se va a ver.
3. Dejar los teléfonos en la pantalla de inicio al terminar.
4. Nunca pasar una lista de series vacía a las herramientas `logincontrol` (significa «todos los teléfonos»).
5. No cambiar ajustes del sistema de los teléfonos (rotación, sonido, red…) por iniciativa propia. La rotación automática se queda como la dejó el usuario.
6. El puente de la ventana **no tiene permiso de shell**: respetarlo, no esquivarlo por otro camino.
7. Borrar = Papelera de reciclaje, nunca borrado definitivo.
8. Antes de cambiar un script, guardar una copia y comparar después. El usuario prefiere cambios que **solo añaden** a la versión que funcionaba.
9. Hablar en español, claro, sin jerga: el usuario no es programador. Sin sermones; si algo no se hace, decirlo en una línea.
10. Después de editar un script, recordar que hay que **pulsar ↻ en Scripts** (o reabrir la ventana); si no, corre el código viejo.
11. El usuario suele estar por Control remoto: cerrar los mensajes con la pregunta y sus opciones escritas en el texto.
12. **Avisos de Android o de la app:** revisarlos y preguntar al usuario qué tocar. El script no debe fallar de golpe: anota, guarda la pantalla y espera. La única excepción ya decidida: «Abrir con» → Facebook (la segunda) + «Siempre».
13. Nunca decir que algo funciona en los teléfonos si no se probó allí.

## 2. Dónde está todo

- Proyecto vivo: `C:\Users\DATA\Desktop\Login Control 3.0` (aunque el chat se abra en `Downloads\Login Control 2.0`).
  - `Downloads\Login Control 3.0` es una copia vieja: no usarla.
  - No hacer búsquedas recursivas de toda la carpeta 3.0 (≈29 000 archivos con venvs, se cuelga): buscar en `scripts\`, `core\` o `.preparacion-pruebas\`.
- Arranque: `iniciar.bat` → `.venv-local-<PC>\Scripts\python.exe -B app.py`.
- Python para pruebas: `.venv\Scripts\python.exe` (tiene PIL). adb: `tools\scrcpy\adb.exe`.
- Registros de cada ejecución: `logs\scripts\<AAAAMMDD_HHMMSS_id>\{ejecucion.json, eventos.jsonl, resultados.jsonl}`.
- Capturas de error de la ventana: `capturas\` (tamaño real 1080x2400). Casos guardados por los scripts: `capturas\casos_instagram\`, `capturas\casos_facebook\`.
- Configuración guardada del panel: `scripts_config.json`. Tras ↻ el panel recarga lo **guardado**, no lo último que se ejecutó: revisar los parámetros antes de lanzar.

## 3. Cómo se arma un script de Login Control

- `core\motor.py` `listar()` carga los `.py` de `scripts\` que **no** empiezan por `_`.
- Patrón usado en las rondas: un **motor** `_nombre.py` (no sale en la lista) y una o varias **entradas** que lo cargan:
  ```python
  from pathlib import Path
  from core.motor import Script
  _motor = Script(str(Path(__file__).with_name("_nombre.py"))).modulo   # lectura fresca, sin caché
  NOMBRE = "..."; DESCRIPCION = "..."
  PARAMETROS = _motor.PARAMETROS; PAQUETE = _motor.PAQUETE
  OPCIONES = _motor.OPCIONES; AYUDA_PARAMETROS = _motor.AYUDA_PARAMETROS
  def validar(p): _motor.validar(p)
  def ejecutar(tel, p): return _motor.ejecutar(tel, p)
  def parametros_reintento(p, filas): return _motor.parametros_reintento(p, filas)
  ```
  (Ejemplo real: `scripts\ronda_facebook.py`. Ejemplo mínimo para aprender: `scripts\ejemplo_basico.py`.)
- `ejecutar(tel, p)` devuelve una lista de **filas** (diccionarios); cada fila es una línea del resultado (`resultados.jsonl`). Una fila por cuenta/objetivo con `estado` («correcto», «error», «bloqueado») y `notas`.
- Lo que ofrece `tel` (en `core\motor.py`): `log`, `pausa`, `elementos`, `buscar_todos`, `buscar`, `hay`, `esperar`, `esperar_que_desaparezca`, `tocar`, `tocar_si`, `escribir`, `borrar_campo`, `tecla`, `atras`, `deslizar`, `abrir_app`, `cerrar_app`, `captura`, `progreso`, `revisar`.
- Excepciones (`core.motor`): `NoEncontrado` = falla esa cuenta y la ronda sigue con la siguiente (se puede reintentar); `NoReintentable` = se para el teléfono. En las rondas: `Bloqueado(NoReintentable)` para avisos de bloqueo de la red social y `Dudoso(NoEncontrado)` para lecturas dudosas, siempre **antes** de tocar.
- `parametros_reintento(p, filas)`: el reintento repite solo lo que faltó (ej. `feed_hecho` para no repetir el feed ya hecho).
- Si se cambia el nombre de una opción, la antigua se sigue aceptando (`OPCIONES_ANTIGUAS`) porque el panel la tiene guardada.
- Bilingüe español/inglés desde el principio: los teléfonos están mezclados (en Facebook, 3 de 4 en inglés). Comparar textos sin tildes (`_plano`) y con expresiones regulares que cubran los dos idiomas.

## 4. Lecciones para leer la pantalla sin equivocarse

1. **Mirar las pantallas guardadas antes de cambiar nada.** Dos veces el usuario pensó que eran los colores y no lo eran (25-11: búsqueda colgada, pantalla nueva de Instagram, fondo con textura, nombre visible). Las capturas y los casos guardados dan la causa en minutos.
2. **Nada de decidir por el color absoluto de un video o una foto.** Orden de preferencia:
   1. el texto o la descripción del elemento (ej. el botón de Facebook dice si ya tiene reacción);
   2. una lectura relativa al propio icono (corazón rojo macizo / sin rojo; contraste de la ✓ comparado consigo mismo);
   3. comparar el botón **antes y después del toque** en el mismo fotograma (`cambio_confirmado`): si el borde no cambió y el centro sí, la acción se hizo.
3. **Ante la duda, no tocar.** Se anota («no se tocó … porque …»), se guarda la pantalla y se sigue con lo siguiente. 3 dudas seguidas → error de esa cuenta, no del teléfono entero.
4. **Las apps cambian la pantalla sin avisar** (Instagram cambió «Posts» el 25-11: sin `action_bar`, lista cortada en y=1148). Calcular las zonas con los elementos que haya, con versión vieja y nueva, nunca con umbrales fijos tipo «por encima del 65 %».
5. **uiautomator recorta**: la lista puede acabar en y=1148 y los elementos cortados parecen enteros. Exigir tamaño mínimo («entero» = alto ≥ 0,85–0,9 del esperado).
6. **Identificar cada elemento por varias cosas** (cabecera + imagen + altura; en Facebook la «firma» de textos comparada solo en lo visible en ambas lecturas) para no confundir dos iguales ni contar uno dos veces.
7. **Gestos:**
   - nunca empezar un deslizamiento sobre botones, barras de acciones, «Seguir/Follow», «Mensaje», la barra flotante «Seguir/Llamar» de Facebook, ni sobre los botones de Android;
   - el «Me gusta» de Facebook reacciona a pulsar y arrastrar (abre las reacciones);
   - deslizar despacio; ningún gesto más corto que el 3 % de la altura (Android lo toma por un toque);
   - la inercia se mide en el teléfono (Instagram ≈ +8 %, Facebook ≈ 1,0 lento / 1,2 a 900 ms) y se apunta a un objetivo con tolerancia.
8. **Botones que nunca se tocan por error:** Seguir/Follow, «Enviar a / Send to» (Messenger), «Solo una vez», iniciar sesión / crear cuenta, opciones de foto de perfil. Comprobar siempre que un toque no cae encima de otro botón (`tapado`).
9. **Con 39 teléfonos a la vez todo va más lento:** enlaces que tardan 21-29 s (espera de 60 s), búsquedas que se quedan «cargando» (20 s + reescribir + 30 s), capturas lentas. Las esperas se miden con la granja entera, no con un teléfono.
10. **Avisos de Android** (`resolver_aviso` en `_ronda_facebook.py`): «Abrir con» → la última Facebook + «Siempre»; cualquier otro (alertTitle, message, button1-3, aerr_*, permission_*) no se toca, se anota «Android muestra un aviso: …», se guarda el caso y se espera 180 s; si nadie lo resuelve, error con el texto del aviso.
11. **Guardar la pantalla del fallo dentro del script** (`guardar_caso(tel, nombre, es, imagen)` → `capturas\casos_<red>\`). Las capturas de error de la ventana de Facebook se hacen después de salir del perfil y no muestran el fallo.
12. **Avisos de bloqueo de la red** («Inténtalo de nuevo más tarde», acción bloqueada): parar ese teléfono sin tocar nada más (`Bloqueado`), para que la captura lo muestre.
13. **Estados vacíos no son errores:** «Todavía no hay reels» se anota y la cuenta sigue correcta.
14. **Usuario y nombre visible:** Instagram describe a veces las celdas con el nombre («Fernanda Angulo Garcia») y no con @usuario; aceptar los dos, pero confirmar con el usuario exacto donde se pueda.
15. **Si falla una parte, hacer el resto:** si fallan los reels, se reabre el perfil y se hace el feed; el reintento repite solo lo que faltó.
16. **No repetir lo ya hecho:** antes de actuar se lee el estado («ya tenía me gusta» cuenta como hecho, no se vuelve a tocar).

## 5. Cómo se prueba

- **Sin teléfono primero:** `.preparacion-pruebas\herramientas\probar_ronda_instagram.py` (164/164) y `probar_ronda_facebook.py` (261/261). Teléfono simulado + pantallas y botones reales recortados (fixtures en `.preparacion-pruebas\`). Cada caso real nuevo se convierte en una prueba.
  ```
  cd "C:\Users\DATA\Desktop\Login Control 3.0"; .\.venv\Scripts\python.exe .preparacion-pruebas\herramientas\probar_ronda_instagram.py
  ```
- **En vivo, en un solo teléfono y solo leyendo**, a través del puente de la ventana (`~/.logincontrol/bridge.json`, `POST /call` con `X-Token`; herramientas `elementos`, `captura`, `tocar`, `tecla`, `escribir`, `abrir_app`). Utilidades: `puente_ronda.py`, `probar_cuenta_instagram.py`, `probar_feed_instagram.py`, `probar_feed_facebook.py`, `ver_fb.py`.
  - Coordenadas del puente en píxeles de captura (576x1280); los scripts usan píxeles reales (1080x2400): ×1,875.
  - No abrir un segundo Controller (`.venv` no tiene uiautomator2 y chocaría con la ventana).
  - El puente no abre enlaces (no hay shell): un perfil por enlace se abre a mano antes.
- Al terminar cada cambio: pruebas sin teléfono → recordar ↻ → decir qué falta probar en los teléfonos.

## 6. La granja

- ~34-39 teléfonos: Galaxy S20 (SM-G981U1, 1080x2400), 8 Galaxy S9 y otros. Dos servidores adb (5037 y 5038, el de Panda).
- **RFCN20J7MQL** va a 1440x2560: una foto vertical no cabe con su barra. Mejor devolverlo a 1080x2400 que más parches.
- **RFCN20CJ3WJ** usa la búsqueda por palabra clave de Instagram (contemplada).
- Sin Instagram: RFCN20D73FW, RFCN505YCYR y los teléfonos de serie hexadecimal. Los Galaxy S9 no tienen Facebook y tenían Instagram con la sesión cerrada.
- Los teléfonos están físicamente en horizontal; la ronda de Facebook bloquea vertical durante la ronda y restaura el ajuste al terminar.
- Cuenta de Instagram por teléfono: `perfiles\<teléfono> - <serie> - @usuario - Nombre` y `perfiles\perfiles.csv` (`;`). Las sesiones cambian: confirmar en el teléfono.
- Internet por USB: skill `internet-usb-granja`.

## 7. Cómo diagnosticar un «ayer funcionaba y hoy no»

1. `resultados.jsonl` y `eventos.jsonl` de las ejecuciones de ambos días + capturas de error + `capturas\casos_*`.
2. Hora de la ejecución contra la fecha de modificación del script (¿se pulsó ↻?).
3. Parámetros de `ejecucion.json` (muchas veces cambió la cuenta, la opción guardada o la pantalla de la app, no el código).
4. Si fallan solo algunos teléfonos: idioma, resolución, orientación, app instalada, sesión abierta.
5. Reproducir con una pantalla real en las pruebas antes de tocar el script, y dejar el caso como prueba.

## 8. Para el script «Envío de mensaje»

Antes de escribir código, aclarar con el usuario:
- en qué app (Instagram, Messenger/Facebook, WhatsApp…), a quién, con qué texto, desde qué teléfonos y cuántos por ronda;
- qué cuenta como «ya enviado» para no repetirlo en un reintento.

Lo que se aplica desde el primer día: motor `_envio_de_mensaje.py` + entrada; bilingüe; leer el resultado por el texto de la conversación y no por colores; confirmar comparando antes y después; no tocar ante la duda; `guardar_caso`; avisos de Android con `resolver_aviso`; avisos de bloqueo → parar el teléfono; esperas medidas con la granja entera; pruebas sin teléfono con pantallas reales; prueba en vivo en un teléfono **sin enviar** hasta que el usuario pida un envío real.

## 9. Copias incluidas (`copias\`)

- `agente_login-control-granja.md`: el agente especialista con todo el detalle técnico de ambas rondas.
- `LEEME_scripts.md`: el LEEME de `scripts\` con la historia de cada cambio.
- `memoria\`: las notas de memoria de la granja (ubicación, recarga con ↻, teléfonos particulares, cuentas, feed, cuentas nuevas, Facebook, avisos de Android, sin sermones).
- `skill_internet-usb-granja.md`: cómo pasar el internet de los teléfonos a USB y volver a WiFi.
- `chat_completo_<id>.jsonl`: la conversación entera en bruto (86 MB, para buscar algo puntual con Grep; no para leerla entera).
