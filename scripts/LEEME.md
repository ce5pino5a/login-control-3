# Scripts de Login Control

Cada `.py` de esta carpeta aparece en la pestaña **Scripts**. Corren sin Claude: el script hace exactamente lo que está escrito en el archivo. Los archivos que empiezan por `_` no se listan, así que sirven para código compartido.

**Después de cambiar un script, pulsa ↻ junto al selector de Scripts o vuelve a abrir Login Control.** La ventana carga los scripts al abrirse y no vuelve a leerlos sola, así que sin ese paso se ejecuta la versión anterior. El 17 de noviembre de 2026 una ronda de 19 teléfonos usó así la versión que solo entendía Instagram en español y falló en todos.

## Para el laboratorio

1. Instala la app de práctica en los teléfonos: `apps/feed_practica/FeedPractica.apk`, desde la pestaña Archivos con «Instalar APK». Cómo compilarla está en `apps/feed_practica/LEEME.md`.
2. En la pestaña Scripts, elige un script, ajusta los parámetros y pulsa **Ejecutar**.

| Script | Para qué |
|---|---|
| `ejemplo_basico.py` | Primera clase: abrir, esperar, tocar, escribir y capturar. |
| `ver_elementos.py` | Muestra lo que ve uiautomator. Sirve para saber qué poner en `buscar` o `esperar`. |
| `ronda_feed_practica.py` | Ronda en Instagram real. El nombre antiguo se conserva; ya no es un script del laboratorio. |
| `ronda_instagram.py` | Ronda normal de Instagram: conserva los me gusta y reposts que añade. |
| `ronda_facebook.py` | Ronda normal de Facebook: me gusta y «Compartir ahora» en reels, y me gusta en las últimas publicaciones del perfil (ver «Ronda de Facebook»). |
| `ronda_facebook_prueba.py` | Ronda reversible de Facebook: retira sus me gusta y no publica nada. |
| `ronda_completa.py` | Ronda completa por etapas: Instagram → Facebook → Envío por Instagram → Envío por Facebook, a un perfil. Claude la lanza y la programa (ver «Ronda completa por etapas»). |

### Prueba en Instagram

Hay dos opciones independientes en Scripts:

- **Ronda Instagram** (`ronda_instagram.py`): añade las interacciones que faltan y las deja puestas.
- **Ronda Instagram (prueba reversible)** (`ronda_feed_practica.py`): añade y después retira únicamente las interacciones de la prueba.

Ambas comparten `_ronda_instagram.py`, que no aparece en la lista, y aceptan usuarios, @usuarios o enlaces a perfiles. Por defecto revisan un reel y las `posts_a_ver` publicaciones más recientes del feed. `incluir_feed` permite omitir esa rama. El modo queda fijado por la opción elegida; no hay que cambiar una casilla de reversión.

La casilla **ver reel completo**, disponible en ambas rondas y desactivada por defecto, espera a confirmar una vuelta completa de la barra de reproducción antes de hacer las interacciones. Si el video ya empezó, espera primero su reinicio y luego una vuelta completa. Después lo pausa y sigue con los me gusta, reposts y las pausas habituales. No afecta al feed ni al número de ciclos. **límite reel segundos** (600 por defecto, entre 10 y 3600) limita la espera total por reel; no representa la duración del video. Si no se reconoce la barra o no se confirma el final, informa un error y no cuenta el reel como completo. Detener cancela la espera y se intenta pausar el video. Esta detección visual depende de la barra gris de la versión de Instagram validada. El 5 de noviembre de 2026 se comprobó en el Z2466 una reproducción completa, la pausa posterior y el regreso al perfil, sin añadir interacciones; el resultado está en `.preparacion-pruebas/resultado_reproduccion_real.json`.

### Elegir reels y publicaciones

- **selección reels → Más recientes (orden del perfil):** usa las primeras celdas completas identificadas de la pestaña Reels, hasta `reels_por_cuenta`. Descarta fijados solo cuando Instagram los expone en accesibilidad; el orden del perfil no garantiza una fecha cronológica ni detecta todos los fijados.
- **selección reels → Al azar (visibles):** sortea posiciones sin repetir dentro de las celdas completas visibles de ese perfil. Respeta `reels_por_cuenta`. Si no hay suficientes visibles, informa el problema antes de comenzar; no busca por todo el perfil. Cada ciclo realiza un sorteo nuevo y puede volver a elegir contenido de otro ciclo.
- **selección posts → Las más recientes (me gusta a cada una)** (por defecto desde el 24-11-2026): abre la primera publicación sin fijar de la cuadrícula y baja por el feed de la cuenta dando me gusta a cada una de las `posts_a_ver` más recientes (1 a 30): fotos, carruseles, reels y colaboraciones. Solo me gusta, sin repost. Las que ya lo tienen no se tocan, pero cuentan. Lo dudoso no se toca y se anota. Si los reels de esa cuenta fallan, el feed se hace igual; un reintento repite solo los reels. La antigua **Primera publicación**, que solo miraba la primera celda y saltaba los reels aunque `posts_a_ver` valiera 20, ya no sale en la lista. Si quedó guardada, funciona igual que esta opción.
- **selección posts → Recorrer y elegir al azar:** abre la lista de publicaciones del perfil y baja automáticamente, con las pausas habituales. Intenta identificar `posts_a_ver` fotos distintas (5 por defecto, de 1 a 30). Después elige una al azar entre las identificadas que tengan me gusta y repost disponibles, vuelve a localizarla y ejecuta las interacciones únicamente en esa publicación. El número y el puesto elegido aparecen en los resultados. Si el perfil se termina o se alcanza el límite de desplazamientos, el sorteo se limita a las fotos realmente identificadas y se añade una nota. No es un sorteo de todo el perfil.

El recorrido de posts excluye videos, autores distintos, colaboraciones cuyo autor no coincida exactamente, fotos recortadas o sin controles suficientes. La cabecera y una huella visual de la foto, ignorando el cuadrante inferior izquierdo donde aparecen notas y avatares temporales, permiten reconocerla al volver; los contadores y las coordenadas antiguas no son su identidad. Fotos visualmente idénticas con la misma cabecera pueden contarse una sola vez. Si la elegida ya no puede identificarse, no toca otra en su lugar. La ronda normal añade solo las interacciones que faltan; la reversible retira sus propias adiciones. No se garantiza una interacción nueva cuando la publicación ya estaba marcada o Instagram no ofrece los controles.

La ronda reversible comprueba el estado antes de tocar y retira al terminar únicamente los me gusta y reposts que añadió en esa publicación. No quita interacciones anteriores. Los contadores de resultados muestran lo probado y cuántas reversiones se comprobaron. Si no puede confirmar una reversión, detiene ese teléfono y deja un aviso explícito.

Los selectores y la comprobación visual de los iconos se validaron con Instagram en español en el Z2466 y, en inglés, en un Galaxy S20 (ver «Idiomas»). Ante un estado visual ambiguo se detiene; otras versiones o temas pueden necesitar adaptación. Selecciona solo celdas completas visibles, en orden de fila y columna, y descarta reels identificados con otro autor. Solo desliza el perfil cuando la cuadrícula queda cortada por el borde inferior (ver «Búsqueda con sugerencias y pantallas bajas»); no recorre el perfil para completar N ni puede garantizar detectar fijados si Instagram no los expone en accesibilidad. La primera publicación se trata como la primera celda identificada, sin afirmar que sea cronológicamente la más reciente. No usa los contadores de visualizaciones como identidad de un reel.

### Cuenta personal y avisos de Instagram

Añadido el 17 de noviembre de 2026; la versión anterior está en `.preparacion-pruebas/respaldo_cuenta_personal/`.

- **cuenta propia** (opcional): tu usuario de Instagram. Antes de empezar se abre la pestaña Perfil y debe verse ese usuario en la barra superior. Si la sesión abierta es otra, o no se confirma en 10 s, ese teléfono no hace nada y no se reintenta. Vacío desactiva la comprobación. Comprobado el 17 de noviembre de 2026 en un Galaxy S20 con Instagram en inglés: el usuario sale en `action_bar_title`, hacia el 8 % de la altura, con dos espacios delante que se ignoran; acepta la sesión abierta y rechaza otra cuenta. Si falla con la sesión correcta, el error dice qué usuario se ve arriba; revisa esa pantalla con `ver_elementos.py`.
- **hacer repost** (activado por defecto): desactívalo para dar solo me gusta. Los reposts aparecen en la pestaña Reposteado del perfil que hace la ronda; incluso en la prueba reversible, el autor puede recibir la notificación.
- **Avisos de bloqueo**: se buscan sin tildes ni mayúsculas, en español y en inglés (acción bloqueada, inténtalo [de nuevo] más tarde, restringimos determinada actividad, limitamos la frecuencia, confirma que eres tú, actividad sospechosa o inusual, cuenta suspendida o inhabilitada, captcha). Se comprueban al abrir Instagram, justo después de cada toque de me gusta o repost y cuando falla algo dentro de una cuenta. Con un aviso en pantalla el teléfono queda `bloqueado`. Estas frases no se han comprobado en un bloqueo real; si aparece uno, guarda la pantalla con `ver_elementos.py` para completar la lista.
- **Toque sin confirmar**: si tras tocar Me gusta o Repost no se confirma el cambio, el teléfono queda `bloqueado` y se detiene: no pasa a la siguiente cuenta ni se reintenta. En la ronda reversible no se toca nada mientras haya un aviso en pantalla; queda como reversión pendiente para revisarla a mano.
- **Apertura del reel**: el toque que pausa el video es a ciegas (para que uiautomator pueda leer), así que solo se hace cuando las capturas confirman que el perfil ya no está en pantalla. Si en 6 s sigue el perfil, esa cuenta da error sin tocar nada más.

Para una cuenta personal: primero la ronda reversible, una sola cuenta de destino, **Una vez** y **Reintentos automáticos: 0**. Instagram en español o en inglés; para el feed, tema claro (con tema oscuro, la comprobación visual se detiene sin tocar).

### Idiomas

Las dos rondas reconocen Instagram en español y en inglés sin elegir nada. Los identificadores de los controles no cambian con el idioma; solo cambian estos textos:

| Qué | Español | Inglés |
|---|---|---|
| Pestaña de publicaciones | Vista de cuadrícula | Grid view |
| Tarjeta de la pestaña Reels | Reel de usuario. … | Reel by usuario. … |
| Celdas de la cuadrícula | Foto de …, 3 fotos de …, Reel de … | Photo by …, 7 photos by …, Reel by … |
| Botón del reel en pausa | Reproducir | Play |
| Aviso del primer repost | Reposteaste… · Cerrar | You reposted… · Close (supuesto, no visto) |

El 17 de noviembre de 2026 se recorrió en inglés, en el Galaxy S20 RFCN1040HHA y con el perfil warrieta.gomez, la ronda completa (búsqueda, reel, primera foto y recorrido al azar) con el me gusta y el repost sustituidos por una lectura de los controles: no se añadió ninguna interacción. Las pantallas están en `.preparacion-pruebas/ingles_*`. Sin probar en inglés: el aviso del primer repost y la descripción del botón Repost ya activado (si no se reconoce, esa publicación queda como «repost no disponible»). En español no había un teléfono conectado ese día; se comprobó con las pantallas guardadas del Z2466.

**Búsqueda de la cuenta:** las búsquedas recientes usan la misma fila que los resultados y Instagram las cambia mientras se escribe, así que un toque en ese momento se pierde. La ronda solo toca una fila quieta y, si el perfil no se abre y la lista sigue ahí, la vuelve a buscar hasta 3 veces (solo navegación).

### Búsqueda con sugerencias y pantallas bajas

Añadido el 17 de noviembre de 2026, después de una ronda en la granja que falló en todos los teléfonos. La versión anterior está en `.preparacion-pruebas/respaldo_busqueda_cuadricula/`.

- **Búsqueda con sugerencias**: en algunos teléfonos (RFCN20CJ3WJ), al escribir la cuenta, Instagram muestra una sugerencia de búsqueda con icono de lupa (`row_search_keyword_title`) en lugar de la fila de usuario.
  - La ronda toca la sugerencia, espera la página de resultados y abre el perfil desde la fila de usuario que aparece ahí.
  - Esa fila lleva al lado el botón Seguir/Siguiendo: si el centro de la fila cae sobre ese botón, la ronda no la toca.
  - Si salen las dos filas, usa la de usuario.
- **Cuadrícula cortada**: puede pasar en pantallas bajas o con biografías largas.
  - Si en la pestaña Reels o en la cuadrícula faltan celdas completas y las pestañas están en la mitad inferior de la pantalla, la ronda desliza el perfil una vez, despacio, para subir las pestañas hacia el 40 % de la altura, y vuelve a leer.
  - Si las pestañas acaban pegadas arriba, la primera fila podría quedar oculta: esa cuenta da error sin tocar ninguna celda.

Se comprobó el 17 de noviembre de 2026 sin añadir interacciones: el me gusta y el repost se sustituyeron por una lectura de los controles.
- En RFCN20CJ3WJ, con warrieta.gomez: búsqueda con sugerencias.
- En RFCN20J7MQL (pantalla de 1440x2560), con santiagoealcala y warrieta.gomez.

Las pantallas están en `.preparacion-pruebas/busqueda_RFCN20CJ3WJ_*` y `.preparacion-pruebas/cuadricula*_RFCN20J7MQL_*`.

**Límite de RFCN20J7MQL**: su pantalla está en 1440x2560, mientras que los demás S20 están en 1080x2400, y en ella una foto vertical no cabe entera junto con sus botones. Con santiagoealcala, «Recorrer y elegir al azar» no encontró fotos elegibles y no tocó nada. Con la misma resolución que los demás teléfonos, el problema desaparece.

### Pausa al final del reel y orden tras deslizar

Añadido el 17 de noviembre de 2026, después de una ronda en la que la segunda cuenta (santiagoealcala) fallaba en casi todos los teléfonos con «no apareció clips_pause_button… en 3 s». La versión anterior está en `.preparacion-pruebas/respaldo_pausa_orden/`.

- **El fallo no estaba en la búsqueda.** La cuenta se abría bien y su reel, de unos 2 min 40 s, se veía entero. Lo que fallaba era la pausa al terminar:
  - El script solo pausa si reconoce la barra de reproducción.
  - La barra se leía mal en casi la mitad de las capturas: el borde entre el avance y el resto sale suavizado (1 o 2 píxeles de gris intermedio) y ese gris no se admitía.
  - Si justo esa captura fallaba, el reel seguía sonando y la cuenta acababa en error.
- **Ahora:**
  - Se admite ese borde suavizado: la barra se leyó en 95 de 95 y en 93 de 93 capturas.
  - La pausa final prueba hasta 5 capturas antes de renunciar.
  - El reinicio del reel cuenta aunque falten lecturas durante 6 s.
- **Orden tras deslizar**: en RFCN205DNJE se elegía el tercer reel en lugar del primero. Ahora:
  - Antes de elegir, la ronda espera a que dos lecturas seguidas de la cuadrícula coincidan. La pestaña recién abierta puede estar cargando, y después de deslizar el perfil sigue moviéndose un momento.
  - Las celdas de una misma fila que llegan con unos píxeles de diferencia se ordenan por columnas.

Con **ver reel completo**, cada reel tarda lo que dura, y hasta dos vueltas si ya había empezado. Con reels de 2 o 3 minutos el teléfono parece parado en «Viendo reel», pero el porcentaje avanza.

Se comprobó el 17 de noviembre de 2026 sin añadir interacciones:
- El reel completo de santiagoealcala, en RFCN104YL0H y RFCN205DNJE: se ve entero, se pausa y se confirma.
- Una ronda de dos cuentas seguidas (warrieta.gomez y santiagoealcala, con ver reel completo) en RFCN104YL0H: las dos correctas, en 5 minutos.

Las capturas están en `.preparacion-pruebas/pausa_*` y `.preparacion-pruebas/pausa2_*`.

### Cambios de Instagram del 25-11-2026 (@neofitafer y @santiagoealcala)

Ninguno de los errores de ese día venía de los colores de un botón.

**1. «@neofitafer no apareció en los resultados de la búsqueda» (rondas de las 15:08 a las 15:41, todos los teléfonos).**
- Qué pasó: la búsqueda se quedó con los recuadros grises de «cargando». Los teléfonos tenían internet (HTTP 200 en los 39) y a las 16:00 la misma búsqueda ya funcionaba, así que fue algo pasajero de Instagram o de la conexión.
- Ahora la ronda espera 20 s. Si no salen resultados, guarda la pantalla en `capturas\casos_instagram\`, vuelve a escribir la cuenta y espera 30 s más.
- Si aun así no salen, el error lo dice claro: «Instagram no cargó los resultados… (se quedó «cargando»)».

**2. Pantalla «Posts» nueva.**
- Qué cambió: la barra de arriba ya no se llama `action_bar` (ahora `action_bar_new_title_container`, con «Back» y «Follow»). La lista que lee la ronda termina en y=1148, aunque los botones se ven hasta 1203.
- Qué pasaba: la ronda creía que la lista empezaba arriba del todo, subía la primera publicación bajo la barra y la perdía («no se volvió a ver la publicación siguiente del feed»).
- Ahora la zona del feed se calcula con la barra nueva y con hasta dónde llega la lista.
- Probado en RFCN809KCBJ sin tocar nada: 5 de 5 publicaciones leídas, igual que dice Instagram («Like»/«Liked»).

**3. «no se confirmó repost activado» (santiagoealcala, 10:50, 7 teléfonos en «bloqueado»).**
- Qué pasó: en 5 de ellos el repost **sí se hizo**: el icono quedó con la ✓ y el contador subió. Pero detrás del icono había una pared con textura y la lectura solo daba la ✓ por buena con el fondo liso.
- Confirmación al pulsar: la ronda compara el botón con la captura de justo antes del toque, con el reel en pausa (mismo fotograma). Si lo de alrededor del icono no cambió y en el centro apareció blanco puro (o desapareció, al retirarlo), el toque se confirma, sea cual sea el color del video. Con un fotograma distinto no se confirma nada.
- Lectura del estado: la ✓ es blanca pura. En 30 botones reales con ✓ el centro llegó siempre a 254-255; sin ✓, sobre esos fondos oscuros, no pasó de 105. Sin blanco en el centro, «sin repost»; así desaparecen las 4 lecturas dudosas de ese día.
- Con la ✓ sobre un fondo con textura, la lectura sola sigue sin atreverse a decir «ya hecho»: ese botón no se toca y se anota.

**4. Celdas con el nombre de la cuenta.** La cuadrícula de publicaciones describe ahora las celdas como «Reel by Fernanda Angulo Garcia at row 1, column 1» (el nombre visible de @neofitafer) en vez del usuario.
- La ronda lee ese nombre en el perfil y acepta las dos formas. El autor se vuelve a comprobar con el usuario exacto en el visor del reel.
- Si no encuentra reels, guarda la pantalla en `capturas\casos_instagram\`.

Pruebas sin teléfono: 164/164 (`probar_ronda_instagram.py`). Pantallas reales en `.preparacion-pruebas\instagram_santiago\` y `instagram_feed_neofitafer\diag_*`.

### Repost en los reels (1-12-2026)

Problemas que dejaron las rondas del 30-11:
- **Lecturas «dudosas»:** 13 teléfonos anotaron «no se tocó repost porque sobre su video no se distinguió si ya estaba». Todos tenían la ✓ puesta, sobre una tela azul con fondo beige.
- **Teléfonos parados:** 4 teléfonos se pararon con «no se confirmó repost activado». El repost sí se había hecho (✓ puesta y contador +1), pero el icono estaba sobre un fondo beige claro.

**1. Lectura por la forma de la ✓** (`check_por_forma`).
- Instagram dibuja la ✓ siempre en el mismo sitio del botón, en blanco puro. La ronda mira esos puntos y los huecos de alrededor, no el color del video.
- Antes comprueba que las dos flechas del icono estén donde deben. Si no lo están, la forma no decide.
- Medido en 97 pantallas reales de 576, 720, 1080 y 1440 px de ancho:
  - con ✓, sus puntos salen blancos al 100 % y los huecos al 0 %;
  - sin ✓, sus puntos salen blancos entre el 0 y el 16 %.
- Con una diapositiva blanca detrás no decide, y siguen las reglas de antes.

**2. Confirmación por el contador.**
- Probado en vivo en RFCN801VW9A con un reel de @santiagoealcala: al tocar Repost, «Reposted 6 times» pasó al instante a 7 y abajo salió «Reposted · Undo» (Undo no se toca nunca). Al quitarlo volvió a 6.
- En los reels, el toque también se confirma si el contador pasa de N a N+1 (o de N a N−1 al retirarlo en la prueba reversible). Vale igual para el me gusta.
- El formato es «Reposted N times» / «Reposteado N veces» y «Like number is N» / «Número de Me gusta: N».
- Con un reel sin reposts no hay contador; entonces vale verlo aparecer en 1.
- No se usan números abreviados («1.2K», «1,2 mil»).

**3. Si el toque quita un repost que ya estaba** (el contador baja 1):
- la lectura del icono falló, así que la ronda lo vuelve a poner una sola vez y lo confirma con el contador;
- no lo cuenta como repost nuevo y lo anota («ya tenía repost aunque el icono no lo mostraba claro»);
- si al volver a ponerlo no se confirma, para ese teléfono con «REVISAR».

**Comprobado en vivo** el 1-12-2026:
- **RFCN20CJ3WJ:** el reel 2 que por la mañana quedó «dudoso» se lee a la primera como «repost puesto».
- **RFCN206SPWB:** prueba reversible en el reel 3. Repost confirmado, retirado y comprobado; el contador terminó como estaba.

Pruebas sin teléfono: 187/187. Recortes reales etiquetados en `.preparacion-pruebas\instagram_repost_check\`. Para probar un reel concreto en un teléfono, con la ventana abierta, usa `probar_contador_repost.py <serie> <cuenta> <reel> [leer|contador|ronda]` (en `.preparacion-pruebas\herramientas\`). Los modos «contador» y «ronda» ponen el repost y lo quitan.

### Repost también en el feed (1-12-2026)

Casilla nueva **repost en feed**, marcada por defecto, debajo de «hacer repost».
- Con las dos marcadas, «Las más recientes» da me gusta **y repost** a cada una de las últimas publicaciones del feed (fotos, carruseles y reels), tantas como «posts a ver». A las que ya tienen las dos cosas no las toca.
- Desmárcala para hacer repost solo en los reels: en el feed solo habrá me gusta, como antes. «Recorrer y elegir al azar» también la respeta.
- Las configuraciones guardadas y los Horarios que no la tienen la toman como marcada.
- El resumen del feed cuenta los reposts aparte: «5 de 5 revisadas: 3 me gusta nuevos, 4 reposts nuevos, 1 ya lo tenían».

**Lectura del icono en el feed** (`repost_feed`). En el feed el icono es oscuro sobre el fondo liso de la app y no tiene contador.
- **El fallo de antes:** la regla anterior (tinta en el centro del botón) daba «ya puesto» en 8 de 23 publicaciones sin ✓. Con el repost en el feed, esas se habrían quedado sin hacer.
- **Cómo lee ahora:** localiza el icono por el contorno de su tinta y mira la ✓ en su sitio.
- **Medido en 114 pantallas reales:** con ✓, sus puntos tienen tinta al 100 %; sin ✓, al 0-12 %. Comprobado también a 1080 px.

**Cuándo no se toca el Repost** de una publicación del feed:
- si alrededor del botón no está el fondo liso de la app;
- si el icono toca el borde del botón (cortado);
- si no tiene la forma del icono.

Lo motivó una prueba del 1-12: en RFCN20CJ3WJ se abrió la vista de apps recientes justo entre la lectura y la captura, y la regla vieja leyó «sin repost» sobre el icono de Facebook.

**Si solo el Repost queda en duda,** esa publicación recibe su me gusta igual, el repost se salta y se anota («feed: no se tocó repost porque su icono no se veía entero»). No cuenta para las «tres seguidas sin poder leerse».

**Comprobado en vivo** (RFCN801VW9A, @santiagoealcala, ronda reversible del feed, 3 publicaciones):
- 2 reposts hechos, confirmados, retirados y comprobados;
- 1 publicación que ya tenía me gusta y repost, sin tocar.

Pruebas sin teléfono: 199/199. Recortes del feed en `.preparacion-pruebas\instagram_repost_check\indice_feed.json`.

Para probar en un teléfono, con la ventana abierta, desde `.preparacion-pruebas\herramientas\`:
- `probar_feed_instagram.py <serie> <cuenta> <n>`: solo lee el me gusta y el repost de cada publicación.
- `probar_feed_instagram.py <serie> <cuenta> <n> ronda`: ronda reversible; pone lo que falte y lo quita.

**Ojo con «Reels por cuenta» = 0:** sin reels, los reposts solo salen del feed. Si además desmarcas «repost en feed», la ronda no hace ningún repost.

## Ronda de Facebook

Añadida el 18 de noviembre de 2026. Hace en Facebook lo mismo que la ronda de Instagram. Dos opciones en Scripts, con el código compartido en `_ronda_facebook.py`:

- **Ronda Facebook** (`ronda_facebook.py`): da los me gusta que faltan, comparte y lo deja puesto.
- **Ronda Facebook (prueba reversible)** (`ronda_facebook_prueba.py`): pone cada me gusta y lo retira, comprobándolo. De compartir solo abre la hoja, comprueba «Compartir ahora» y la cierra con Atrás: no publica nada, porque una publicación compartida no se deshace con otro toque.

**Cuentas**: una por línea, como enlace (`facebook.com/usuario`, `profile.php?id=…`), usuario del enlace o número de perfil. No se busca por nombre, porque en Facebook muchas personas se llaman igual. Cada perfil se abre directamente con su enlace (`am start`).

**Qué hace en cada cuenta**:
1. Abre la pestaña **Reels** y entra en los reels elegidos (celdas «Reel number N»).
2. Comprueba que el autor del visor es el del perfil.
3. Da me gusta y, si **compartir** está activado, usa «Compartir ahora».
4. En la pestaña **Todo / All**, con «Las más recientes (me gusta a cada una)» (la opción por defecto desde el 24-11-2026), baja de publicación en publicación y da me gusta a las `posts_a_ver` más recientes del perfil: fotos, videos, reels, textos y lo que comparte. Ver «Feed: las más recientes» más abajo.
5. Con «Recorrer y elegir al azar», revisa `posts_a_ver` publicaciones y elige una entre las fotos y los textos (me gusta y, si está activado, compartir).
- Hasta el 24-11-2026 la opción por defecto era «Primera publicación»: solo miraba la primera y, si era un reel o un video, el feed quedaba «saltado (reel o video)» aunque `posts_a_ver` valiera 5. Ya no sale en la lista; si quedó guardada en una configuración se acepta y hace lo mismo que «Las más recientes».

**Feed: las más recientes** (24-11-2026, igual que en Instagram):
- Solo me gusta, nunca compartir: compartir 20 publicaciones por ciclo llenaría el perfil que hace la ronda.
- La publicación fijada y las que escriben otras personas en el perfil (felicitaciones de cumpleaños, «X ▶ Ana…») se saltan **sin contarlas**.
- Cada publicación se deja con su cabecera justo bajo las pestañas pegadas (o con su botón Me gusta entero a la vista). Si es más alta que la pantalla, se sube poco a poco hasta su Me gusta.
- Se reconoce por la fila de su cabecera (foto, nombre y fecha, como «1 oct•Compartido con…») y por lo que tiene justo debajo. Dos publicaciones iguales se distinguen por la altura.
- Un botón Me gusta recortado por abajo no cuenta como entero: uiautomator recorta la lista en y=1148 en RFCN809KCBJ y daba 73x47 en vez de 73x70.
- Los gestos son lentos (≈ 1,0 veces lo pedido, medido en RFCN809KCBJ; uno de 900 ms corría un 20 % de más), nunca más cortos que el 3 % de la pantalla y nunca empiezan sobre una barra de botones ni sobre un botón pequeño.
- Si no se distingue si ya tenía el me gusta, esa publicación no se toca: se anota y se sigue. Tres seguidas dejan el feed de esa cuenta en error.
- Si el perfil tiene menos publicaciones que las pedidas, se anota «el perfil solo mostró K publicaciones propias». Se miran como mucho `3 × posts_a_ver + 15` publicaciones de cualquiera.
- La columna «feed» queda, por ejemplo, «20 de 20 revisadas: 18 me gusta nuevos, 2 ya lo tenían».

**Mejoras traídas de Instagram el 24-11-2026** (tras la ronda de las 15:41 y 15:54 con `profile.php?id=61593221297857`, Ana Mileth Contreras, que falló en todos los teléfonos):
- **El perfil tarda en abrirse.** Con 39 teléfonos a la vez el enlace tardaba 21-29 s y la ronda esperaba 25 s: casi todos daban «no abrió un perfil de Facebook con pestañas». Ahora espera 60 s.
- **Perfil sin reels.** La pestaña Reels decía «Todavía no hay reels» y la ronda lo tomaba por una cuadrícula cortada («el reel 1 del perfil no está visible»). Ahora se anota «el perfil no tiene reels», la cuenta sigue correcta y se hacen sus publicaciones.
- **El feed se hace aunque fallen los reels.** Si los reels de una cuenta fallan (sin aviso de Facebook), se vuelve a abrir el perfil y se hacen las publicaciones; la cuenta queda en error por los reels. El reintento solo repite los reels (`feed_hecho`).
- **Reel dudoso.** Si no se distingue si un reel ya tenía el me gusta, se vuelve a leer dos veces; si sigue dudoso, no se toca, se anota y la ronda sigue con el siguiente (antes la cuenta quedaba en error).
- **Casos guardados.** Las dudas y los fallos al abrir un perfil guardan su pantalla y sus elementos en `capturas\casos_facebook\`. La captura de error de la ventana se hace después de salir del perfil y no muestra lo que vio la ronda.

**Avisos de Android** (24-11-2026, ronda de las 17:37):
- **Qué pasó:** el enlace `profile.php?id=…` abría en todos los teléfonos el aviso «Open with / Abrir con», con dos «Facebook» y los botones «Just once» y «Always». La ronda no lo veía y daba «no abrió un perfil… en 60 s».
- **Qué se hizo, a pedido del usuario:** en los 28 teléfonos que lo mostraban se pulsó «Always» con la segunda «Facebook» (la que venía marcada en 27 de ellos). En todos se abrió bien el perfil con sus pestañas, así que el aviso ya no debería salir.
- **Si vuelve a salir «Open with»:** la ronda marca Facebook (la segunda, si hay dos) y pulsa «Siempre». Nunca toca «Solo una vez» ni otra app, y lo anota en el Registro.
- **Cualquier otro aviso de Android** («Facebook no responde», permisos, un «Abrir con» sin Facebook…): la ronda **no lo toca y no da error de inmediato**.
  - Escribe en el Registro «Android muestra un aviso: «…». No se toca: resuélvelo en el teléfono» y guarda su pantalla en `capturas\casos_facebook\`.
  - Espera hasta 3 minutos a que alguien lo resuelva desde la ventana, y entonces sigue.
  - Si nadie lo resuelve, deja la cuenta en error con el texto del aviso.
  - Se vigila al abrir Facebook y al abrir cada perfil.

**Compartir**:
- Publica en tu feed con el público que tengas por defecto.
- Solo se comparte lo que acaba de recibir tu me gusta. Lo que ya tenía tu me gusta (o cualquier reacción) no se toca, tampoco Compartir, para no publicarlo otra vez en cada ciclo.
- Antes de tocar «Compartir ahora» se comprueba que es un único botón y que no está dentro de ningún «Enviar a…» de Messenger. Si hay **cuenta propia**, también que la hoja muestra esa cuenta.

**Cuenta propia** (opcional): el nombre del perfil tal como lo muestra Facebook, por ejemplo «Caro Andrea». Se abre el menú de Facebook, que dice «Caro Andrea, consulta tu perfil» («…, see your profile» en inglés). En la versión nueva de Facebook, sin Menú arriba, se abre el perfil propio con la foto de arriba a la izquierda («Go to profile») (4-12-2026). Si es otra cuenta, ese teléfono no hace nada.

**bloquear vertical** (activado por defecto): fija la pantalla en vertical durante la ronda y al terminar devuelve la rotación como estaba, también si pulsas Detener.
- Por qué hace falta: los teléfonos de la granja tienen el giro automático activado y están en horizontal. Facebook gira el buscador, el visor de reels y los videos horizontales, y en horizontal el visor no muestra sus botones.
- Si lo desactivas y un reel se abre en horizontal, esa cuenta da error con un aviso claro.

**Ver reel completo**: Facebook no muestra el avance del video mientras se reproduce. La ronda hace lo siguiente:
1. Pausa el reel tocando el video, lejos de los botones. En pausa aparecen la barra (0 a 1000) y el tiempo, por ejemplo «0:17 / 0:26».
2. Lo deja correr y lo pausa poco antes y poco después del final, hasta ver que la barra vuelve a empezar.
3. Como en Instagram, si ya había empezado, mira el final y luego una vuelta entera.
4. Al terminar, el reel queda en pausa. Si Facebook pasa solo al reel siguiente, la ronda vuelve al que estaba viendo.
5. Solo toca el video y Reproducir; nunca Avanzar ni Retroceder 5 segundos.

**Seguridad** (lo que se aprendió probando en los teléfonos):
- **Arrastrar sobre Me gusta reacciona.** El botón Me gusta de Facebook responde a «pulsar y arrastrar» con el selector de reacciones; si el dedo se levanta sobre un emoji, la reacción queda puesta. Ningún deslizamiento empieza en la franja de una barra de botones.
  - Se vio el 18 de noviembre de 2026 en RFCN801VW9A, durante una prueba sin interacciones. El selector se abrió dos veces sobre la publicación «¿Cómo le contarías a alguien que nunca ha visto la Tierra…» de NASA en español.
  - El dedo se levantó fuera del selector. Se comprobó después que esa publicación y las anteriores del perfil siguen sin reacción.
- **Botones tapados.** Al subir por un perfil aparece abajo una barra flotante («Seguir / Llamar», «Follow / Call now») que tapa los botones de las publicaciones. Un botón con otro elemento tocable encima no se toca ni se lee su estado; la publicación se sube hasta que se ve libre.
- **Botones de Android.** En algunos teléfonos Facebook dibuja por debajo de Atrás, Inicio y Recientes. Nada se toca por debajo de esos botones.
- **Lista en movimiento.** Antes de elegir una publicación, dos lecturas seguidas tienen que coincidir: tras deslizar, la lista sigue moviéndose por inercia.
- **Elementos de Samsung.** El asa «Edge panels» del borde y otros elementos del sistema no forman parte de la huella de una publicación.
- **Estado del Me gusta.** Se lee por el color del icono, igual en tema claro y oscuro:
  - sin me gusta: gris, o contorno blanco sobre el video;
  - con me gusta: azul;
  - otra reacción: su color (rojo, amarillo…).
  - Ante la duda no se toca. Un toque que no se confirma detiene el teléfono, como en Instagram.

**Idiomas**: se reconocen Facebook en español (RFCN104YL0H) y en inglés (RFCN801VW9A). El 18 de noviembre de 2026, tres de cuatro teléfonos revisados tenían Facebook en inglés. Textos usados:

| Qué | Español | Inglés |
|---|---|---|
| Pestañas del perfil | Todo, 1 de 4 · Reels, 3 de 4 | All, 1 of 4 · Reels, 3 of 4 |
| Autor en el visor | Ver reels de X | View X's reels |
| Botones | Botón "Me gusta"… · Compartir, N veces compartido | Like button… · Share, N shares |
| Cabecera de publicación | Más opciones para la publicación de X | More options for X’s post |
| Hoja de compartir | Compartir ahora · Enviar a X | Share now · Send to X |
| Menú (cuenta propia) | X, consulta tu perfil | X, see your profile |
| Reel en pausa | Reproducir | Play |

**Comprobado sin interacciones** el 18 de noviembre de 2026, en RFCN104YL0H (español) y RFCN801VW9A (inglés), con los perfiles «NASA en español» y «Yahir Acuña». El me gusta y el compartir se sustituyeron por una lectura de los controles. Se comprobó:
- la pestaña Reels, el visor y la vuelta al perfil;
- ver reel completo: reels de 26 s y 58 s, con dos vueltas y pausa al final;
- la primera publicación y el recorrido al azar, que vuelve a encontrar la publicación elegida;
- la cuenta propia por el menú, que acepta la sesión abierta y rechaza otro nombre.

Pruebas sin teléfono: 284 casos (`.preparacion-pruebas\herramientas\probar_ronda_facebook.py`, 4-12-2026), con un feed simulado que se desplaza de verdad. Las pantallas están en `.preparacion-pruebas/facebook/` y `.preparacion-pruebas/facebook_feed/`.

**Probar el feed en un teléfono sin dar me gusta**: abre a mano el perfil en el teléfono y ejecuta, desde la carpeta del proyecto,
`.\.venv\Scripts\python.exe .preparacion-pruebas\herramientas\probar_feed_facebook.py <serie> "<Nombre del perfil>" [publicaciones]`.
Recorre el feed como la ronda pero solo lee cada botón Me gusta, guarda cada pantalla en `.preparacion-pruebas\cuentas_probadas\casos_facebook\` y deja el teléfono en la pantalla de inicio.

**Sin comprobar todavía**:
- abrir un perfil por enlace (`am start`) y el bloqueo de la rotación (`settings`): el puente de pruebas no tenía permiso de comandos shell;
- un me gusta real y su confirmación azul;
- «Compartir ahora» de verdad.

Para la primera vez: la ronda reversible, un teléfono, una cuenta, **Una vez** y **Reintentos automáticos: 0**.

## Ronda completa por etapas (3-12-2026)

**Ronda completa (Instagram → Facebook → Envío)** (`ronda_completa.py`) hace, en todos los teléfonos y a un solo perfil, cuatro etapas en este orden:
1. Ronda Instagram (`ronda_instagram.py`).
2. Ronda Facebook (`ronda_facebook.py`).
3. Envío de mensaje por Instagram (`envio_de_mensaje.py`, red Instagram).
4. Envío de mensaje por Facebook (`envio_de_mensaje.py`, red Facebook).

Cómo se hace cada etapa:
- **Orden:** una etapa empieza cuando la anterior terminó en todos sus teléfonos.
- **Configuración:** cada etapa usa la configuración guardada de su script («Guardar configuración» en ese script: reels por cuenta, posts a ver, repost en feed…). Solo cambia el perfil. Si su script no tiene nada guardado, usa sus valores iniciales.
- **Teléfonos:** se reparten según «Repetición y teléfonos» de la Ronda completa (uno a la vez, en paralelo o en tandas), con su validación y sus reintentos. Los dos Envíos van siempre con todos a la vez, porque sus teléfonos se esperan entre sí.
- **Sin la app:** un teléfono sin la app de una etapa (p. ej. los S9 sin Facebook) se la salta y se anota.
- **Sin sesión** (4-12-2026): si la app está instalada pero sin cuenta abierta, ese teléfono no cuenta como error. Se salta las demás etapas de esa misma app, con el estado «sin sesión en la app de «…»: se salta». En el historial sale, por ejemplo, «(3 teléfono(s), 1 sin sesión)».
- **Errores:** una etapa con errores no para las demás.
- **Detener** termina la acción en curso y no empieza ninguna etapa más.
- **Una vez:** se hace una vez por ejecución. «N ciclos» o «Continuo» se rechazan, porque repetirla volvería a enviar los mensajes. Para repetirla, prográmala en **Horarios**.
- **Historial:** una fila para la Ronda completa (con el resultado de cada etapa) y una por etapa, con sus filas de siempre. «Repetir fallidos» no repite la ronda entera.
- **Ventana:** la columna «Ciclo» de los teléfonos pasa a llamarse «Etapa».

**Perfiles** (`perfiles_ronda.json`, en la carpeta del proyecto):
- **Qué guarda:** un nombre corto con su usuario de Instagram y su perfil de Facebook (usuario o enlace). No lleva datos de acceso.
- **Cómo se elige:** en «perfil» se escribe ese nombre (p. ej. `santiago`).
- **Si no está en la lista:** lo escrito se toma como usuario de Instagram (o como enlace de Facebook, si lo es), y las etapas de la otra red se saltan, anotándolo.
- **Solo para una ronda:** «instagram» y «facebook» cambian la cuenta de esa red solo en esa ronda.

**Desde Claude** (servidor MCP `logincontrol`, con la ventana abierta y «control» permitido en la pestaña Claude). Basta con decirle el perfil:

| Herramienta | Qué hace | Por ejemplo |
|---|---|---|
| `ronda_completa` | La lanza ya en todos los teléfonos conectados. | «haz la ronda completa a santiago» |
| `estado_ronda` | Etapa en curso, cómo van los teléfonos y resultado de cada etapa. | «¿cómo va la ronda?» |
| `detener_ronda` | Detiene la rutina en curso. | «para la ronda» |
| `programar_ronda` | La añade a Horarios (hora del PC; días: «todos», «L-V», «lunes a viernes», «L M X», «fin de semana»). | «prográmala a santiago a las 19:00 de lunes a viernes» |
| `rondas_programadas` / `borrar_ronda_programada` | Lista o borra tareas de Horarios. | «¿qué tengo programado?» |
| `perfiles_ronda` / `guardar_perfil_ronda` | Lista o guarda perfiles de la lista. | «el Facebook de neofitafer es …» |

En `ronda_completa` y `programar_ronda`:
- `etapas` permite hacer solo una parte, p. ej. «instagram», «rondas», «envio» o «envio_facebook».
- `numero_post` elige qué publicación se envían (1 = la más reciente).

**Para empezar a usarla:**
- Cierra y vuelve a abrir Login Control. El cambio es de la ventana (`core\secuencia.py`, `core\ronda_claude.py`, `core\ui_scripts.py`, `core\bridge.py`, `app.py`), así que ↻ no basta.
- En Claude, vuelve a conectar el servidor `logincontrol` (o abre una conversación nueva). Las herramientas están en los dos servidores: `mcp_server.py` de esta carpeta y `Downloads\controlbot\mcp_server.py`.

Pruebas sin teléfono: `tests\test_secuencia.py` (28/28).

## Correcciones del 4-12-2026 (errores de la ronda completa)

Salen de `errores ronda completa.csv` (ronda completa del 3-12-2026). Pulsa ↻ en Scripts y, por `core\secuencia.py` y `core\historial.py`, cierra y vuelve a abrir Login Control.

1. **Reel que no queda en pausa** (Instagram, 19 teléfonos). Con muchos teléfonos abriendo el mismo reel, el toque llegaba mientras el video cargaba. Ahora, si no aparece «Play», se toca otra vez el video (como mucho dos veces más). Solo se toca si se reconoce el autor del reel, y entre toques hay al menos 1,5 s: dos toques seguidos serían un doble toque, que da me gusta. Si aún no queda en pausa, se guarda el caso en `capturas\casos_instagram\` y la ronda sigue.
2. **«El estado cambió»** tras un toque. Antes de dar error se lee dos veces más: si las dos ven la acción ya puesta, cuenta como «ya lo tenía» y la ronda sigue. Si cambia entre lecturas, sigue siendo un bloqueo.
3. **Facebook nuevo** (RFCN206SPWB, RFCN303S02H, RFCN80JBZVE):
   - el nombre del perfil ya no es un botón sino un texto bajo la foto (solo se mira si no hay botón, así los demás teléfonos leen lo mismo que antes);
   - sin el botón Menú arriba, la cuenta abierta se lee tocando la foto propia («Go to profile») y, en el perfil propio («Edit profile»), su nombre; luego vuelve atrás.
4. **Sin sesión** (los S9 1234567 y 3241343443443498, y los teléfonos con el perfil recordado): «Join Instagram», «Use another profile / Usar otro perfil», «Log into another account» y sus equivalentes de Facebook se reconocen al momento. Sin esperar 30 s ni reintentar, sin tocar nada. En la Ronda completa ese teléfono se salta las demás etapas de esa app.
5. **Envío por Facebook con nombres repetidos** («Maria Gomez» salía 4 veces y «Valeria Gomez» 5):
   - sin foto que comparar, si solo una fila está escrita exactamente igual (con tildes y mayúsculas), esa;
   - cada teléfono guarda una huella de su foto de perfil al leer su cuenta, y quien le envía elige la única fila con la misma foto. Si dos se parecen o alguna foto no ha cargado, no se elige ninguna.
6. **Lectura de la cuenta en Facebook**: se reintenta hasta 3 veces antes de dar el intento por perdido.
7. **Hoja de compartir nueva de Facebook** (RFCN20B8LFE, RFCN20L8H3F): no tiene «Compartir ahora». Arriba sale «Search people…» con «Send to X», y debajo «Share to» con Feed, Your story, Messenger, Group y Copy link.
   - **7a, hecho:** el Envío de mensaje acepta la hoja nueva y usa su botón «Messenger», que abre el mismo selector «Send to». Se comprobó en RFCN20B8LFE sin elegir a nadie. La ronda reconoce la hoja nueva y la cierra con Atrás (antes no la veía y la dejaba abierta).
   - **7b, pendiente:** compartir en la ronda. Con la hoja nueva, la ronda da en seguida el error «no apareció «Compartir ahora»: Facebook muestra la hoja de compartir nueva…» y no publica nada. Visto en RFCN20B8LFE:
     - «Feed» abre el editor «New post», con el nombre de la cuenta, el texto «What's on your mind?», la publicación compartida y un botón **«Next»** (no «Post»);
     - tras «Next», la última pantalla: la vista previa (cuenta propia, «Just now», «Original post» con su autor), «Choose audience» (Public marcado por defecto; Close Friends; Friends), «Also share to…» y el botón **«Post»**;
     - al salir, Atrás vuelve al primer paso y otro Atrás pregunta «Discard changes?»: «DISCARD» lo descarta sin publicar.
   - Los textos en español de la hoja nueva («Compartir en», «Buscar personas…») son los previsibles, sin comprobar todavía.
8. **Cuenta repetida en dos teléfonos** (RFCN20PPYJX y RFCN600S55V habían vuelto a abrir cuentas de otros teléfonos):
   - se cerró la sesión otra vez en los dos, en Instagram y en Facebook; los perfiles recordados se dejaron, a petición del usuario;
   - las rondas de Instagram y Facebook leen la cuenta abierta y, si otro teléfono de la misma ejecución ya la tiene, ese teléfono no hace nada. Lo anota: «La cuenta abierta (…) también está en RFCN…: la ronda se hace desde allí». La hace el primero que la lee; si ese termina con error, la toma el siguiente. Con un solo teléfono no se mira.

Pruebas sin teléfono: Instagram 222/222, Facebook 284/284, Envío 146/146, unitarias 188 (`probar_todo.bat`). Las pantallas de la hoja nueva están en `.preparacion-pruebas\envio_de_mensaje\fb_*_RFCN20B8LFE`. Copia de los archivos de antes en `.preparacion-pruebas\respaldo_errores_ronda_20261204\` y, antes del 7a, en `.preparacion-pruebas\respaldo_punto7_20261204\`.

## Configuración, ciclos e historial

- **Guardar configuración** conserva las cuentas, parámetros, modo de ejecución y repetición de cada rutina. Se cargan al volver a elegirla; **Valores iniciales** restaura el formulario sin borrar lo guardado hasta que vuelvas a guardarlo.
- **Una vez** ejecuta una pasada. **N ciclos** repite el recorrido completo esa cantidad de veces. **Continuo hasta Detener** sigue mientras haya teléfonos que no hayan fallado. La pausa continua debe ser de al menos un segundo y por defecto es de 30 segundos. **Detener** cancela la espera entre ciclos y solicita parar en la siguiente acción; la rutina reversible intenta terminar su limpieza.
- **Validar ahora** revisa conexión ADB, pantalla encendida, desbloqueo y la aplicación que declare la rutina. La validación automática está activada por defecto y se repite antes de cada ciclo. No introduce PIN, no desbloquea el teléfono ni inicia sesión. Si no puede confirmar el estado, lo indica como fallo.
- **Progreso por teléfono** muestra ciclo, estado y paso actual. **Repetir fallidos** usa únicamente las series que fallaron en la última ejecución, con los mismos parámetros; los teléfonos correctos no se repiten.
- **Cómo se reparten los teléfonos** (Repetición y teléfonos): **Un teléfono a la vez**, **Teléfonos en paralelo** (todos juntos) o, desde el 30-11-2026, **En tandas de N** (10 por defecto). En tandas, los N primeros teléfonos de la lista corren a la vez; cuando terminan todos, empiezan los N siguientes, y así hasta el final. Mientras esperan, los de las tandas siguientes salen como «esperando tanda 2», «esperando tanda 3»… y el Registro anota «Tanda 1/4: 10 teléfono(s) a la vez». Los reintentos y los ciclos también van por tandas. **Detener** no arranca las tandas que faltan (quedan «detenido»). Se guarda con **Guardar configuración**, en los Horarios y en el historial (`"batch": 10` en `ejecucion.json`). «Envío de mensaje» no admite tandas que partan la granja: sus teléfonos se esperan entre sí y necesita **Teléfonos en paralelo**. Este cambio es de la ventana (`core\motor.py`, `core\ui_scripts.py`): para verlo hay que **cerrar y volver a abrir Login Control**; ↻ no basta. Pruebas: `tests\test_tandas.py` (11/11).
- **Historial** guarda opciones, eventos, estados y resultados en `logs/scripts/<ejecución>/`. Permite abrir el detalle, exportar todos los resultados en CSV y repetir los fallidos de una ejecución antigua. La tabla en pantalla mantiene las últimas 2000 filas; el archivo de resultados conserva todas.
- **Horarios** permite crear, editar, pausar y ejecutar tareas de Scripts. Cada tarea conserva una copia de sus parámetros y del modo de ciclos. Usa la hora local del PC, requiere la ventana abierta y corre una vez al día en los días elegidos, con un margen de 10 minutos. Si hay otra rutina/validación activa se omite ese día; no inicia ejecuciones solapadas. No recupera tareas pasadas con la aplicación cerrada.
- **Programar rutina / Editar horario (9-12-2026).** Antes, «Nueva…» tomaba el script elegido en la pestaña y al editar no se podía cambiar (así una tarea llamada «Ronda instagram» corría «Envío de mensaje»). Ahora la ventana tiene:
  - **Script a programar**: lista con todos los scripts. Al cambiarlo, el resto de opciones sale de la configuración guardada de ese script (o del formulario de la pestaña, si es el que estaba elegido).
  - **Perfil donde se hará la ronda**: se escribe en el parámetro de cada script: «perfil» en Ronda completa (varios con comas) y Envío de mensaje; «cuentas» en Ronda Instagram y Ronda Facebook (varias con comas). Sin perfil no se guarda; los scripts sin perfil lo muestran desactivado.
  - **Cómo se ejecuta en los teléfonos**: Todos a la vez, En tandas de N (10 por defecto) o Uno a la vez. Se guarda en `options.parallel` / `options.batch`, igual que la pestaña. «Envío de mensaje» solo admite Todos a la vez y lo avisa al guardar.
  - La lista de Horarios muestra además **Script, Perfil y Teléfonos**.
  - **«Envío de mensaje» siempre con todos los teléfonos a la vez** (9-12-2026). Al ejecutarla, la lance quien la lance (botón Ejecutar, Repetir fallidos, un horario o Claude), se pone sola en todos a la vez sin tandas y el Registro lo anota si venía de otro modo (`horario_form.forzar_modo`, llamado en `ScriptsTab.crear_ejecucion`). En la pestaña Scripts el modo vuelve solo a «Teléfonos en paralelo» y en «Programar rutina» queda fijo en «Todos a la vez». Antes fallaba en cada teléfono («necesita el modo a la vez»).
  - **Perfiles predeterminados**: santiagoealcala, neofitafer, warrieta.gomez y loginproject (`PERFILES_PREDETERMINADOS` en `core\horario_form.py`). En «Programar rutina» el campo Perfil es una lista desplegable donde también se puede escribir otro; en una tarea nueva sale elegido el primero. En la pestaña Scripts, «Perfil» (Ronda completa, Envío de mensaje) es igual, y bajo «Cuentas a recorrer» (Rondas de Instagram y Facebook) hay un desplegable con **Añadir** que pone la cuenta como una línea más, sin repetirla. Las configuraciones guardadas no cambian.
  
  El formato de `programacion.json` y las herramientas de Claude (`programar_ronda`…) no cambian. Código: `core\horario_form.py` (lógica) y `core\ui_script_tools.py` (ventana); pruebas en `tests\test_scripts.py`. Es un cambio de la ventana: hay que **cerrar y volver a abrir Login Control**. Copia previa en `.preparacion-pruebas\respaldo_horarios_20261209\`.

Las configuraciones y tareas se guardan en `scripts_config.json`. Las rutas se pueden cambiar mediante `script_settings_file` y `script_history_dir` en `config.json`. El modo continuo aparta a los teléfonos cuyo error persiste después de los reintentos configurados; los demás siguen. Si todos fallan, la ejecución termina. Los scripts deben cooperar llamando a `tel.revisar()` o a las funciones de `tel` para que Detener tenga efecto.

Una rutina puede declarar `PAQUETE = "com.ejemplo.app"` para validar su instalación, una función `validar(p)` para rechazar parámetros antes de comenzar y usar `tel.progreso("Abriendo el perfil")` para informar pasos propios. Una fila con `estado` igual a `error`, `fallo` o `bloqueado` marca ese teléfono como fallido aunque la función haya terminado sin excepción.

## Forma de un script

```python
NOMBRE = "Mi script"
DESCRIPCION = "Qué hace."
PARAMETROS = {"cuenta": "demo_ana", "veces": 3, "con_captura": True, "lista": "a\nb"}

def ejecutar(tel, p):
    ...
    return [{"columna": "valor"}]   # filas de la tabla de resultados (opcional)
```

Los parámetros toman el tipo del valor por defecto: número, texto o sí/no. Un texto con saltos de línea se convierte en una lista, con una línea por elemento.

Opcional (3-12-2026): nombres legibles y secciones en la pestaña Scripts. Las claves de `PARAMETROS` no cambian; Claude, los horarios y la configuración guardada las siguen usando.

```python
ETIQUETAS = {"cuenta": "Cuenta a revisar", "veces": "Cuántas veces"}
SECCIONES = [("Qué cuentas", ["cuenta"]), ("Ritmo", ["veces"])]
```

Sin `ETIQUETAS`, se ve la clave con espacios en vez de `_` y mayúscula inicial. Las claves que no estén en ninguna sección salen al final, en «Otras opciones».

## Lo que puede hacer `tel`

| Función | Qué hace |
|---|---|
| `tel.abrir_app(paquete)` / `tel.cerrar_app(paquete)` | Abre o fuerza el cierre de una app. |
| `tel.elementos()` | Todos los elementos visibles. Cada uno tiene `.texto`, `.descripcion`, `.id`, `.centro` y `.activo`. |
| `tel.buscar(texto=…, desc=…, id=…, clase=…, exacto=False, activo=None)` | El primer elemento que cumple los filtros, o `None`. `texto` y `desc` aceptan `re.compile(...)`. |
| `tel.buscar_todos(...)` / `tel.hay(...)` | Todos los elementos que cumplen los filtros, o solo si hay alguno. |
| `tel.esperar(segundos=10, ...)` | Espera a que aparezca un elemento. Si no aparece, lanza `NoEncontrado`. |
| `tel.tocar(elemento o (x, y))` / `tel.tocar_si(...)` | Toca un elemento, o lo toca solo si está. |
| `tel.escribir(texto)` / `tel.borrar_campo()` | Escribe en el campo que tiene el foco, o lo vacía. |
| `tel.tecla("atras")` / `tel.atras()` / `tel.deslizar("arriba")` | Teclas y gestos. |
| `tel.pausa(s)` / `tel.pausa(min, max)` | Espera un tiempo fijo, o uno al azar entre dos valores. Se corta con Detener. |
| `tel.captura(nombre)` | Guarda una captura en `capturas/`. |
| `tel.log(texto)` | Escribe una línea en el Registro. |

Si el script falla, se guarda una captura de la pantalla del error en `capturas/`. Detener corta el script en la siguiente acción.

### Lectura de pantallas con animaciones

Si el lector nativo devuelve `could not get idle state`, la aplicación pasa a UIAutomator2 para obtener una jerarquía nueva sin esperar a que termine toda animación. La sesión se reutiliza por teléfono y se cierra al salir. Este respaldo requiere `uiautomator2` de `requirements.txt`; usa el servidor ADB propietario del dispositivo y un servicio temporal en Android, sin instalar una aplicación de usuario. No reutiliza el XML de una lectura anterior ni acepta una jerarquía vacía. Véase la [documentación de UIAutomator2](https://github.com/openatx/uiautomator2).

El 6 de noviembre de 2026 se comprobó en el Z2466 la elección de un reel al azar y, por separado, el desplazamiento de publicaciones, el regreso y la identificación de la foto seleccionada. Las acciones sociales se sustituyeron por comprobaciones de autor y controles: no se añadieron me gusta ni reposts en esas verificaciones. El perfil permitió identificar una foto elegible entre los contenidos recorridos; el resultado conservó esa limitación.

### Reintentos automáticos por teléfono

En **Repetición y teléfonos**, `Reintentos automáticos` permite elegir **0, 1 o 2** intentos adicionales por ciclo. La interfaz propone **2**, con **5 segundos** de espera antes de cada ronda de recuperación (editable entre 1 y 300). Dos reintentos significan como máximo tres ejecuciones: la inicial y dos adicionales. También se guardan en la configuración de la rutina y en los horarios.

Primero se ejecutan los teléfonos previstos y después se repiten únicamente los fallidos con un error recuperable, respetando el modo secuencial o paralelo. Se comprueba de nuevo la conexión y, si está habilitada, la validación del teléfono. Los que ya terminaron bien no se vuelven a ejecutar durante esa recuperación. En Instagram, los reintentos se limitan a las cuentas que fallaron dentro del teléfono; las cuentas que terminaron bien se conservan. Otros scripts se vuelven a ejecutar completos en el dispositivo fallido, salvo que declaren el punto de recuperación opcional `parametros_reintento(params, filas)`.

Los estados `bloqueado`, las reversiones pendientes y la excepción `core.motor.NoReintentable` no se repiten automáticamente. Los errores de configuración o programación tampoco. La aplicación no desbloquea teléfonos ni resuelve verificaciones de Instagram. Si se agotan los intentos, el teléfono queda fallido y se aparta de los ciclos siguientes; si se recupera, continúa en los próximos ciclos normales. **Detener** cancela la espera de recuperación. El seguimiento muestra el intento actual y el historial conserva tanto los fallos previos como el resultado final, con la columna `intento` en las filas.

Un script puede devolver nuevos parámetros desde `parametros_reintento(params, filas)` para repetir solo su parte pendiente, o `None` si necesita revisión. Recibe copias de los parámetros y de las filas del último intento. Sin esa función se repite la rutina completa del teléfono. El motor Python conserva por compatibilidad `reintentos=0` como valor por defecto cuando se usa directamente; Scripts y sus horarios usan las opciones de la interfaz.
