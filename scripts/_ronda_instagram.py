"""Motor compartido de las rondas normal y reversible de Instagram en Android.

El prefijo _ evita que aparezca como otro script en la interfaz.
Reconoce Instagram en español y en inglés. No sigue cuentas, comenta ni envía mensajes.
"""
import os
import re
import json
import time
import math
import random
import hashlib
import threading
import unicodedata
from datetime import datetime
from urllib.parse import urlsplit

from core.motor import Elemento, NoEncontrado, NoReintentable

NOMBRE = "Ronda Instagram (prueba reversible)"
DESCRIPCION = ("Revisa reels y publicaciones del perfil en Instagram real. "
               "Con revertir_prueba activado retira solo las interacciones que añade.")
PARAMETROS = {
    "cuentas": ["warrieta.gomez"],
    "cuenta_propia": "",
    "hacer_repost": True,
    "repost_en_feed": True,
    "reels_por_cuenta": 1,
    "seleccion_reels": "Más recientes (orden del perfil)",
    "incluir_feed": True,
    "seleccion_posts": "Las más recientes (me gusta a cada una)",
    "posts_a_ver": 5,
    "ver_reel_completo": False,
    "limite_reel_segundos": 600,
    "revertir_prueba": True,
    "pausa_min": 0.5,
    "pausa_max": 1.5,
}
OPCIONES = {
    "seleccion_reels": ("Más recientes (orden del perfil)", "Al azar (visibles)"),
    "seleccion_posts": ("Las más recientes (me gusta a cada una)", "Recorrer y elegir al azar"),
}
FEED_RECIENTES = "Las más recientes (me gusta a cada una)"
# 24-11-2026: «Primera publicación» ya no sale en la lista. Solo miraba la primera celda (y si era un reel la
# saltaba) aunque posts_a_ver valiera 20; ahora el número manda siempre. Si quedó guardada en una
# configuración o en una tarea programada se acepta y hace lo mismo que «Las más recientes».
OPCIONES_ANTIGUAS = {"seleccion_posts": ("Primera publicación",)}
AYUDA_PARAMETROS = {
    "cuenta_propia": ("Opcional. Tu usuario de Instagram: antes de empezar se abre la pestaña Perfil y, "
                      "si la sesión abierta es otra, ese teléfono no hace nada."),
    "hacer_repost": ("Desactívalo para dar solo me gusta. Los reposts aparecen en la pestaña Reposteado "
                     "del perfil que hace la ronda."),
    "repost_en_feed": ("Con «hacer repost» activado, también hace repost a las publicaciones del feed que recibe "
                       "me gusta (fotos, carruseles y reels). Desactívalo para hacer repost solo en los reels."),
    "seleccion_reels": "Usa el orden del perfil o elige entre los reels completos visibles. Los fijados no siempre son identificables.",
    "seleccion_posts": ("«Las más recientes» abre la primera publicación y baja por el feed de la cuenta dando me gusta "
                        "a cada una de las últimas, tantas como posts a ver (fotos, carruseles y reels; con «repost en "
                        "feed», también repost). «Recorrer» lee esas publicaciones y da me gusta (y repost) a una sola "
                        "foto elegida al azar."),
    "posts_a_ver": ("Cuántas de las últimas publicaciones del feed reciben me gusta por cuenta y ciclo (p. ej. 20; "
                    "1 = solo la primera). Con «Recorrer», cuántas fotos se leen para elegir una."),
}
# 3-12-2026 (auditoría 13): solo cómo se ven en la pestaña Scripts; las claves y los valores no cambian.
ETIQUETAS = {
    "cuentas": "Cuentas a recorrer",
    "cuenta_propia": "Tu cuenta (opcional)",
    "hacer_repost": "Hacer repost",
    "repost_en_feed": "Repost también en el feed",
    "reels_por_cuenta": "Reels por cuenta",
    "seleccion_reels": "Qué reels",
    "incluir_feed": "Revisar el feed",
    "seleccion_posts": "Qué publicaciones",
    "posts_a_ver": "Publicaciones a ver",
    "ver_reel_completo": "Ver cada reel completo",
    "limite_reel_segundos": "Límite por reel (s)",
    "revertir_prueba": "Revertir al terminar (prueba)",
    "pausa_min": "Pausa mínima (s)",
    "pausa_max": "Pausa máxima (s)",
}
SECCIONES = [
    ("Qué cuentas", ["cuentas", "cuenta_propia"]),
    ("Qué hacer", ["hacer_repost", "repost_en_feed", "revertir_prueba"]),
    ("Reels", ["reels_por_cuenta", "seleccion_reels", "ver_reel_completo", "limite_reel_segundos"]),
    ("Feed", ["incluir_feed", "seleccion_posts", "posts_a_ver"]),
    ("Ritmo", ["pausa_min", "pausa_max"]),
]
PAQUETE = "com.instagram.android"
# Textos de accesibilidad de Instagram en español e inglés; los ids no cambian con el idioma.
BOTON_BUSCAR = re.compile(r"^(?:Buscar(?: y explorar)?|Search(?: and explore)?)$", re.IGNORECASE)
PESTANAS = {"Reels": re.compile(r"^Reels$"), "Publicaciones": re.compile(r"^(?:Vista de cuadrícula|Grid view)$")}
REPRODUCIR = re.compile(r"^(?:Reproducir|Play)$", re.IGNORECASE)        # botón del reel en pausa
# Reels sin barra de progreso (p. ej. videos horizontales cortos; el de neofitafer dura 7,6 s y se
# repite): no se puede confirmar su final, así que se reproducen este tiempo (o el límite del reel,
# si es menor) y la ronda sigue. Ver ver_por_tiempo.
SEGUNDOS_SIN_BARRA = 30
TIPO_FOTO = re.compile(r"^(?:Foto|Photo) |^\d+ (?:fotos?|photos?) ")     # celdas de foto o carrusel
DESC_REPOST = ("repost", "eliminar repost", "anular repost", "remove repost", "undo repost")
LIKE_PUESTO = re.compile(r"^Liked$", re.IGNORECASE)  # descripción del corazón con me gusta (feed, inglés)
# Imagen de una publicación del feed: foto, primera foto de un carrusel o portada de reel. Su descripción
# («Photo 1 of 9 by …, 20 likes») sin los contadores ayuda a reconocerla; los videos no la tienen.
MEDIA_FEED = ("row_feed_photo_imageview", "carousel_image")
INERCIA_FEED = 1.08  # el feed sube ≈ 8 % más de lo que se desliza, aun despacio (medido en RFCN809KCBJ)
DESLIZAR_MINIMO = .03  # gesto más corto que se hace en el feed (fracción de la altura): nunca parece un toque
# Aviso del primer repost: "Reposteaste el reel…"; en inglés aún no se ha visto el texto exacto.
AVISO_REPOST = re.compile(r"^(?:Reposteaste|You(?:['’]ve| have)? reposted|Reposted)", re.IGNORECASE)
CERRAR_AVISO = re.compile(r"^(?:Cerrar|Close|Dismiss)$", re.IGNORECASE)  # nunca Anular ni Undo
# Icono Repost de un reel en fracciones del rectángulo del botón (ver check_por_forma), medido el 1-12-2026:
# los dos trazos de la ✓, los tramos rectos de las flechas y los huecos del icono alrededor de la ✓.
TRAZOS_CHECK = (((.406, .51), (.469, .552)), ((.469, .552), (.594, .448)))
FLECHAS_REPOST = (((.38, .29), (.58, .29)), ((.28, .34), (.28, .52)), ((.72, .46), (.72, .60)), ((.42, .69), (.64, .69)))
HUECOS_CHECK = ((.333, .354, .479, .4375), (.604, .479, .6875, .604), (.271, .5625, .417, .646), (.4375, .458, .5, .5))
# El mismo icono en el FEED (oscuro sobre el fondo de la app): los dos trazos de la ✓ en fracciones del contorno
# del propio icono (ver repost_feed), sin llegar a las flechas. Medido el 1-12-2026.
TRAZOS_CHECK_FEED = (((.29, .48), (.42, .585)), ((.42, .585), (.64, .42)))
# Contadores de un reel (ver contador): id, texto con el número y palabra que sigue al número.
CONTADORES = {
    "repost": ("repost_count", re.compile(r"^(?:Reposted|Reposteado)\s+(\d[\d.,]*)\s*(\S*)", re.IGNORECASE),
               ("times", "time", "veces", "vez")),
    "like": ("like_count", re.compile(r"^(?:Like number is|Número de Me gusta:?)\s*(\d[\d.,]*)\s*(\S*)", re.IGNORECASE),
             ("view", "ver", "")),
}
# Controles sobre los que nunca empieza un deslizamiento (ver punto_para_deslizar).
CONTROL_SOCIAL = re.compile(r"follow|seguir|siguiendo|dismiss|descartar|like|me gusta|repost|message|mensaje"
                            r"|share|compartir|comment|coment", re.IGNORECASE)
# Búsqueda: la fila clásica de usuario o, con la búsqueda nueva de Instagram, una sugerencia
# (icono de lupa) que abre la página de resultados. Ahí la cuenta vuelve a ser una fila de
# usuario, con su botón Seguir/Siguiendo al lado: ese botón no se toca nunca.
FILAS_RESULTADO = (("usuario", "row_search_user_username"), ("sugerencia", "row_search_keyword_title"))
BOTON_SEGUIR = re.compile(r"^(?:Seguir|Siguiendo|Seguir también|Follow|Following|Follow back)$", re.IGNORECASE)
# Avisos de Instagram que obligan a parar, comparados sin tildes ni mayúsculas (ver _plano).
# No se han visto en un bloqueo real de estos teléfonos: ante la duda, se para de más.
AVISOS_BLOQUEO = re.compile(
    r"accion bloqueada|action blocked"
    r"|intentalo (?:de nuevo |otra vez )?mas tarde|vuelve a intentarlo mas tarde|try again later"
    r"|restringimos (?:determinada|cierta) actividad|we restrict certain activity"
    r"|limitamos la frecuencia|we limit how often"
    r"|confirmar? que eres tu|confirm (?:that )?it'?s you|confirma tu identidad|confirm your identity"
    r"|actividad (?:sospechosa|inusual)|(?:suspicious|unusual) activity"
    r"|suspendimos tu cuenta|tu cuenta (?:se ha |ha sido |esta |fue )?suspendid[ao]|tu cuenta se suspendio"
    r"|we (?:have )?suspended your account|your account (?:has been |was |is )?suspended"
    r"|inhabilitamos tu cuenta|tu cuenta (?:se ha |ha sido |esta |fue )?inhabilitad[ao]|tu cuenta se inhabilito"
    r"|we (?:have )?disabled your account|your account (?:has been |was |is )?disabled"
    r"|captcha"
)
# Pantallas de Instagram sin sesión abierta (4-12-2026, S9 1234567 y 3241343443443498: «Join Instagram»). Textos
# exactos de botones y títulos de esas pantallas; ver esperar_inicio.
SIN_SESION = re.compile(r"^(?:Join Instagram|Únete a Instagram|I already have a profile|Ya tengo un perfil"
                        r"|Log in|Log In|Iniciar sesión|Create new account|Crear cuenta nueva"
                        r"|Log into another account|Iniciar sesión en otra cuenta"
                        # 4-12-2026 (RFCN20PPYJX, RFCN600S55V): sesión cerrada con el perfil recordado
                        r"|Use another profile|Usar otro perfil"
                        # 7-12-2026: los mismos S9 muestran ahora la bienvenida en indonesio
                        r"|Gabung Instagram|Saya sudah punya profil)$")


class Bloqueado(NoReintentable):
    """La app exige detener la ronda en este teléfono."""


class AlReves(NoEncontrado):
    """El contador se movió al revés de lo esperado: el reel ya tenía esa interacción y el toque la quitó."""


def normalizar_cuentas(valor):
    entradas = valor.splitlines() if isinstance(valor, str) else valor
    if not isinstance(entradas, (list, tuple)):
        raise ValueError("las cuentas deben ser una lista o un nombre por línea")
    cuentas = []
    for entrada in entradas:
        cuenta = str(entrada).strip()
        if not cuenta:
            continue
        if cuenta.startswith("www.instagram.com/"):
            cuenta = "https://" + cuenta
        if "://" in cuenta:
            url = urlsplit(cuenta)
            partes = url.path.strip("/").split("/")
            if url.hostname not in ("instagram.com", "www.instagram.com") or len(partes) != 1:
                raise ValueError(f"enlace de perfil no válido: {entrada}")
            cuenta = partes[0]
        cuenta = cuenta.lstrip("@").lower()
        if not re.fullmatch(r"[a-z0-9._]{1,30}", cuenta):
            raise ValueError(f"cuenta no válida: {entrada}")
        if cuenta not in cuentas:
            cuentas.append(cuenta)
    if not cuentas:
        raise ValueError("indica al menos una cuenta")
    return cuentas


def normalizar_cuenta_propia(valor):
    """'' desactiva la comprobación de la sesión; si no, una sola cuenta con el formato de `cuentas`."""
    entradas = valor if isinstance(valor, (list, tuple)) else [valor]
    entradas = [str(e) for e in entradas if str(e or "").strip()]
    if not entradas:
        return ""
    cuentas = normalizar_cuentas(entradas)
    if len(cuentas) != 1:
        raise ValueError("cuenta propia debe ser una sola cuenta")
    return cuentas[0]


def leer(tel, limpieza=False):
    for intento in range(3):
        if not limpieza:
            tel.revisar()
        try:
            es = [Elemento(e) for e in tel.ctrl.elements(tel.serie)]
            if not limpieza:
                revisar_bloqueo(es)
            objetivo = getattr(tel, "_instagram_feed_objetivo", None)
            if isinstance(objetivo, dict) and objetivo.get("sin_cabecera"):
                # Publicación más alta que la pantalla: su cabecera (y su autor) se comprobó justo antes de
                # subirla un poco; ahora es lo que hay entre la barra superior y la cabecera siguiente.
                imagen = capturar(tel)
                arriba, _ = zona_feed(es, imagen)
                likes = [e for e in es if e.id == "row_feed_button_like"
                         and all(abs(a - b) <= imagen.height * .03 for a, b in zip(e["limites"], objetivo["like"]))]
                if len(likes) != 1:
                    raise NoEncontrado("la publicación del feed ya no está identificada en pantalla; no se tocarán otros botones")
                grupo = [e for e in es if arriba <= e.centro[1] < objetivo["tope"]]
                return grupo + [Elemento({"id": "row_feed_photo_profile_name", "texto": objetivo["cuenta"],
                                          "limites": [0, 0, 0, 0], "centro": [0, 0]})]
            if isinstance(objetivo, dict):  # «Las más recientes»: una publicación del feed, de cualquier tipo
                # Mientras se le da me gusta el feed no se mueve: la misma cabecera, a la misma altura.
                cuenta = getattr(tel, "_instagram_feed_cuenta", "")
                imagen = capturar(tel)
                encontrados = [q for q in publicaciones_en_pantalla(es, imagen, cuenta)
                               if misma_publicacion(q, objetivo) and abs(q["arriba"] - objetivo["arriba"]) <= imagen.height * .05
                               and q["autor"] == cuenta and q["like"] is not None]
                if len(encontrados) != 1:
                    raise NoEncontrado("la publicación del feed ya no está identificada en pantalla; no se tocarán otros botones")
                return encontrados[0]["elementos"]
            if isinstance(objetivo, str):
                candidatos = posts_visibles(es, capturar(tel), getattr(tel, "_instagram_feed_cuenta", ""))
                encontrados = [post for post in candidatos if post["clave"] == objetivo]
                if len(encontrados) != 1:
                    raise NoEncontrado("la publicación elegida ya no está identificada en pantalla; no se tocarán otros botones")
                return encontrados[0]["elementos"]
            return es
        except RuntimeError:
            if intento == 2:
                raise NoEncontrado("Android no devolvió una interfaz nueva; no se repetirá ningún toque")
            time.sleep(0.4)


def _sin_formato(texto):
    """Minúsculas sin marcas invisibles (bidi, ancho cero) ni espacios en los bordes."""
    return "".join(c for c in texto if unicodedata.category(c) != "Cf").strip().lower()


def _plano(texto):
    """Minúsculas sin tildes ni marcas invisibles, con apóstrofo recto y espacios simples."""
    texto = unicodedata.normalize("NFKD", texto.replace("’", "'"))
    texto = "".join(c for c in texto if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return re.sub(r"\s+", " ", texto).lower()


def revisar_bloqueo(elementos):
    labels = _plano(" ".join(e.texto + " " + e.descripcion for e in elementos))
    if AVISOS_BLOQUEO.search(labels):
        raise Bloqueado("Instagram pide detenerse o verificar la cuenta")


def comprobar_bloqueo(tel):
    """Lee la pantalla solo para buscar avisos de Instagram; no toca nada."""
    try:
        es = [Elemento(e) for e in tel.ctrl.elements(tel.serie)]
    except RuntimeError:
        return  # sin una lectura fiable decide la comprobación visual
    revisar_bloqueo(es)


def aviso_de_bloqueo(tel):
    try:
        comprobar_bloqueo(tel)
    except Bloqueado:
        return True
    return False


def esperar_inicio(tel, segundos=30):
    """Espera la navegación principal de Instagram (pestaña Buscar). Sin sesión abierta, NoReintentable al momento.

    4-12-2026: en los S9 1234567 y 3241343443443498 Instagram está instalado pero sin cuenta («Join Instagram»):
    antes se esperaban 30 s y se reintentaba 3 veces en cada etapa. Solo lee la pantalla; no toca nada.
    """
    fin = time.monotonic() + segundos
    while True:
        try:
            es = leer(tel)
        except NoEncontrado:  # mientras Instagram arranca, Android puede no devolver la interfaz
            es = []
        if any(e.id == "search_tab" for e in es):
            return
        if any(SIN_SESION.match((e.texto or e.descripcion).strip()) for e in es):
            raise NoReintentable("Instagram no tiene una sesión abierta en este teléfono; no se hará nada")
        if time.monotonic() >= fin:
            # 7-12-2026: se guarda la pantalla para reconocerla la próxima vez (otro idioma, otro aviso…)
            try:
                guardar_caso(tel, "sin_inicio", es, capturar(tel))
            except Exception:
                pass
            raise NoEncontrado(f"no apareció {{'id': 'search_tab'}} en {segundos} s")
        tel.pausa(1)


def volver_al_inicio(tel):
    for _ in range(6):
        if tel.hay(id="search_tab"):
            return
        tel.atras()
    raise NoEncontrado("no pude volver a la navegación principal")


def resultado_quieto(tel, cuenta, segundos=15):
    """Cómo aparece @cuenta en la búsqueda cuando dos lecturas seguidas la ven igual.

    'usuario' es la fila clásica; 'sugerencia', la de la búsqueda nueva de Instagram,
    que abre la página de resultados. Si salen las dos, se prefiere la fila de usuario.
    """
    fin = time.monotonic() + segundos
    anterior = None
    while True:
        tel.pausa(.5)
        es = leer(tel)
        actual = next(((tipo, tuple(e["limites"])) for tipo, ident in FILAS_RESULTADO
                       for e in es if e.id == ident and e.texto == cuenta), None)
        if actual is not None and actual == anterior:
            return actual[0]
        anterior = actual
        if time.monotonic() >= fin:
            raise NoEncontrado(f"@{cuenta} no apareció en los resultados de la búsqueda en {segundos} s")


def tocar_fila_de_cuenta(tel, fila):
    """Toca la fila de una cuenta, nunca si el punto cae sobre un botón Seguir/Siguiendo."""
    x, y = fila.centro
    for e in leer(tel):
        x1, y1, x2, y2 = e["limites"]
        if ("follow_button" in e.id or BOTON_SEGUIR.match(e.texto.strip())) and x1 <= x <= x2 and y1 <= y <= y2:
            raise NoEncontrado("la fila de la cuenta cae sobre un botón Seguir; no se tocará")
    tel.tocar(fila)


def ir_a_cuenta(tel, cuenta):
    volver_al_inicio(tel)
    tel.tocar(tel.esperar(id="search_tab"))
    tel.tocar(tel.esperar(id="action_bar_search_edit_text"))
    tel.esperar(id="action_bar_search_edit_text", clase="EditText")
    tel.borrar_campo()
    tel.escribir(cuenta)
    # Las búsquedas recientes usan la misma fila que los resultados y Instagram las cambia
    # mientras se escribe: un toque en ese momento se pierde. Solo se toca una fila quieta y,
    # si el perfil no se abre y la lista sigue ahí, se vuelve a buscar (solo navegación).
    try:
        tipo = resultado_quieto(tel, cuenta, 20)
    except NoEncontrado:
        # 25-11-2026, 15:08-15:41: en todos los teléfonos la búsqueda se quedó con los recuadros grises de
        # «cargando» y la ronda daba error a los 15 s. Se guarda la pantalla, se escribe otra vez y se espera más.
        guardar_caso(tel, "busqueda_sin_resultados", leer(tel), capturar(tel))
        tel.log(f"@{cuenta}: Instagram no mostró resultados de la búsqueda; se vuelve a escribir y se espera más")
        tel.borrar_campo()
        tel.escribir(cuenta)
        try:
            tipo = resultado_quieto(tel, cuenta, 30)
        except NoEncontrado:
            raise NoEncontrado(f"Instagram no cargó los resultados de la búsqueda de @{cuenta} en 50 s "
                               "(se quedó «cargando»: ¿sin conexión o búsqueda limitada por Instagram?)") from None
    if tipo == "sugerencia":
        tel.log(f"@{cuenta}: Instagram muestra la búsqueda con sugerencias; se abre la página de resultados")
        tel.tocar(tel.esperar(segundos=5, id="row_search_keyword_title", texto=cuenta, exacto=True))
    resultado = {"id": "row_search_user_username", "texto": cuenta, "exacto": True}
    for intento in range(1, 4):
        tel.pausa(1)
        fila = tel.esperar(segundos=15, **resultado)
        tel.pausa(.5)
        actual = tel.esperar(segundos=5, **resultado)
        if actual["limites"] != fila["limites"]:
            continue
        tocar_fila_de_cuenta(tel, actual)
        try:
            tel.esperar(segundos=8, id="action_bar_title", texto=cuenta, exacto=True)
            recordar_nombre_visible(tel, cuenta)
            return
        except NoEncontrado:
            if not tel.hay(**resultado):
                raise
            tel.log(f"@{cuenta}: el resultado de la búsqueda no abrió el perfil (intento {intento}/3)")
    raise NoEncontrado(f"no se pudo abrir el perfil de @{cuenta} desde la búsqueda")


def verificar_cuenta_activa(tel, cuenta):
    """Abre la pestaña Perfil y exige ver el usuario esperado en la barra superior.

    Si la sesión abierta es otra, o no se puede confirmar, no se actúa en este teléfono.
    No depende de un id concreto: busca el texto exacto del usuario arriba de la pantalla.
    """
    tel.tocar(tel.esperar(id="profile_tab"))
    alto = capturar(tel).height
    fin = time.monotonic() + 10
    while True:
        # Solo elementos con tamaño: Instagram deja contadores invisibles en (0, 0).
        arriba = [_sin_formato(e.texto) for e in leer(tel) if e.texto and e.centro[1] < alto * .15
                  and e["limites"][2] > e["limites"][0] and e["limites"][3] > e["limites"][1]]
        if cuenta in arriba:
            tel.log(f"Sesión de Instagram confirmada: @{cuenta}")
            return
        if time.monotonic() >= fin:
            vistos = ", ".join(f"@{t}" for t in arriba if re.fullmatch(r"[a-z0-9._]{1,30}", t)) or "ningún usuario"
            raise NoReintentable(f"la sesión abierta en Instagram no es @{cuenta} (arriba se ve: {vistos}); "
                                 "no se hará nada en este teléfono")
        tel.pausa(.5)


def leer_cuenta_activa(tel, segundos=10):
    """Usuario de la sesión abierta, leído arriba de la pestaña Perfil; None si no se ve. Solo navegación.

    4-12-2026 (punto 8b): para que dos teléfonos con la misma cuenta no hagan la ronda dos veces. El usuario va en
    action_bar_title (RFCN60545KB: «dianalopeziguaran»). Una lectura fallida no para la ronda: devuelve None.
    """
    try:
        tel.tocar(tel.esperar(segundos=10, id="profile_tab"))
        alto = capturar(tel).height
    except NoEncontrado:
        return None
    fin = time.monotonic() + segundos
    while True:
        try:
            es = leer(tel)
        except NoEncontrado:
            es = []
        titulos = {_sin_formato(e.texto) for e in es if e.id == "action_bar_title" and e.texto
                   and e.centro[1] < alto * .15 and e["limites"][2] > e["limites"][0]}
        titulos = {t for t in titulos if re.fullmatch(r"[a-z0-9._]{1,30}", t)}
        if len(titulos) == 1:
            return titulos.pop()
        if time.monotonic() >= fin:
            return None
        tel.pausa(.5)


# --- Cuentas repetidas en una misma ejecución (4-12-2026, punto 8b) ---
_CANDADO_CUENTAS = threading.Lock()
_CUENTAS_RONDA = {}


def _termino_con_error(run, serie):
    """True si ese teléfono ya acabó con error o se detuvo (y no está corriendo un reintento)."""
    texto = str(getattr(run, "estado", {}).get(serie, ""))
    if texto in ("corriendo", "esperando reintento"):
        return False
    return serie in getattr(run, "errores", {}) or texto.startswith(("error", "detenido"))


def varios_telefonos(tel):
    """True si la ejecución lleva más de un teléfono (con uno solo no puede haber cuentas repetidas)."""
    try:
        return len(getattr(getattr(tel, "_run", None), "serials", None) or ()) > 1
    except TypeError:
        return False


def otro_telefono_con_la_cuenta(tel, clave):
    """Serie del otro teléfono que ya hace la ronda con esta cuenta en esta ejecución (y ciclo); None si es este.

    4-12-2026: RFCN20PPYJX y RFCN600S55V volvieron a abrir cuentas que ya están en otros teléfonos y la ronda se
    hacía dos veces con la misma cuenta. Como en «Envío de mensaje», solo un teléfono la hace: el primero que la
    lee. Si el que la tenía ya terminó con error, la toma el que llega. Sin ejecución (pruebas sueltas), None.
    """
    run = getattr(tel, "_run", None)
    serie = getattr(tel, "serie", None)
    if run is None or not clave or not serie:
        return None
    llave = (id(run), getattr(run, "ciclo", 0))
    with _CANDADO_CUENTAS:
        for k in [k for k, v in _CUENTAS_RONDA.items()
                  if (v["run"] is run and k != llave) or (v["run"] is not run and not getattr(v["run"], "activa", True))]:
            del _CUENTAS_RONDA[k]
        duenos = _CUENTAS_RONDA.setdefault(llave, {"run": run, "duenos": {}})["duenos"]
        dueno = duenos.get(clave)
        if dueno is None or dueno == serie or _termino_con_error(run, dueno):
            duenos[clave] = serie
            return None
        return dueno


def punto_para_deslizar(es, imagen):
    """Inicio de un deslizamiento vertical que no cae sobre ningún botón.

    Si el dedo apenas se mueve al empezar, Android puede tomarlo como un toque: nunca se
    empieza encima de Seguir, Descartar, Mensaje ni otro botón.
    """
    for fy in (.72, .66, .78, .6):
        for fx in (.5, .3, .7):
            x, y = int(imagen.width * fx), int(imagen.height * fy)
            if not any(e.get("tocable", True) and e["limites"][0] <= x <= e["limites"][2]
                       and e["limites"][1] <= y <= e["limites"][3]
                       and (e.get("clase", "") in ("Button", "ImageView") or "button" in e.id
                            or CONTROL_SOCIAL.search(f"{e.texto} {e.descripcion} {e.id}"))
                       for e in es):
                return x, y
    return None


def mostrar_pestanas(tel, nombre, deslizamientos=4):
    """Sube el perfil solo si sus pestañas no están en pantalla.

    Algunos perfiles (por ejemplo, una cuenta que ya se sigue) muestran «Sugerencias para ti»
    e historias destacadas debajo de los botones y empujan las pestañas fuera de la pantalla:
    entonces no existen en la lectura hasta deslizar el perfil. Solo es navegación.
    En cuanto las pestañas se ven, se sigue igual que la versión del 17-11-2026: subirlas
    más ya lo hace cuadricula() si la cuadrícula queda cortada.
    """
    fin = time.monotonic() + 6
    while True:  # el perfil puede estar cargando todavía
        es = leer(tel)
        if any(e.id == "profile_tab_icon_view" for e in es) or time.monotonic() >= fin:
            break
        tel.pausa(.5)
    for intento in range(1, deslizamientos + 1):
        if any(e.id == "profile_tab_icon_view" for e in es):
            return
        imagen = capturar(tel)
        punto = punto_para_deslizar(es, imagen)
        if punto is None:
            raise NoEncontrado("las pestañas del perfil no se ven y no hay un sitio libre de botones para deslizarlo")
        x, inicio = punto
        fin_y = int(inicio - imagen.height * .35)  # un tercio de pantalla, despacio
        tel.log(f"{nombre}: las pestañas del perfil quedan abajo (sugerencias o historias destacadas); "
                f"se desliza el perfil ({intento}/{deslizamientos})")
        tel._shell(f"input swipe {x} {inicio} {x} {fin_y} 1200")
        tel.pausa(1)
        es = leer_cuadricula(tel)
        if not any(e.id == "action_bar_title" for e in es):
            raise NoEncontrado("después de deslizar ya no se ve el perfil; no se tocará nada más")


def abrir_pestana(tel, nombre):
    filtros = {"id": "profile_tab_icon_view", "desc": PESTANAS[nombre], "exacto": True}
    mostrar_pestanas(tel, nombre)
    # La biografía y las historias destacadas pueden desplazar las pestañas al
    # cargar el perfil. Solo repetir navegación, nunca interacciones sociales.
    for intento in range(1, 4):
        pestana = tel.esperar(segundos=15, **filtros)
        if pestana.activo:
            return
        tel.pausa(.3)
        actual = tel.esperar(segundos=5, **filtros)
        if actual.activo:
            return
        if actual["limites"] != pestana["limites"]:
            tel.log(f"{nombre}: la pestaña se movió mientras cargaba; se volverá a localizar")
            continue
        tel.tocar(actual)
        try:
            tel.esperar(segundos=5, **filtros, activo=True)
            return
        except NoEncontrado:
            tel.log(f"{nombre}: el toque no activó la pestaña (intento {intento}/3); se leerá su posición actual")
    raise NoEncontrado(f"no se pudo activar la pestaña {nombre} tras 3 comprobaciones; no se abrirán publicaciones de otra pestaña")


# Nombre visible de cada cuenta («Fernanda Angulo Garcia» para @neofitafer), leído en su perfil. Desde el
# 25-11-2026 Instagram describe algunas celdas con ese nombre en vez del usuario («Reel by Fernanda Angulo
# Garcia at row 1, column 1» en la cuadrícula de publicaciones).
NOMBRES_VISIBLES = {}


def recordar_nombre_visible(tel, cuenta):
    try:
        for e in leer(tel):
            if e.id.startswith("profile_header_full_name") and e.texto.strip():
                NOMBRES_VISIBLES[cuenta] = e.texto.strip()
                return
    except NoEncontrado:
        pass


def reel_de(descripcion, cuenta):
    """Tarjeta de la pestaña Reels: "Reel de X. …" o "Reel by X. …", con el usuario o el nombre visible.

    El autor se vuelve a comprobar con el usuario exacto en el visor del reel antes de tocar nada."""
    nombres = [cuenta] + ([NOMBRES_VISIBLES[cuenta]] if NOMBRES_VISIBLES.get(cuenta) else [])
    return any(descripcion.startswith((f"Reel de {n}.", f"Reel by {n}.", f"Reel de {n} ", f"Reel by {n} "))
               for n in nombres)


def tarjetas(elementos, tipo, cuenta):
    """Orden de lectura de la cuadrícula; nunca usa contadores como identidad."""
    ident = "preview_clip_thumbnail" if tipo == "reel" else "image_button"
    candidates = [e for e in elementos if e.id == ident]
    pinned = [e for e in elementos if re.search(r"fijad|pinned", e.descripcion, re.I)
              or "pinned" in e.id.lower()]
    out = []
    for e in candidates:
        if re.search(r"fijad|pinned", e.descripcion, re.I):
            continue
        x1, y1, x2, y2 = e["limites"]
        if any(x1 <= p.centro[0] <= x2 and y1 <= p.centro[1] <= y2 for p in pinned):
            continue
        if tipo == "reel" and not reel_de(e.descripcion, cuenta):
            continue  # no interactuar con contenido de otro autor
        if y2 - y1 < 150 or x2 <= x1:
            continue  # no abrir una celda recortada por el borde de la pantalla
        out.append(e)
    return orden_de_lectura(out)


def orden_de_lectura(celdas, tolerancia=24):
    """Filas de arriba abajo y, dentro de cada fila, de izquierda a derecha.

    Si la lectura coincide con un desplazamiento, las celdas de una misma fila pueden llegar
    con unos píxeles de diferencia; ordenarlas solo por altura cambiaba el orden del perfil.
    """
    filas = []
    for e in sorted(celdas, key=lambda e: e["limites"][1]):
        if filas and e["limites"][1] - filas[-1][0]["limites"][1] <= tolerancia:
            filas[-1].append(e)
        else:
            filas.append([e])
    return [e for fila in filas for e in sorted(fila, key=lambda e: e["limites"][0])]


def leer_cuadricula(tel, segundos=6):
    """Lectura del perfil cuando dos lecturas seguidas ven igual las pestañas y las celdas.

    Justo después de abrir una pestaña la cuadrícula puede estar cargando, y después de
    deslizar el perfil sigue moviéndose un momento por inercia.
    """
    fin = time.monotonic() + segundos
    anterior = None
    while True:
        es = leer(tel)
        huella = sorted((e.id, e.descripcion, tuple(e["limites"])) for e in es
                        if e.id in ("profile_tab_icon_view", "preview_clip_thumbnail", "image_button"))
        if huella == anterior or time.monotonic() >= fin:
            return es
        anterior = huella
        tel.pausa(.5)


def cuadricula(tel, tipo, cuenta, necesarias=1):
    """Tarjetas completas de la cuadrícula del perfil, en orden de lectura.

    En pantallas bajas o con biografías largas la cuadrícula queda cortada por el borde
    inferior. Si faltan tarjetas y las pestañas están en la mitad de abajo, se desliza el
    perfil despacio para subirlas hacia el 40 % de la altura (solo navegación) y se vuelve
    a leer. Si acaban pegadas arriba, la primera fila podría quedar oculta: no se sigue,
    para no elegir publicaciones fuera de orden.
    """
    es = leer_cuadricula(tel)
    cards = tarjetas(es, tipo, cuenta)
    pestanas = [e for e in es if e.id == "profile_tab_icon_view"]
    if len(cards) >= necesarias or not pestanas:
        return cards
    imagen = capturar(tel)
    arriba = min(e["limites"][1] for e in pestanas)
    if arriba < imagen.height * .5:
        return cards  # la cuadrícula ya tiene sitio: lo que falta no es por el borde
    x, inicio = int(imagen.width * .5), int(imagen.height * .8)
    fin = int(inicio - (arriba - imagen.height * .4))
    tel.log("La cuadrícula del perfil queda cortada abajo; se desliza el perfil para verla")
    tel._shell(f"input swipe {x} {inicio} {x} {fin} 1200")
    tel.pausa(1)
    es = leer_cuadricula(tel)
    pestanas = [e for e in es if e.id == "profile_tab_icon_view"]
    if not pestanas or min(e["limites"][1] for e in pestanas) < imagen.height * .15:
        raise NoEncontrado("el perfil se desplazó de más y la primera fila podría quedar oculta; "
                           "no se elegirá una publicación fuera de orden")
    return tarjetas(es, tipo, cuenta)


def autor_correcto(es, cuenta, tipo):
    ident = "clips_author_username" if tipo == "reel" else "row_feed_photo_profile_name"
    autores = [e for e in es if e.id == ident]
    if tipo != "reel" and autores:
        return cuenta in autores_de(autores[0].texto)
    return bool(autores) and autores[0].texto.strip().lower() == cuenta


def autores_de(texto):
    """Usuarios de la cabecera del feed. Una colaboración sale como «otra.cuenta and neofitafer» (24-11-2026)
    y es tan de la cuenta como las demás: está en su cuadrícula."""
    return [_sin_formato(a) for a in re.split(r"\s+(?:and|y)\s+|\s*,\s*", texto.strip()) if a.strip()]


def controles(es, tipo, cuenta):
    if not autor_correcto(es, cuenta, tipo):
        raise NoEncontrado(f"no se confirmó que la publicación abierta sea de @{cuenta}")
    ident = "like_button" if tipo == "reel" else "row_feed_button_like"
    likes = [e for e in es if e.id == ident]
    if len(likes) != 1:
        raise NoEncontrado("no hay un único botón Me gusta para esta publicación")
    reposts = [e for e in es if e.descripcion.strip().lower() in DESC_REPOST]
    if len(reposts) > 1:
        raise NoEncontrado("hay varios controles de repost; no se elegirá uno a ciegas")
    return likes[0], reposts[0] if reposts else None


def fracciones_icono(imagen, elemento, centro=False):
    x1, y1, x2, y2 = elemento["limites"]
    if x1 < 0 or y1 < 0 or x2 > imagen.width or y2 > imagen.height or x2 <= x1 or y2 <= y1:
        raise NoEncontrado("el botón está fuera de la captura")
    if centro:
        cx, cy = elemento.centro
        lado = min(x2 - x1, y2 - y1)
        radio = max(3, round(lado * 0.14))
        x1, y1, x2, y2 = cx - radio, cy - radio, cx + radio, cy + radio
    img = imagen.crop((x1, y1, x2, y2)).convert("RGB")
    pixels = list(img.get_flattened_data()) if hasattr(img, "get_flattened_data") else list(img.getdata())
    n = len(pixels)
    rojo = sum(r > 200 and g < 110 and b < 140 for r, g, b in pixels) / n
    blanco = sum(min(p) > 210 and max(p) - min(p) < 35 for p in pixels) / n
    negro = sum(max(p) < 90 for p in pixels) / n
    return rojo, blanco, negro


def estado_visual(imagen, elemento, accion, tipo):
    """Respaldo para esta UI: corazón rojo o marca central del icono Repost.

    Se rechazan los casos ambiguos en vez de volver a pulsar. La comprobación
    se limita al rectángulo del control leído en la publicación actual.
    Si estas reglas no deciden, se prueba la lectura relativa al fondo (estado_relativo).
    """
    # En algunos teléfonos Instagram marca el corazón como seleccionado cuando ya hay me gusta, y en el
    # feed (24-11-2026) lo describe como «Liked». «Like» no dice nada: con me gusta también se ha visto.
    if accion == "like" and (elemento.activo or LIKE_PUESTO.match(elemento.descripcion.strip())):
        return True
    if tipo == "reel":
        # 23-11-2026: en los reels el icono se dibuja sobre el video. Las fracciones de color de abajo
        # daban «ambiguo» sobre diapositivas blancas y un falso «repost ya hecho» sobre un video claro
        # con textura (billetes de neofitafer en RFCN20B8LFE): en los reels solo decide la lectura
        # relativa. Las fotos del feed (fondo de la app) siguen con las reglas de siempre.
        relativo = estado_relativo(imagen, elemento, accion, tipo)
        if relativo is None:
            raise NoEncontrado(f"estado visual ambiguo de {accion}; no se alternará el botón")
        return relativo
    if accion == "repost":
        # 1-12-2026: en el feed decide la forma del icono (repost_feed). La regla anterior, tinta en el centro
        # del botón, daba «ya puesto» en publicaciones sin ✓.
        forma = repost_feed(imagen, elemento)
        if forma is None:
            raise NoEncontrado("estado visual ambiguo de repost (el icono no se ve entero sobre el fondo de la app); "
                               "no se alternará el botón")
        return forma
    rojo, blanco, negro = fracciones_icono(imagen, elemento)
    if rojo >= 0.08:
        return True
    if rojo <= 0.015 and 0.025 <= negro <= 0.40:
        return False
    relativo = estado_relativo(imagen, elemento, accion, tipo)
    if relativo is not None:
        return relativo
    raise NoEncontrado(f"estado visual ambiguo de {accion}; no se alternará el botón")


def estado_relativo(imagen, elemento, accion, tipo):
    """Segunda lectura, que no depende del color del video que hay detrás del icono.

    23-11-2026 (neofitafer): con el reel en pausa sobre una diapositiva blanca, el icono blanco
    solo se distingue por su sombra y las fracciones absolutas de estado_visual no deciden.
    - Me gusta: con me gusta el corazón es rojo macizo: rojo en el centro del botón y en una parte
      de él (≈22 %), no en todo (eso sería un video rojo). Sin nada de rojo en el botón no lo hay,
      sea cual sea el fondo.
    - Repost: con repost hay una marca ✓ en el centro del icono; sin repost el centro solo deja ver
      el fondo. Se mide el contraste dentro del cuadrado central del botón comparado consigo mismo,
      así vale igual sobre fondo blanco, oscuro o de color. Calibrado con 16 botones reales
      (576 px y 1080x2400): sin repost ≤ 8,3; con repost ≥ 33.
    Devuelve None si tampoco así se puede decidir.
    """
    if accion == "like":
        rojo, _, _ = fracciones_icono(imagen, elemento)
        rojo_centro, _, _ = fracciones_icono(imagen, elemento, centro=True)
        if 0.08 <= rojo <= 0.5 and rojo_centro >= 0.6:
            return True
        return False if rojo <= 0.015 and rojo_centro <= 0.05 else None
    if tipo == "reel":
        forma = check_por_forma(imagen, elemento)
        if forma is not None:
            return forma
    contraste, mas_claro = contraste_region(imagen, elemento, .42, .42, .58, .58)
    if contraste <= 12:
        return False
    if tipo == "reel" and brillo_alto(imagen, elemento, .42, .42, .58, .58) < 200:
        # 25-11-2026 (@santiagoealcala, pared con textura y estantería oscura detrás del icono): la ✓ del repost
        # es blanca pura; en 30 botones reales con ✓ el centro llegó siempre a 254-255, y sin ✓ sobre esos
        # fondos no pasó de 105. Sin blanco en el centro no hay ✓, sea cual sea el color del video.
        return False
    # La marca es blanca en los reels: el punto más claro del centro debe serlo. Y como con un video
    # con textura el contraste del centro podría ser del fondo, la ✓ solo se acepta si el borde del
    # botón (fondo en los dos estados) está liso: 3 de sus 4 esquinas o 3 de sus 4 lados. Lo de los
    # lados admite una línea recta, como el borde de un video con franjas negras (RFCN20B8LFE).
    if contraste >= 20 and (tipo != "reel" or mas_claro >= 230):
        esquinas = ((0, 0, .15, .15), (.85, 0, 1, .15), (0, .85, .15, 1), (.85, .85, 1, 1))
        lados = ((0, 0, 1, .12), (0, .88, 1, 1), (0, 0, .12, 1), (.88, 0, 1, 1))
        for zonas in (esquinas, lados):
            if sum(contraste_region(imagen, elemento, *z)[0] <= 12 for z in zonas) >= 3:
                return True
    return None


def contraste_region(imagen, elemento, fx1, fy1, fx2, fy2):
    """(contraste, luminancia más clara) de una parte del botón dada en fracciones de su tamaño.

    El contraste es la diferencia de luminancia entre el 95 % y el 5 % de los píxeles: no lo
    mueven uno o dos píxeles sueltos.
    """
    x1, y1, x2, y2 = elemento["limites"]
    if x1 < 0 or y1 < 0 or x2 > imagen.width or y2 > imagen.height or x2 <= x1 or y2 <= y1:
        raise NoEncontrado("el botón está fuera de la captura")
    w, h = x2 - x1, y2 - y1
    caja = (round(x1 + fx1 * w), round(y1 + fy1 * h), round(x1 + fx2 * w), round(y1 + fy2 * h))
    img = imagen.crop(caja).convert("RGB")
    pixels = list(img.get_flattened_data()) if hasattr(img, "get_flattened_data") else list(img.getdata())
    valores = sorted((299 * r + 587 * g + 114 * b) / 1000 for r, g, b in pixels)
    if len(valores) < 4:
        raise NoEncontrado("el botón es demasiado pequeño para leer su estado")
    return valores[int(len(valores) * .95) - 1] - valores[int(len(valores) * .05)], valores[-1]


def brillo_alto(imagen, elemento, fx1, fy1, fx2, fy2):
    """Luminancia del 2 % más claro de una parte del botón (fracciones de su tamaño): ≥ 250 si hay blanco puro."""
    x1, y1, x2, y2 = elemento["limites"]
    if x1 < 0 or y1 < 0 or x2 > imagen.width or y2 > imagen.height or x2 <= x1 or y2 <= y1:
        raise NoEncontrado("el botón está fuera de la captura")
    w, h = x2 - x1, y2 - y1
    caja = (round(x1 + fx1 * w), round(y1 + fy1 * h), round(x1 + fx2 * w), round(y1 + fy2 * h))
    img = imagen.crop(caja).convert("RGB")
    pixels = list(img.get_flattened_data()) if hasattr(img, "get_flattened_data") else list(img.getdata())
    valores = sorted((299 * r + 587 * g + 114 * b) / 1000 for r, g, b in pixels)
    if len(valores) < 4:
        raise NoEncontrado("el botón es demasiado pequeño para leer su estado")
    return valores[int(len(valores) * .98) - 1]


def check_por_forma(imagen, elemento):
    """Lectura del icono Repost de un reel por la FORMA de su ✓, no por el color del video (1-12-2026).

    Con repost, Instagram dibuja una ✓ blanca pura entre las dos flechas, siempre en el mismo sitio del
    botón. Medido en 97 pantallas reales (576, 720, 1080 y 1440 px de ancho; @santiagoealcala, @neofitafer,
    @warrieta.gomez, @loginproject): con ✓, sus puntos son blancos al 100 % y los huecos de alrededor no
    (0 %); sin ✓, sus puntos son blancos al 0-16 %. Sobre la tela azul con fondo beige de @santiagoealcala
    (30-11-2026) las reglas de contraste daban «dudoso» en 13 teléfonos que sí tenían la ✓.
    - Si las flechas (blancas en los dos estados) no están donde se esperan, el icono no está alineado: None.
    - ✓ entera y huecos de otro color: True.  Puntos de la ✓ sin blanco: False (una ✓ los haría blancos).
    - Fondo tan blanco como el icono (diapositiva blanca): None, deciden las otras reglas.
    """
    x1, y1, x2, y2 = elemento["limites"]
    if x1 < 0 or y1 < 0 or x2 > imagen.width or y2 > imagen.height or x2 <= x1 or y2 <= y1:
        raise NoEncontrado("el botón está fuera de la captura")
    w, h = x2 - x1, y2 - y1
    if min(w, h) < 24:
        return None
    px = imagen.crop((x1, y1, x2, y2)).convert("L").load()
    r = max(1, round(.02 * w))  # tolera 1-3 px de desajuste del trazo

    def blanco(fx, fy):
        cx, cy = int(fx * w), int(fy * h)
        return max(px[min(w - 1, max(0, x)), min(h - 1, max(0, y))]
                   for x in range(cx - r, cx + r + 1) for y in range(cy - r, cy + r + 1)) >= 235

    def tramos(segmentos, puntos):
        return sum(blanco(ax + (bx - ax) * i / (puntos - 1), ay + (by - ay) * i / (puntos - 1))
                   for (ax, ay), (bx, by) in segmentos for i in range(puntos)) / (len(segmentos) * puntos)

    if tramos(FLECHAS_REPOST, 10) < .9:
        return None
    trazo = tramos(TRAZOS_CHECK, 25)
    huecos = [px[x, y] >= 235 for a, b, c, d in HUECOS_CHECK
              for x in range(round(a * w), round(c * w)) for y in range(round(b * h), round(d * h))]
    if trazo >= .9 and sum(huecos) / len(huecos) <= .3:
        return True
    if trazo <= .3:
        return False
    return None


def repost_feed(imagen, elemento):
    """Repost de una publicación del FEED por la forma de su icono (1-12-2026).

    En el feed el icono es oscuro sobre el fondo liso de la app (blanco; negro en modo oscuro) y no tiene
    contador. La regla anterior (tinta en el centro del botón) daba «repost puesto» en publicaciones sin ✓
    (8 de 23 en las pantallas guardadas): con el repost en el feed, esas se habrían quedado sin hacer.
    Ahora se localiza el icono (contorno de su tinta) y se mira la ✓ en su sitio. Medido en 114 pantallas
    reales del feed (576, 1080 y 1440 px): con ✓, sus puntos tienen tinta al 100 %; sin ✓, al 0-12 %.
    Devuelve None (no se toca) si alrededor no está el fondo liso de la app —p. ej. la vista de apps
    recientes encima, como en RFCN20CJ3WJ el 1-12-2026—, si el icono toca el borde del botón (cortado) o
    si no tiene la forma del icono.
    """
    x1, y1, x2, y2 = elemento["limites"]
    if x1 < 0 or y1 < 0 or x2 > imagen.width or y2 > imagen.height or x2 <= x1 or y2 <= y1:
        raise NoEncontrado("el botón está fuera de la captura")
    w, h = x2 - x1, y2 - y1
    if min(w, h) < 12:
        return None
    px = imagen.crop((x1, y1, x2, y2)).convert("L").load()
    borde = [px[x, y] for y in range(h) for x in range(w)
             if x < .12 * w or x >= .88 * w or y < .12 * h or y >= .88 * h]
    fondo = sorted(borde)[len(borde) // 2]
    if not (fondo >= 200 or fondo <= 60) or sum(abs(v - fondo) <= 30 for v in borde) / len(borde) < .85:
        return None
    tinta = [[abs(px[x, y] - fondo) >= 100 for x in range(w)] for y in range(h)]
    xs = [x for y in range(h) for x in range(w) if tinta[y][x]]
    ys = [y for y in range(h) for x in range(w) if tinta[y][x]]
    if not xs:
        return None
    gx1, gx2, gy1, gy2 = min(xs), max(xs) + 1, min(ys), max(ys) + 1
    gw, gh = gx2 - gx1, gy2 - gy1
    if gx1 == 0 or gy1 == 0 or gx2 == w or gy2 == h or not .7 <= gw / gh <= .88:
        return None
    r = max(1, round(.04 * gw))

    def con_tinta(u, v):
        cx, cy = int(gx1 + u * gw), int(gy1 + v * gh)
        return any(tinta[y][x] for y in range(max(0, cy - r), min(h, cy + r + 1))
                   for x in range(max(0, cx - r), min(w, cx + r + 1)))

    puntos = [con_tinta(ax + (bx - ax) * i / 11, ay + (by - ay) * i / 11)
              for (ax, ay), (bx, by) in TRAZOS_CHECK_FEED for i in range(12)]
    trazo = sum(puntos) / len(puntos)
    if trazo >= .8:
        return True
    if trazo <= .25:
        return False
    return None


def contador(es, accion):
    """Número del contador bajo el botón de un reel («Reposted 7 times», «Reposteado 16 veces»,
    «Like number is 22. View likes», «Número de Me gusta: 51. Ver Me gusta.»), o None si no hay
    uno solo o no es un número exacto («1.2K», «1,2 mil»)."""
    ident, patron, siguientes = CONTADORES[accion]
    textos = [(e.descripcion or e.texto).strip() for e in es if e.id == ident]
    if len(textos) != 1:
        return None
    m = patron.match(textos[0])
    if not m:
        return None
    numero = m.group(1).rstrip(".,")
    if m.group(2).lower() not in siguientes or not re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+|\d+", numero):
        return None
    return int(re.sub(r"\D", "", numero))


def cambio_de_contador(previo, actual, esperado):
    """True si el contador pasó de N a N+1 (activado) o de N a N−1 (retirado). Sin contador antes del toque
    (un reel con 0 reposts no lo muestra) solo vale verlo aparecer en 1 al activar.

    1-12-2026, RFCN801VW9A en vivo: Repost en un reel de @santiagoealcala → «Reposted 6 times» pasó a 7 al
    instante (y salió «Reposted · Undo» abajo); al quitarlo volvió a 6. El contador no depende del video:
    el 30-11 cuatro teléfonos pararon con «no se confirmó repost activado» con la ✓ puesta y el contador +1.
    """
    if actual is None:
        return False
    if previo is None:
        return esperado and actual == 1
    return actual == previo + (1 if esperado else -1)


def mismo_fondo(antes, despues, elemento):
    """True si el borde del botón (lo que hay detrás del icono) no cambió entre las dos capturas."""
    from PIL import ImageChops, ImageStat
    if antes.size != despues.size:
        return False
    x1, y1, x2, y2 = elemento["limites"]
    w, h = x2 - x1, y2 - y1
    for fx1, fy1, fx2, fy2 in ((0, 0, 1, .12), (0, .88, 1, 1), (0, 0, .12, 1), (.88, 0, 1, 1)):
        caja = (round(x1 + fx1 * w), round(y1 + fy1 * h), round(x1 + fx2 * w), round(y1 + fy2 * h))
        a, b = (img.crop(caja).convert("L") for img in (antes, despues))
        if ImageStat.Stat(ImageChops.difference(a, b)).mean[0] > 10:
            return False
    return True


def cambio_confirmado(antes, despues, elemento, accion, esperado):
    """Confirma el toque comparando el mismo botón antes y después, con el reel en pausa (mismo fotograma).

    25-11-2026 (@santiagoealcala, 5 teléfonos): el repost se hizo (✓ blanca y contador +1), pero detrás del icono
    había una pared con textura y la lectura absoluta no lo confirmaba: «no se confirmó repost activado» y el
    teléfono se paraba. Aquí no importa el color del video: si lo de alrededor del icono no cambió y el centro
    pasó de no tener blanco a tenerlo (o al revés), el botón cambió de estado. El corazón: de sin rojo a rojo
    macizo en el centro (o al revés).
    """
    if not mismo_fondo(antes, despues, elemento):
        return False
    if accion == "repost":
        b0, b1 = (brillo_alto(img, elemento, .42, .42, .58, .58) for img in (antes, despues))
        c0, c1 = (contraste_region(img, elemento, .42, .42, .58, .58)[0] for img in (antes, despues))
        if esperado:
            return b1 >= 240 and (b1 - b0 >= 40 or c1 - c0 >= 40)
        return b0 >= 240 and (b0 - b1 >= 40 or c0 - c1 >= 40)
    r0, r1 = (fracciones_icono(img, elemento, centro=True)[0] for img in (antes, despues))
    return (r1 >= .6 and r0 <= .1) if esperado else (r0 >= .6 and r1 <= .1)


def capturar(tel):
    return tel.ctrl.screenshot(tel.serie)[0]


def esperar_estado(tel, boton, accion, tipo, esperado, antes=None, es_antes=None):
    """Espera a ver el botón en el estado `esperado`. Con `antes` (captura justo antes del toque) también vale
    el cambio respecto a ella (cambio_confirmado), que no depende del color de lo que hay detrás del icono.
    Con `es_antes` (elementos leídos justo antes del toque, en un reel) también vale su contador: +1 al activar,
    −1 al retirar (cambio_de_contador). Si se mueve exactamente al revés lanza AlReves."""
    previo = contador(es_antes, accion) if es_antes is not None else None
    for _ in range(6):
        imagen = capturar(tel)
        try:
            if estado_visual(imagen, boton, accion, tipo) == esperado:
                return
        except NoEncontrado:
            pass
        try:
            if antes is not None and cambio_confirmado(antes, imagen, boton, accion, esperado):
                tel.log(f"{tipo}: {accion} {'activado' if esperado else 'retirado'} confirmado comparando el botón "
                        "con la captura de antes del toque")
                return
        except NoEncontrado:
            pass
        if es_antes is not None:
            try:
                actual = contador(leer(tel, limpieza=True), accion)
            except NoEncontrado:
                actual = None
            if cambio_de_contador(previo, actual, esperado):
                tel.log(f"{tipo}: {accion} {'activado' if esperado else 'retirado'} confirmado por su contador "
                        f"({'sin contador' if previo is None else previo} → {actual})")
                return
            if previo is not None and actual is not None and actual == previo + (-1 if esperado else 1):
                raise AlReves(f"el contador de {accion} pasó de {previo} a {actual}")
        time.sleep(0.5)
    raise NoEncontrado(f"no se confirmó {accion} {'activado' if esperado else 'retirado'}; no se repetirá el toque")


def pantalla_sin_cambios(antes, despues):
    """True si la mitad superior (cabecera del perfil y punto de pausa) sigue prácticamente igual."""
    from PIL import ImageChops, ImageStat
    if antes.size != despues.size:
        return False
    caja = (0, int(antes.height * .05), antes.width, int(antes.height * .55))
    a, b = (img.crop(caja).convert("L").resize((48, 64)) for img in (antes, despues))
    return ImageStat.Stat(ImageChops.difference(a, b)).mean[0] < 4


def esperar_cambio(tel, antes, segundos=6):
    """Devuelve una captura en cuanto la pantalla deja de ser `antes`.

    Evita el toque a ciegas sobre el perfil si el reel no llegó a abrirse: en ese
    punto de la cabecera puede haber un enlace, un botón o Seguir.
    """
    fin = time.monotonic() + segundos
    while True:
        imagen = capturar(tel)
        if not pantalla_sin_cambios(antes, imagen):
            return imagen
        if time.monotonic() >= fin:
            raise NoEncontrado("el reel no se abrió y el perfil sigue en pantalla; no se tocará a ciegas")
        tel.pausa(.5)


def cerrar_aviso_repost(tel, revisar=True):
    # La primera vez puede aparecer "Reposteaste el reel…". No se toca Anular (Undo).
    try:
        es = [Elemento(e) for e in tel.ctrl.elements(tel.serie)]
    except RuntimeError:
        return  # puede haber un globo animado; se verificará con la captura
    if revisar:
        revisar_bloqueo(es)  # sobre un aviso de Instagram no se toca nada, tampoco Cerrar
    if any(e.id == "igds_headline_headline" and AVISO_REPOST.match(e.texto.strip()) for e in es):
        cerrar = next((e for e in es if e.id == "igds_headline_primary_action_button"
                       and CERRAR_AVISO.match(e.descripcion.strip())), None)
        if cerrar is None:
            raise NoEncontrado("no se encontró Cerrar en el aviso de repost")
        x, y = cerrar.centro
        tel.ctrl.adb.shell(tel.serie, f"input tap {x} {y}")
        time.sleep(0.5)


def guardar_caso(tel, nombre, es, imagen):
    """Guarda la captura (PNG) y los elementos (JSON) de una lectura dudosa para poder estudiarla.

    Van a capturas\\casos_instagram. Guardar el caso nunca interrumpe la ronda.
    """
    try:
        carpeta = os.path.join(tel.cfg["capture_dir"], "casos_instagram")
        os.makedirs(carpeta, exist_ok=True)
        serie = re.sub(r"[^\w.-]", "_", str(tel.serie))
        base = os.path.join(carpeta, f"{serie}_{nombre}_{datetime.now():%Y%m%d_%H%M%S}")
        imagen.save(base + ".png")
        with open(base + ".json", "w", encoding="utf-8") as f:
            json.dump([dict(e) for e in es], f, ensure_ascii=False, indent=1)
        tel.log(f"pantalla guardada para revisar: {base}.png")
    except Exception:
        pass


def avanzar_fotograma(tel, es):
    """Reanuda un momento el reel en pausa y lo vuelve a pausar: los iconos quedan sobre otro fotograma."""
    botones = [e for e in es if e.id == "clips_pause_button" and REPRODUCIR.match(e.descripcion.strip())]
    if len(botones) != 1:
        raise NoEncontrado("el reel no está en pausa; no se puede cambiar el fotograma")
    tel.tocar(botones[0], espera=0)
    tel.pausa(1.5)
    tel.tocar(botones[0], espera=0)
    tel.esperar(segundos=5, id="clips_pause_button", desc=REPRODUCIR, exacto=True)


def leer_estados(tel, fila, tipo, hacer_repost):
    """Estado inicial de me gusta (y de repost, si se pide) con los controles leídos.

    Devuelve (inicio, like, repost). En un reel los iconos blancos se dibujan sobre el video: si el
    fotograma en pausa no deja distinguir un estado, se avanza un poco el video y se vuelve a leer
    (hasta 2 veces); lo que se leyó con seguridad en cualquier fotograma vale, porque el estado no
    cambia. Lo que siga dudoso no aparece en `inicio` (ese botón no se toca) y la pantalla se guarda
    en capturas\\casos_instagram. En el feed (fondo de la app) una duda sigue siendo un error.
    """
    acciones = ("like", "repost") if hacer_repost else ("like",)
    intentos = 3 if tipo == "reel" else 1
    inicio = {}
    for intento in range(intentos):
        es = leer(tel)
        like, repost = controles(es, tipo, fila["cuenta"])
        botones = {"like": like, "repost": repost}
        imagen = capturar(tel)
        duda = None
        for accion in acciones:
            if accion in inicio or botones[accion] is None:
                continue
            try:
                inicio[accion] = estado_visual(imagen, botones[accion], accion, tipo)
            except NoEncontrado as e:
                # En el feed una duda del me gusta es un error, como siempre. Una duda solo del repost
                # (1-12-2026, repost en el feed: icono cortado por el borde) no quita el me gusta.
                if tipo != "reel" and accion == "like":
                    raise
                duda = duda or e
        if duda is None:
            return inicio, like, repost
        if intento < intentos - 1:
            tel.log(f"{duda}: se avanza el reel un momento para leer los botones sobre otro fotograma")
            try:
                avanzar_fotograma(tel, es)
                continue
            except NoEncontrado as e:
                duda = e  # sin poder cambiar de fotograma se queda con lo ya leído
        guardar_caso(tel, "estado_dudoso", es, imagen)
        tel.log(f"{duda}: en {'este reel' if tipo == 'reel' else 'esta publicación'} solo se toca lo que se pudo "
                "leer y la ronda sigue")
        return inicio, like, repost


def ya_activo_confirmado(tel, fila, accion, tipo, lecturas=2):
    """True si `lecturas` lecturas nuevas (botones y captura) ven `accion` ya puesta; ante cualquier duda, False.

    Solo sirve para NO tocar: un estado que cambia entre lecturas sigue siendo un bloqueo.
    """
    for _ in range(lecturas):
        tel.pausa(.7)
        try:
            boton = dict(zip(("like", "repost"), controles(leer(tel), tipo, fila["cuenta"])))[accion]
            if boton is None or not estado_visual(capturar(tel), boton, accion, tipo):
                return False
        except NoEncontrado:
            return False
    return True


def interactuar(tel, p, fila, tipo):
    hacer_repost = p.get("hacer_repost", True)
    inicio, like, repost = leer_estados(tel, fila, tipo, hacer_repost)
    dudosas = [a for a, b in (("like", like), ("repost", repost if hacer_repost else None))
               if b is not None and a not in inicio]
    if dudosas and tipo == "reel":
        fila["notas"] += ("reel: no se tocó " + " ni ".join("me gusta" if a == "like" else "repost" for a in dudosas)
                          + " porque sobre su video no se distinguió si ya estaba. ")
    elif dudosas:
        fila["notas"] += "feed: no se tocó repost porque su icono no se veía entero. "
    if hacer_repost and not repost:
        fila["notas"] += "repost no disponible en la barra de esta publicación. "
    botones = {"like": like, "repost": repost}
    intentadas = []
    confirmadas = set()  # toques cuyo efecto se vio (por su color o comparando con la captura de antes)
    try:
        for accion in ("like", "repost") if hacer_repost else ("like",):
            boton = botones[accion]
            # Sin estado inicial leído (p. ej. Repost apareció después del me gusta) no se toca.
            if boton is None or inicio.get(accion, True):
                continue
            tel.revisar()
            # Al cambiar 99 a 100 me gusta puede moverse el resto de la barra del feed.
            es_antes = leer(tel)  # en un reel, también su contador antes del toque (esperar_estado)
            nuevos = controles(es_antes, tipo, fila["cuenta"])
            botones.update(zip(("like", "repost"), nuevos))
            boton = botones[accion]
            if boton is None:
                raise NoEncontrado(f"desapareció el control {accion}")
            antes = capturar(tel)  # también sirve para confirmar el toque comparando (cambio_confirmado)
            if estado_visual(antes, boton, accion, tipo):
                # 4-12-2026 (RFCN20D8X0P, RFCN20EBFHV): la primera lectura sobre el video dio «sin» y justo antes
                # del toque ya se ve puesto. Si dos lecturas más lo confirman, ya lo tenía: no se toca y se sigue.
                if not ya_activo_confirmado(tel, fila, accion, tipo):
                    raise Bloqueado("el estado cambió antes del toque; revisar el teléfono")
                inicio[accion] = True
                que = "me gusta" if accion == "like" else "repost"
                fila["notas"] += f"{tipo}: ya tenía {que} (la primera lectura del icono falló); no se tocó. "
                tel.log(f"{tipo}: {accion} ya estaba puesto (confirmado con dos lecturas más); no se toca")
                continue
            intentadas.append(accion)  # registrar antes de actuar, por si falla la confirmación
            tel.tocar(boton)
            # Los avisos de bloqueo aparecen justo después del toque: se buscan antes de seguir.
            if accion == "repost":
                cerrar_aviso_repost(tel)
            else:
                comprobar_bloqueo(tel)
            try:
                esperar_estado(tel, boton, accion, tipo, True, antes=antes,
                               es_antes=es_antes if tipo == "reel" else None)
            except AlReves as e:
                # La lectura del icono falló: el reel ya tenía esta interacción y el toque la quitó (el contador
                # bajó 1). Se vuelve a poner una sola vez y se confirma con el contador; no cuenta como nueva.
                tel.log(f"{tipo}: {e}: ya tenía {accion} y el toque lo quitó; se vuelve a poner")
                es_r, antes_r = leer(tel, limpieza=True), capturar(tel)
                x, y = boton.centro  # sin tel.tocar: reponerlo no se cancela con Detener (como la limpieza)
                tel.ctrl.adb.shell(tel.serie, f"input tap {x} {y}")
                time.sleep(0.6)
                if accion == "repost":
                    cerrar_aviso_repost(tel, revisar=False)
                try:
                    esperar_estado(tel, boton, accion, tipo, True, antes=antes_r, es_antes=es_r)
                except NoEncontrado as e2:
                    comprobar_bloqueo(tel)
                    fila["notas"] += (f"REVISAR: el reel ya tenía {accion}, el toque lo quitó y al volver a ponerlo "
                                      f"no se confirmó ({e2}). ")
                    raise Bloqueado(f"{accion} quitado sin querer y no confirmado al reponerlo; se detiene este "
                                    "teléfono (revisar el reel)") from e2
                intentadas.remove(accion)
                inicio[accion] = True
                fila["notas"] += (f"reel: ya tenía {'me gusta' if accion == 'like' else 'repost'} aunque el icono "
                                  "no lo mostraba claro; se dejó puesto. ")
                tel.log(f"{tipo}: {accion} vuelto a poner y confirmado por su contador")
                tel.pausa(p["pausa_min"], p["pausa_max"])
                continue
            except NoEncontrado as e:
                comprobar_bloqueo(tel)
                # Un toque sin confirmar no se repite ni se pasa a otra cuenta: puede ser un bloqueo.
                raise Bloqueado(f"{e}; se detiene este teléfono para no insistir "
                                "(revisar si Instagram mostró un aviso)") from e
            confirmadas.add(accion)
            fila["me gusta" if accion == "like" else "reposts"] += 1
            tel.log(f"{tipo}: {accion} confirmado")
            tel.pausa(p["pausa_min"], p["pausa_max"])
    finally:
        if p.get("revertir_prueba", True):
            fallos = []
            restauradas = set()
            # Sobre un aviso de Instagram no se toca nada: queda como reversión pendiente.
            try:
                aviso = bool(intentadas) and aviso_de_bloqueo(tel)
            except Exception:
                aviso = False  # sin lectura, la limpieza sigue con sus propias comprobaciones
            for accion in reversed(intentadas):
                boton = botones[accion]
                if aviso:
                    fallos.append((accion, "Instagram muestra un aviso en pantalla; no se tocó nada"))
                    continue
                try:
                    # La limpieza no se cancela con Detener: solo revierte lo añadido aquí.
                    if accion == "repost":
                        cerrar_aviso_repost(tel, revisar=False)
                    antes_r = capturar(tel)
                    try:
                        activo = estado_visual(antes_r, boton, accion, tipo)
                    except NoEncontrado:
                        if accion not in confirmadas:
                            raise  # sin saber si el toque hizo efecto no se toca a ciegas: reversión pendiente
                        # Se confirmó activado hace un momento (por su color o comparando) y no se tocó nada más:
                        # sigue activado aunque el fondo no deje leerlo.
                        activo = True
                    es_r = leer(tel, limpieza=True) if activo and tipo == "reel" else None
                    if activo:
                        x, y = boton.centro
                        tel.ctrl.adb.shell(tel.serie, f"input tap {x} {y}")
                    esperar_estado(tel, boton, accion, tipo, False, antes=antes_r if activo else None, es_antes=es_r)
                    restauradas.add(accion)
                    tel.log(f"{tipo}: {accion} de prueba retirado y comprobado")
                except Exception as e:
                    fallos.append((accion, str(e)))
            # La retirada del like también puede desplazar Repost. Confirmar otra vez
            # con los rectángulos actuales antes de declarar una reversión pendiente.
            if intentadas:
                try:
                    finales = dict(zip(("like", "repost"), controles(leer(tel, limpieza=True), tipo, fila["cuenta"])))
                    imagen_final = capturar(tel)
                    for accion in intentadas:
                        boton = finales[accion]
                        if boton is not None and not estado_visual(imagen_final, boton, accion, tipo):
                            restauradas.add(accion)
                        else:
                            restauradas.discard(accion)
                    fallos = [(a, error) for a, error in fallos if a not in restauradas]
                    for accion in intentadas:
                        if accion not in restauradas and not any(a == accion for a, _ in fallos):
                            fallos.append((accion, "estado final distinto al inicial"))
                except Exception as e:
                    if len(restauradas) != len(intentadas):
                        fallos.append(("verificación final", str(e)))
            fila["revertidos"] += len(restauradas)
            if fallos:
                fila["notas"] += "REVERSIÓN PENDIENTE: " + "; ".join(f"{a}: {e}" for a, e in fallos) + ". "
                raise Bloqueado("no se pudo confirmar la reversión; revisar este teléfono antes de continuar")
    # Con algún estado dudoso no se sabe si el reel ya tenía todo: la ronda sigue con el siguiente.
    return not dudosas and all(inicio.values())


def progreso_reel(imagen, barra):
    """Lee la barra gris del reproductor; rechaza imágenes sin dos tramos fiables.

    La UI validada dibuja el avance claro desde la izquierda y el resto oscuro.
    Solo acepta filas prácticamente uniformes, no colores del video de fondo.
    """
    x1, y1, x2, y2 = barra["limites"]
    if not (0 <= x1 < x2 <= imagen.width and 0 <= y1 < y2 <= imagen.height):
        return None
    rgb = imagen.convert("RGB")
    ancho = x2-x1
    if ancho < 100:
        return None
    candidatos = []
    for y in range(y1, y2):
        pixeles = [rgb.getpixel((x, y)) for x in range(x1, x2)]
        # Track oscuro y relleno claro, ambos grises: el video no es una barra.
        tipos = [1 if max(c)-min(c) <= 4 and 130 <= sum(c)/3 <= 240 else
                 0 if max(c)-min(c) <= 4 and 25 <= sum(c)/3 <= 100 else -1 for c in pixeles]
        corte = next((i for i, valor in enumerate(tipos) if valor != 1), ancho)
        # El borde entre los dos tramos suele salir suavizado: 1 o 2 píxeles de un gris
        # intermedio (uniforme). Sin admitirlos, la lectura fallaba según dónde cayera el borde.
        resto = corte
        while (resto < min(corte + 2, ancho) and tipos[resto] == -1
               and max(pixeles[resto]) - min(pixeles[resto]) <= 4 and 25 <= sum(pixeles[resto])/3 <= 240):
            resto += 1
        if all(v == 0 for v in tipos[resto:]):
            candidatos.append((y, corte/ancho))
    # 23-11-2026 (neofitafer): un video gris uniforme justo encima de la barra parecía otra barra
    # «llena» (100 %) y anulaba la lectura. La barra es la franja de abajo del control: se toma solo
    # el tramo de filas seguidas y coincidentes que llega al borde inferior. La barra es fina (un
    # 25-30 % del control): un tramo de más de la mitad es video uniforme, no barra.
    tramo = []
    for y, valor in reversed(candidatos):
        if tramo and (tramo[-1][0]-y != 1 or abs(valor-tramo[0][1]) > .01):
            break
        tramo.append((y, valor))
    if len(tramo) < 2 or len(tramo) > (y2-y1)*.5 or tramo[0][0] < y2-1-max(1, round((y2-y1)*.25)):
        return None
    candidatos = [valor for _, valor in tramo]
    if max(candidatos)-min(candidatos) > .01:
        return None
    return sum(candidatos)/len(candidatos)


def misma_interfaz(antes, despues):
    """True si la barra «Añadir comentario» de abajo sigue igual: se sigue en la pantalla del reel.

    Esa franja no es video, así que no cambia mientras el reel se reproduce.
    """
    from PIL import ImageChops, ImageStat
    if antes.size != despues.size:
        return False
    caja = (0, int(antes.height * .875), antes.width, int(antes.height * .935))
    a, b = (img.crop(caja).convert("L").resize((64, 8)) for img in (antes, despues))
    return ImageStat.Stat(ImageChops.difference(a, b)).mean[0] < 6


def ver_por_tiempo(tel, p, fila, boton, motivo):
    """Sin una barra legible no se puede confirmar el final: se reproduce un tiempo fijo y se sigue.

    23-11-2026 (neofitafer): los videos horizontales no tienen barra de progreso ni en pausa ni
    al reproducirse. No cuenta como reel completo; queda anotado. Antes de pausar se comprueba
    con la captura que la pantalla sigue siendo la del reel; si no, no se toca a ciegas.
    """
    segundos = min(float(p.get("limite_reel_segundos", 600)), SEGUNDOS_SIN_BARRA)
    antes = capturar(tel)
    tel.log(f"{motivo}: se reproduce {segundos:g} s y la ronda sigue (sin confirmar el final)")
    inicio = time.monotonic()
    try:
        tel.tocar(boton, espera=0)
        while time.monotonic()-inicio < segundos:
            tel.revisar()
            tel.progreso(f"Viendo reel por tiempo · {time.monotonic()-inicio:.0f} de {segundos:g} s")
            tel.pausa(1)
    finally:
        if misma_interfaz(antes, capturar(tel)):
            x, y = boton.centro
            tel.ctrl.adb.shell(tel.serie, f"input tap {x} {y}")
    tel.esperar(segundos=3, id="clips_pause_button", desc=REPRODUCIR, exacto=True)
    es = leer(tel)
    if not autor_correcto(es, fila["cuenta"], "reel") or not any(
            e.id == "clips_pause_button" and REPRODUCIR.match(e.descripcion.strip()) for e in es):
        raise NoEncontrado("no se confirmó el mismo reel pausado después de verlo")
    fila["notas"] += f"{motivo}: reproducido {segundos:g} s. "


def en_pausa(es):
    return any(e.id == "clips_pause_button" and REPRODUCIR.match(e.descripcion.strip()) for e in es)


def pausar_reel(tel, fila, es, toques=2):
    """Devuelve los elementos con el reel en pausa; si no lo consigue, los últimos que leyó (sin error).

    4-12-2026: con 27 teléfonos abriendo el mismo reel a la vez, en 19 el toque para pausar llegó mientras el
    video cargaba y no hizo efecto: sin el botón «Play» no se podía ver el reel completo. Si falta, se toca otra
    vez el video (solo si se reconoce el autor del reel) y se espera el botón. Entre toques hay al menos 1,5 s:
    dos toques seguidos sobre el video serían un doble toque, que en Instagram da me gusta.
    """
    for toque in range(toques + 1):
        if en_pausa(es) or not autor_correcto(es, fila["cuenta"], "reel"):
            return es
        if toque == toques:
            break
        tel.pausa(1.5)
        imagen = capturar(tel)
        tel.log("el reel no quedó en pausa; se toca otra vez el video")
        tel.tocar((imagen.width * 0.35, imagen.height * 0.32))
        try:
            tel.esperar(segundos=5, id="clips_pause_button", desc=REPRODUCIR, exacto=True)
        except NoEncontrado:
            pass
        es = leer(tel)
    guardar_caso(tel, "reel_sin_pausa", es, capturar(tel))
    return es


def ver_completo(tel, p, fila, es):
    barras = [e for e in es if e.id == "scrubber"]
    botones = [e for e in es if e.id == "clips_pause_button" and REPRODUCIR.match(e.descripcion.strip())]
    if len(botones) == 1 and not barras:
        return ver_por_tiempo(tel, p, fila, botones[0], "reel sin barra de progreso")
    if len(barras) != 1 or len(botones) != 1:
        raise NoEncontrado("no se identificaron la barra y el control de reproducción del reel pausado")
    barra, boton = barras[0], botones[0]
    inicial = progreso_reel(capturar(tel), barra)
    if inicial is None:
        tel.pausa(1)
        inicial = progreso_reel(capturar(tel), barra)
    if inicial is None:
        return ver_por_tiempo(tel, p, fila, boton, "no se pudo leer la barra de progreso del reel")
    # Si ya empezó, primero esperar al reinicio y luego una vuelta completa.
    vueltas_necesarias = 1 if inicial <= .02 else 2
    vueltas, anterior = 0, inicial
    limite = float(p.get("limite_reel_segundos", 600))
    inicio = time.monotonic()
    ultima_lectura = inicio
    tel.log("Viendo reel completo; esperando el final de la reproducción")
    try:
        tel.tocar(boton, espera=0)
        while time.monotonic()-inicio < limite:
            tel.revisar()
            actual = progreso_reel(capturar(tel), barra)
            ahora = time.monotonic()
            if actual is None:
                if ahora-ultima_lectura > 10:
                    raise NoEncontrado("se perdió la barra de reproducción; no se confirmó el reel completo")
            else:
                # Una caída de ≥90 % a ≤15 % solo puede ser un reinicio; 6 s de margen por si
                # alguna captura intermedia no se pudo leer.
                if anterior >= .90 and actual <= .15 and ahora-ultima_lectura <= 6:
                    vueltas += 1
                    if vueltas >= vueltas_necesarias:
                        break
                anterior, ultima_lectura = actual, ahora
                tel.progreso(f"Viendo reel · {actual:.0%} · {ahora-inicio:.0f} s")
            tel.pausa(.5)
        else:
            raise NoEncontrado(f"no se confirmó el final del reel en {limite:g} s (límite de espera)")
    finally:
        # Pausar incluso al pulsar Detener, únicamente si aún se reconoce la barra. Se prueban
        # varias capturas: una sola lectura fallida dejaba el reel sonando y la cuenta en error.
        if any(progreso_reel(capturar(tel), barra) is not None for _ in range(5)):
            x, y = boton.centro
            tel.ctrl.adb.shell(tel.serie, f"input tap {x} {y}")
    # El toque y la actualización de accesibilidad no terminan al mismo tiempo.
    tel.esperar(segundos=3, id="clips_pause_button", desc=REPRODUCIR, exacto=True)
    es = leer(tel)
    if not autor_correcto(es, fila["cuenta"], "reel") or not any(
            e.id == "clips_pause_button" and REPRODUCIR.match(e.descripcion.strip()) for e in es):
        raise NoEncontrado("no se confirmó el mismo reel pausado después de verlo")
    fila["reels completos"] = fila.get("reels completos", 0)+1
    tel.log("Reel completo confirmado por el reinicio de su barra de reproducción")


def ronda_reels(tel, p, fila):
    abrir_pestana(tel, "Reels")
    cantidad = int(p["reels_por_cuenta"])
    indices = None
    for turno in range(cantidad):
        tel.esperar(id="action_bar_title", texto=fila["cuenta"], exacto=True)
        cards = cuadricula(tel, "reel", fila["cuenta"], cantidad if indices is None else indices[turno] + 1)
        if indices is None:
            if p.get("seleccion_reels", OPCIONES["seleccion_reels"][0]) == "Al azar (visibles)":
                if cantidad > len(cards):
                    raise NoEncontrado(f"se pidieron {cantidad} reels al azar, pero solo se identifican {len(cards)} completos visibles")
                indices = random.sample(range(len(cards)), cantidad)
            else:
                indices = list(range(cantidad))
        indice = indices[turno]
        if indice >= len(cards):
            guardar_caso(tel, "sin_reels_visibles", leer(tel), capturar(tel))
            raise NoEncontrado(f"solo hay {len(cards)} reels propios completos visibles; no se abrirán celdas no identificadas")
        tel.progreso(f"Reel {turno+1}/{cantidad} · posición {indice+1} del perfil")
        perfil = capturar(tel)
        tel.tocar(cards[indice])
        # Pausar antes de pedir uiautomator: el video en marcha puede impedir el estado idle.
        # El toque es a ciegas, así que solo se hace cuando las capturas confirman que el
        # perfil ya no está en pantalla.
        imagen = esperar_cambio(tel, perfil)
        tel.tocar((imagen.width * 0.35, imagen.height * 0.32))
        tel.esperar(id="clips_author_username", texto=re.compile(r"^" + re.escape(fila["cuenta"]) + r"\s*$"))
        es = pausar_reel(tel, fila, leer(tel))  # 4-12-2026: si el primer toque no lo pausó, otro (ver pausar_reel)
        if p.get("ver_reel_completo", False):
            ver_completo(tel, p, fila, es)
        ya_estaba = interactuar(tel, p, fila, "reel")
        fila["reels revisados"] += 1
        tel.atras()
        tel.esperar(id="profile_tab_icon_view", desc="Reels", exacto=True)
        if ya_estaba:
            fila["notas"] += "se detuvo en un reel que ya tenía todas las interacciones. "
            return


def ronda_feed(tel, p, fila):
    # 1-12-2026: «repost en feed» (por defecto sí). Sin ella, en el feed solo me gusta, en los dos modos.
    p = {**p, "hacer_repost": bool(p.get("hacer_repost", True) and p.get("repost_en_feed", True))}
    if p.get("seleccion_posts") == "Recorrer y elegir al azar":
        return recorrer_posts(tel, p, fila)
    # «Las más recientes» y la antigua «Primera publicación»: me gusta a las posts_a_ver más recientes.
    return feed_recientes(tel, p, fila)


def posts_visibles(es, imagen, cuenta):
    """Separa publicaciones por cabecera y acepta fotos completas con sus controles.

    La identidad combina cabecera y contenido de la imagen; los contadores de
    me gusta y las posiciones en pantalla nunca identifican una publicación.
    """
    headers = sorted((e for e in es if e.id == "row_feed_profile_header"), key=lambda e:e["limites"][1])
    posts = []
    for i, header in enumerate(headers):
        arriba = header["limites"][1]
        abajo = headers[i+1]["limites"][1] if i+1 < len(headers) else imagen.height
        if arriba < 0 or header["limites"][3] > imagen.height:
            continue
        grupo = [e for e in es if arriba <= e.centro[1] < abajo]
        if not autor_correcto(grupo, cuenta, "feed") or re.search(r"\b(video|reel)\b", header.descripcion, re.I):
            continue
        fotos = [e for e in grupo if e.id == "row_feed_photo_imageview"]
        likes = [e for e in grupo if e.id == "row_feed_button_like"]
        if len(fotos) != 1 or len(likes) != 1:
            continue
        x1,y1,x2,y2 = fotos[0]["limites"]
        if not (0 <= x1 < x2 <= imagen.width and header["limites"][3] <= y1 < y2 <= min(abajo, imagen.height)):
            continue
        if not all(0 <= e["limites"][1] < e["limites"][3] <= min(abajo, imagen.height) for e in likes):
            continue
        # No tomar una imagen recortada por el borde de la pantalla como otra foto.
        if y2 >= imagen.height-4 or y2-y1 < 150:
            continue
        miniatura = imagen.crop((x1,y1,x2,y2)).convert("RGB").resize((24,24))
        # Instagram superpone notas y avatares cambiantes en la esquina inferior
        # izquierda. Esa capa no pertenece a la foto y no debe cambiar su identidad.
        miniatura.paste((0, 0, 0), (0, 12, 12, 24))
        clave = hashlib.sha256(header.descripcion.strip().encode()+miniatura.tobytes()).hexdigest()
        reposts = [e for e in grupo if e.descripcion.strip().lower() in DESC_REPOST]
        posts.append({"clave":clave, "cabecera":header.descripcion, "elementos":grupo, "repost":len(reposts)==1})
    return posts


def alinear_cabecera(tel, es, imagen, descripcion=None):
    headers = [e for e in es if e.id == "row_feed_profile_header" and
               (e.descripcion == descripcion if descripcion else e["limites"][1] > imagen.height*.35)]
    if not headers:
        return False
    header = headers[0]
    delta = header["limites"][1]-imagen.height*.15
    if abs(delta) < 25:
        return False
    x, inicio = int(imagen.width*.5), int(imagen.height*.7)
    fin = int(max(imagen.height*.15, min(imagen.height*.85, inicio-delta)))
    tel._shell(f"input swipe {x} {inicio} {x} {fin} 400")
    tel.pausa(.8)
    return True


def huella_feed(es):
    return tuple((e.id, e.descripcion, tuple(e["limites"])) for e in es
                 if e.id in ("row_feed_profile_header", "row_feed_photo_imageview"))


def recorrer_posts(tel, p, fila):
    abrir_pestana(tel, "Publicaciones")
    cards = cuadricula(tel, "feed", fila["cuenta"])
    fotos = [card for card in cards if TIPO_FOTO.match(card.descripcion)]
    if not fotos:
        raise NoEncontrado("no hay fotos completas identificadas en la cuadrícula para iniciar el recorrido")
    tel.tocar(fotos[0])
    cantidad = int(p.get("posts_a_ver", 5))
    limite = 3*cantidad+6
    vistos, elegibles, cabeceras = {}, [], {}
    anterior, quieto = None, 0
    fila["posts vistos"] = 0
    # Primero se recorre; elegir entre lo realmente encontrado evita escoger una
    # posición inexistente si el perfil tiene menos publicaciones que lo pedido.
    for paso in range(limite+1):
        tel.revisar()
        es = leer(tel)
        imagen = capturar(tel)
        huella = huella_feed(es)
        quieto = quieto+1 if huella == anterior else 0
        anterior = huella
        actuales = posts_visibles(es, imagen, fila["cuenta"])
        nuevos = 0
        for post in actuales:
            if post["clave"] in vistos:
                continue
            vistos[post["clave"]] = len(vistos)+1
            cabeceras[post["clave"]] = post["cabecera"]
            nuevos += 1
            fila["posts vistos"] = len(vistos)
            if post["repost"] or not p.get("hacer_repost", True):
                elegibles.append(post["clave"])
            tel.log(f"Publicación {len(vistos)}/{cantidad}: lectura sin interacciones")
            tel.pausa(p["pausa_min"], p["pausa_max"])
            if len(vistos) >= cantidad:
                break
        if len(vistos) >= cantidad or paso == limite or quieto >= 2:
            break
        if not nuevos and alinear_cabecera(tel, es, imagen):
            continue
        tel.deslizar("arriba")
    if not elegibles:
        pedidos = "me gusta y repost" if p.get("hacer_repost", True) else "me gusta"
        raise NoEncontrado(f"no se identificaron fotos completas del perfil con controles de {pedidos}; no se interactuó")
    if len(vistos) < cantidad:
        fila["notas"] += f"se identificaron {len(vistos)} de {cantidad} fotos dentro del límite de desplazamientos. "
    objetivo = random.choice(elegibles)
    fila["post elegido"] = vistos[objetivo]
    tel.log(f"Elegida al azar la publicación {vistos[objetivo]} entre {len(elegibles)} elegibles")
    # El desplazamiento inverso no recorre exactamente la misma distancia por
    # gesto: reservar margen para recuperar la cabecera y la imagen completas.
    limite_vuelta = 2*limite+4
    # Volver a localizar la elegida con una lectura nueva, nunca tocar coordenadas guardadas.
    for paso in range(limite_vuelta+1):
        tel.revisar()
        es, imagen = leer(tel), capturar(tel)
        actuales = posts_visibles(es, imagen, fila["cuenta"])
        if any(post["clave"] == objetivo for post in actuales):
            tel._instagram_feed_objetivo = objetivo
            tel._instagram_feed_cuenta = fila["cuenta"]
            try:
                ya_estaba = interactuar(tel, p, fila, "feed")
            finally:
                tel._instagram_feed_objetivo = None
                tel._instagram_feed_cuenta = None
            fila["feed"] = "ya estaba" if ya_estaba else ("probado y revertido" if p.get("revertir_prueba", True) else "hecho")
            tel.atras()
            return
        if paso < limite_vuelta:
            if alinear_cabecera(tel, es, imagen, cabeceras[objetivo]):
                continue
            tel.deslizar("abajo")
    raise NoEncontrado("no se pudo volver a identificar la publicación elegida; no se interactuó con otra")


# --- «Las más recientes (me gusta a cada una)» ------------------------------------------------------
# 24-11-2026 (@neofitafer, posts_a_ver 20): con «Primera publicación» el feed solo miraba la primera
# celda y, como era un reel, quedaba «saltado (reel)» en todos los teléfonos. Al abrir una celda de la
# cuadrícula, Instagram muestra el feed de la cuenta («Posts»/«Publicaciones») con todas sus
# publicaciones en orden: fotos, carruseles y reels. Cada una tiene su cabecera arriba y, bajo la imagen,
# la barra de botones sobre el fondo de la app (no sobre el video), así que el corazón se lee con las
# reglas del feed. Se recorre de una en una: la publicación se deja arriba, se le da me gusta (con las
# mismas comprobaciones de siempre) y se sube hasta la siguiente. Nunca se toca la barra superior
# (allí está «Follow»/«Seguir»), ni se empieza un deslizamiento sobre un botón.

def zona_feed(es, imagen):
    """(arriba, abajo) de la parte visible del feed: bajo su barra superior y sobre la barra de navegación.

    25-11-2026 (RFCN809KCBJ, @neofitafer): Instagram cambió la barra de «Posts». Ya no hay `action_bar`, sino
    `action_bar_new_title_container` + `action_bar_button_back` + `follow_button` (fondo en 145), y la lista que
    ve uiautomator termina en y=1148 aunque en pantalla los botones se dibujan hasta 1203 (tampoco salen ya
    los botones de Android). Con la zona mal (0-1280) la ronda subía la primera publicación bajo la barra y
    la perdía: «no se volvió a ver la publicación siguiente del feed».
    """
    alto = imagen.height
    arriba = max([e["limites"][3] for e in es if (e.id.startswith("action_bar") or e.id == "follow_button")
                  and e["limites"][1] < alto * .2 and e["limites"][3] < alto * .25] or [0])
    nav = [e["limites"][1] for e in es
           if e.id in ("home", "back", "recent_apps") and e["limites"][1] > alto * .8]
    abajo = min(nav or [alto])
    # Fondo real de la lista: lo más bajo que llega su contenido, si llega casi al final (está recortado ahí).
    contenido = max([e["limites"][3] for e in es if e["limites"][1] >= arriba - 2 and e["limites"][3] <= abajo
                     and e["limites"][3] > e["limites"][1] and e.id not in ("home", "back", "recent_apps")] or [0])
    if contenido >= alto * .85:
        abajo = min(abajo, contenido)
    return arriba, abajo


def publicaciones_en_pantalla(es, imagen, cuenta):
    """Publicaciones del feed con la cabecera entera a la vista, de arriba abajo.

    De cada una: su cabecera y la descripción de su imagen sin contadores (para reconocerla), su autor,
    la altura de su cabecera, sus elementos (de su cabecera a la siguiente) y su botón Me gusta solo si
    se ve entero. Los contadores de me gusta nunca la identifican: cambian al darle me gusta.
    """
    arriba, abajo = zona_feed(es, imagen)
    cabeceras = sorted((e for e in es if e.id == "row_feed_profile_header"
                        and e["limites"][1] >= arriba - 2 and e["limites"][3] <= abajo),
                       key=lambda e: e["limites"][1])
    posts = []
    for i, cabecera in enumerate(cabeceras):
        y0 = cabecera["limites"][1]
        y1 = cabeceras[i + 1]["limites"][1] if i + 1 < len(cabeceras) else abajo
        grupo = [e for e in es if y0 <= e.centro[1] < y1]
        nombres = [e for e in grupo if e.id == "row_feed_photo_profile_name"]
        if not nombres:
            continue  # cabecera medio tapada por la barra superior: no se sabe de quién es
        likes = [e for e in grupo if e.id == "row_feed_button_like"]
        like = None
        if len(likes) == 1:
            x1, ly1, x2, ly2 = likes[0]["limites"]
            # Entero: dentro de su publicación y de la zona visible, y casi cuadrado (cortado por la
            # barra de navegación sale bajito: 39x27 en RFCN809KCBJ).
            if y0 <= ly1 and ly2 <= min(y1, abajo) and x2 > x1 and ly2 - ly1 >= .8 * (x2 - x1):
                like = likes[0]
        posts.append({
            "cabecera": cabecera.descripcion.strip(),
            "media": tuple(e.descripcion.split(",", 1)[0].strip() for e in grupo
                           if e.id in MEDIA_FEED and e.descripcion.strip()),
            "autor": cuenta if cuenta in autores_de(nombres[0].texto) else _sin_formato(nombres[0].texto),
            "arriba": y0, "elementos": grupo, "like": like,
        })
    return posts


def misma_publicacion(a, b):
    """Misma cabecera (los números, como «18 hours ago», pueden avanzar) y misma imagen si las dos se ven."""
    def cabecera(q):
        return re.sub(r"\d+", "#", q["cabecera"])
    return cabecera(a) == cabecera(b) and (not a["media"] or not b["media"] or a["media"] == b["media"])


def la_mas_cercana(posts, objetivo, y, distancia):
    """La publicación igual a `objetivo` más cerca de la altura `y` (a no más de `distancia`)."""
    cerca = sorted((abs(q["arriba"] - y), i) for i, q in enumerate(posts)
                   if misma_publicacion(q, objetivo) and abs(q["arriba"] - y) <= distancia)
    return posts[cerca[0][1]] if cerca else None


def leer_feed(tel, segundos=5):
    """Lectura del feed cuando dos lecturas seguidas ven igual las cabeceras y los botones Me gusta."""
    fin = time.monotonic() + segundos
    anterior = None
    while True:
        es = leer(tel)
        huella = tuple((e.id, e.descripcion, tuple(e["limites"])) for e in es
                       if e.id in ("row_feed_profile_header", "row_feed_button_like"))
        if huella == anterior or time.monotonic() >= fin:
            return es
        anterior = huella
        tel.pausa(.5)


def _sobre_boton(es, x, y, ancho, alto=None):
    """True si (x, y) cae sobre un botón o un icono. La imagen o el video de la publicación no cuentan
    como botón (ni otras superficies grandes): el deslizamiento empieza moviéndose y, como nunca es más
    corto que DESLIZAR_MINIMO, Android no lo toma por un toque."""
    for e in es:
        x1, y1, x2, y2 = e["limites"]
        if not (x1 <= x <= x2 and y1 <= y <= y2) or e.id in MEDIA_FEED:
            continue
        if alto and x2 - x1 >= ancho * .6 and y2 - y1 >= alto * .15:
            continue  # imagen, video o contenedor de la publicación
        # «tocable» no se usa: el corazón del feed llega como no tocable en algunos teléfonos.
        if (e.get("clase", "") == "Button" or "button" in e.id or "follow" in e.id
                or (e.get("clase", "") == "ImageView" and x2 - x1 < ancho * .3)
                or CONTROL_SOCIAL.search(f"{e.texto} {e.descripcion} {e.id}")):
            return True
    return False


def desplazar_feed(tel, es, imagen, delta):
    """Sube el feed unos `delta` píxeles (negativo: lo baja) con un deslizamiento lento que no empieza
    sobre ningún botón. Recorre como mucho lo que cabe en la zona visible; devuelve lo que pidió mover."""
    arriba, abajo = zona_feed(es, imagen)
    margen = int(imagen.height * .04)
    filas = (.85, .8, .75, .7, .65, .6) if delta > 0 else (.3, .35, .4, .45, .5)
    for fy in filas:
        for fx in (.5, .62, .38, .75):
            x, y = int(imagen.width * fx), int(imagen.height * fy)
            if not arriba + margen <= y <= abajo - margen or _sobre_boton(es, x, y, imagen.width, imagen.height):
                continue
            fin = max(arriba + margen, min(abajo - margen, y - delta))
            if abs(y - fin) < imagen.height * DESLIZAR_MINIMO:
                return 0  # tan corto, Android podría tomarlo por un toque sobre la publicación
            # Despacio para que la lista no siga por inercia y deje atrás una publicación.
            ms = int(min(3000, max(1200, abs(y - fin) * 2.5)))
            tel._shell(f"input swipe {x} {y} {x} {fin} {ms}")
            tel.pausa(1)
            return y - fin
    guardar_caso(tel, "feed_sin_sitio_para_deslizar", es, imagen)
    raise NoEncontrado("no hay un sitio libre de botones para deslizar el feed; no se tocará nada")


def poner_arriba(tel, cuenta, objetivo=None, intentos=6):
    """Deja la publicación `objetivo` con su cabecera justo bajo la barra superior (o al menos con su botón
    Me gusta entero a la vista) y la devuelve leída ahí. Sin objetivo, la primera que se vea entera.

    Se reconoce por su cabecera e imagen y, si hubiera dos iguales a la vista, por la altura a la que
    debía quedar después de deslizar. Si la lista corrió de más y la tapó, se baja un poco a buscarla.
    """
    y = objetivo["arriba"] if objetivo else None
    movido = 0
    for intento in range(intentos):
        es = leer_feed(tel)
        imagen = capturar(tel)
        arriba, abajo = zona_feed(es, imagen)
        posts = publicaciones_en_pantalla(es, imagen, cuenta)
        if objetivo is None:
            q = posts[0] if posts else None
        else:
            q = la_mas_cercana(posts, objetivo, y, imagen.height * .3)
        if q is None:
            if objetivo is not None and movido > 0 and intento < intentos - 1:
                tel.log("El feed corrió de más y tapó la publicación siguiente; se baja un poco para buscarla")
                movido = desplazar_feed(tel, es, imagen, -int((abajo - arriba) * .25))
                y -= movido * INERCIA_FEED
                continue
            raise NoEncontrado("no se volvió a ver la publicación siguiente del feed; no se tocará otra")
        # Pegada a la barra superior: a un reel (≈ 1,57 veces más alto que ancho) le cabe justo su barra de
        # botones encima de la barra de navegación en los S20 (RFCN809KCBJ: corazón en 1147-1186 de 1203).
        delta = q["arriba"] - (arriba + 2)
        if q["like"] is not None or abs(delta) <= 4 or intento == intentos - 1:
            return q
        # Aun despacio, la lista corre algo más de lo pedido (7-10 % medido en RFCN809KCBJ). En los tramos
        # largos se pide el 75 % y se ajusta en la vuelta siguiente: así la cabecera no pasa bajo la barra.
        # En los cortos Android se come unos píxeles al empezar: se piden unos de más (si la cabecera
        # queda un poco bajo la barra, su nombre sigue a la vista y se reconoce igual).
        pedir = int(delta * .75) if delta >= imagen.height * .1 else delta + int(imagen.height * .008)
        if 0 < pedir < imagen.height * DESLIZAR_MINIMO:
            # Falta muy poco: un gesto tan corto podría ser un toque. Primero se baja un poco la lista y en
            # la vuelta siguiente se sube lo que falte, ya con un gesto largo.
            pedir = -int(imagen.height * DESLIZAR_MINIMO * 1.5)
        movido = desplazar_feed(tel, es, imagen, pedir)
        objetivo, y = q, q["arriba"] - movido * INERCIA_FEED
    raise NoEncontrado("no se pudo colocar la publicación del feed")  # no se llega aquí


def like_entero(e, arriba, abajo):
    x1, y1, x2, y2 = e["limites"]
    return arriba <= y1 and y2 <= abajo and x2 > x1 and y2 - y1 >= .8 * (x2 - x1)


def bajar_hasta_el_corazon(tel, cuenta, actual, pasos=6):
    """Publicación más alta que la zona visible (fotos 4:5 en RFCN20J7MQL, 1440x2560): con su cabecera ya
    comprobada arriba, se sube la lista de poco en poco hasta que asome su corazón entero.

    Lo que queda por encima de la primera cabecera siguiente es de esta publicación (la anterior ya salió
    por arriba y la siguiente empieza en su cabecera), así que el primer corazón que aparece ahí es el suyo.
    Devuelve (objetivo para leer() o None si no aparece, altura estimada de su cabecera).
    """
    y = actual["arriba"]
    for paso in range(pasos):
        es = leer_feed(tel)
        imagen = capturar(tel)
        arriba, abajo = zona_feed(es, imagen)
        tope = min([e["limites"][1] for e in es if e.id == "row_feed_profile_header"
                    and e["limites"][1] > y + imagen.height * .05] or [abajo])
        likes = [e for e in es if e.id == "row_feed_button_like" and e.centro[1] < tope]
        enteros = [e for e in likes if like_entero(e, arriba, min(tope, abajo))]
        if len(enteros) == 1:
            return {"sin_cabecera": True, "cuenta": cuenta, "like": list(enteros[0]["limites"]), "tope": tope,
                    "cabecera": actual["cabecera"], "media": actual["media"]}, y
        if len(likes) > 1:
            return None, y
        movido = desplazar_feed(tel, es, imagen, int((abajo - arriba) * .2))
        if movido == 0:
            return None, y
        y -= movido * INERCIA_FEED
    return None, y


def siguiente_publicacion(tel, cuenta, actual, intentos=6):
    """Sube el feed hasta la publicación que va justo después de `actual`. None si ya no hay más.

    La siguiente es la primera cabecera por debajo de donde está (o estaría, si ya salió por arriba)
    la actual: así no se salta ninguna aunque dos publicaciones tengan la misma cabecera.
    """
    y, movido = actual["arriba"], 0
    for intento in range(intentos):
        es = leer_feed(tel)
        imagen = capturar(tel)
        arriba, abajo = zona_feed(es, imagen)
        posts = publicaciones_en_pantalla(es, imagen, cuenta)
        if movido:
            # Se vuelve a situar la actual donde está de verdad: al final del feed la lista se mueve menos
            # de lo pedido (o nada) y, con la altura supuesta, la actual parecería la siguiente.
            previa = y + movido * INERCIA_FEED
            sigue = [q for q in posts if misma_publicacion(q, actual)
                     and previa - movido * 1.6 - imagen.height * .05 <= q["arriba"] <= previa + imagen.height * .02]
            if sigue:
                y = min(sigue, key=lambda q: abs(q["arriba"] - y))["arriba"]
        siguientes = [q for q in posts if q["arriba"] > y + imagen.height * .1]
        if siguientes:
            return poner_arriba(tel, cuenta, siguientes[0])
        antes = [(e.id, e.descripcion, tuple(e["limites"])) for e in es]
        # La siguiente aún no asoma (publicación alta o final del feed): se sube media zona visible.
        movido = desplazar_feed(tel, es, imagen, int((abajo - arriba) * .5))
        y -= movido * INERCIA_FEED
        if movido == 0:
            return None
        # La lista ya no se mueve (final del feed) si no cambian ni los elementos ni la imagen: con una
        # foto que ocupa toda la zona, los elementos solos no cambiarían aunque la lista sí se moviera.
        if ([(e.id, e.descripcion, tuple(e["limites"])) for e in leer_feed(tel)] == antes
                and misma_zona(imagen, capturar(tel), arriba, abajo)):
            return None
    return None


def misma_zona(antes, despues, arriba, abajo):
    """True si la parte visible del feed se ve prácticamente igual en las dos capturas."""
    from PIL import ImageChops, ImageStat
    if antes.size != despues.size:
        return False
    caja = (0, int(arriba), antes.width, int(abajo))
    a, b = (img.crop(caja).convert("L").resize((48, 96)) for img in (antes, despues))
    return ImageStat.Stat(ImageChops.difference(a, b)).mean[0] < 3


def feed_recientes(tel, p, fila):
    """Me gusta a cada una de las `posts_a_ver` publicaciones más recientes (fotos, carruseles y reels) y,
    con «hacer repost» y «repost en feed» (1-12-2026, a petición del usuario), también repost.

    Lo que no se pueda leer con seguridad no se toca: se anota y se sigue con la siguiente (tres seguidas,
    se para). Las publicaciones de otras cuentas que Instagram meta en el feed se saltan sin contarlas.
    """
    cuenta = fila["cuenta"]
    cantidad = int(p.get("posts_a_ver", 5))
    abrir_pestana(tel, "Publicaciones")
    cards = cuadricula(tel, "feed", cuenta)
    if not cards:
        raise NoEncontrado("no hay publicaciones completas identificadas en la cuadrícula")
    tel.tocar(cards[0])  # la más reciente sin fijar, sea foto, carrusel o reel
    # El nombre puede ser el de una colaboración («otra.cuenta and cuenta»).
    tel.esperar(segundos=15, id="row_feed_photo_profile_name",
                texto=re.compile(r"(?:^|\s)" + re.escape(cuenta) + r"(?:\s|$)"))
    p_feed = p  # ronda_feed ya aplicó «repost en feed» a hacer_repost
    con_repost = bool(p_feed.get("hacer_repost", True))
    pedido = "me gusta y repost" if con_repost else "me gusta"
    me_gusta_antes, reposts_antes = fila["me gusta"], fila["reposts"]
    revisadas = ya = ajenas = seguidas = 0
    saltadas = []
    fin_del_feed = False
    fila["posts vistos"] = 0
    try:
        actual = poner_arriba(tel, cuenta)
        while True:
            tel.revisar()
            if actual["autor"] != cuenta:
                ajenas += 1
                tel.log(f"Feed: publicación de otra cuenta ({actual['autor'] or 'sin autor'}); no se cuenta ni se toca")
                if ajenas > 3:
                    fin_del_feed = True
                    break
            else:
                revisadas += 1
                fila["posts vistos"] = revisadas
                tel.progreso(f"Feed · publicación {revisadas}/{cantidad}")
                objetivo = actual
                if actual["like"] is None:
                    objetivo, y = bajar_hasta_el_corazon(tel, cuenta, actual)
                    actual = {**actual, "arriba": y}  # para buscar la siguiente desde donde quedó
                if objetivo is None:
                    saltadas.append(f"{revisadas} (su botón Me gusta no cabe entero en la pantalla)")
                else:
                    tel._instagram_feed_objetivo = objetivo
                    tel._instagram_feed_cuenta = cuenta
                    me_gusta_0, reposts_0 = fila["me gusta"], fila["reposts"]
                    try:
                        ya_estaba = interactuar(tel, p_feed, fila, "feed")
                    except Bloqueado:
                        raise
                    except NoEncontrado as e:
                        # interactuar convierte en Bloqueado todo fallo posterior a un toque: aquí no se tocó.
                        saltadas.append(f"{revisadas} ({e})")
                        tel.log(f"Feed: publicación {revisadas}: {e}; no se tocó y se sigue con la siguiente")
                        seguidas += 1
                        if seguidas >= 3:
                            raise NoEncontrado("tres publicaciones seguidas del feed sin poder leerse; "
                                               "se deja el feed de esta cuenta") from e
                    else:
                        seguidas = 0
                        ya += ya_estaba
                        hecho = [n for n, d in (("me gusta", fila["me gusta"] - me_gusta_0),
                                                ("repost", fila["reposts"] - reposts_0)) if d]
                        tel.log(f"Feed: publicación {revisadas}/{cantidad}: " + (
                            f"ya tenía {pedido}" if ya_estaba else
                            f"{' y '.join(hecho)} confirmado" if hecho else "sin cambios (ver notas)"))
                    finally:
                        tel._instagram_feed_objetivo = None
                        tel._instagram_feed_cuenta = None
                if revisadas >= cantidad:
                    break
                tel.pausa(p["pausa_min"], p["pausa_max"])
            siguiente = siguiente_publicacion(tel, cuenta, actual)
            if siguiente is None:
                fin_del_feed = True
                break
            actual = siguiente
    finally:
        nuevos = fila["me gusta"] - me_gusta_antes
        de_prueba = "de prueba (revertidos)" if p.get("revertir_prueba", True) else "nuevos"
        reposts_feed = f", {fila['reposts'] - reposts_antes} reposts {de_prueba}" if con_repost else ""
        fila["feed"] = (f"{revisadas} de {cantidad} revisadas: {nuevos} me gusta {de_prueba}{reposts_feed}, "
                        f"{ya} ya lo tenían" + (f", {len(saltadas)} sin tocar" if saltadas else ""))
        if saltadas:
            fila["notas"] += "feed sin tocar: publicación " + "; ".join(saltadas) + ". "
    if fin_del_feed and revisadas < cantidad:
        fila["notas"] += f"el feed de @{cuenta} solo mostró {revisadas} publicaciones propias. "
    fila["feed completo"] = True  # para que un reintento por los reels no lo repita
    tel.atras()


def parametros_reintento(p, filas):
    if not filas:
        return p
    if any(str(f.get("estado", "")).lower() == "bloqueado" for f in filas):
        return None
    pendientes = {f.get("cuenta") for f in filas if str(f.get("estado", "")).lower() in ("error", "fallo")}
    cuentas = [cuenta for cuenta in normalizar_cuentas(p["cuentas"]) if cuenta in pendientes]
    if not cuentas:
        return None
    # Si lo que falló fueron los reels pero el feed ya se recorrió entero, el reintento no lo repite.
    hechos = set(p.get("feed_hecho", ())) | {f.get("cuenta") for f in filas if f.get("feed completo")}
    return {**p, "cuentas": cuentas, "feed_hecho": sorted(c for c in hechos if c in cuentas)}


def validar(p):
    normalizar_cuentas(p["cuentas"])
    normalizar_cuenta_propia(p.get("cuenta_propia", ""))
    if not isinstance(p.get("hacer_repost", True), bool):
        raise ValueError("hacer repost debe ser una casilla sí/no")
    if not isinstance(p.get("repost_en_feed", True), bool):
        raise ValueError("repost en feed debe ser una casilla sí/no")
    for key, opciones in OPCIONES.items():
        if p.get(key, PARAMETROS[key]) not in opciones + OPCIONES_ANTIGUAS.get(key, ()):
            raise ValueError(f"elige una opción válida para {key.replace('_', ' ')}")
    n = p.get("posts_a_ver", 5)
    if isinstance(n, bool) or not re.fullmatch(r"[0-9]+", str(n)) or not 1 <= int(n) <= 30:
        raise ValueError("posts a ver debe ser un entero entre 1 y 30")
    if not isinstance(p.get("ver_reel_completo", False), bool):
        raise ValueError("ver reel completo debe ser una casilla sí/no")
    limite = float(p.get("limite_reel_segundos", 600))
    if not math.isfinite(limite) or not 10 <= limite <= 3600:
        raise ValueError("límite reel segundos debe estar entre 10 y 3600")
    cantidad = int(p["reels_por_cuenta"])
    if cantidad < 0 or cantidad > 20:
        raise ValueError("reels por cuenta debe estar entre 0 y 20")
    if not (math.isfinite(float(p["pausa_min"])) and math.isfinite(float(p["pausa_max"]))
            and 0 <= float(p["pausa_min"]) <= float(p["pausa_max"])):
        raise ValueError("las pausas deben ser positivas y estar en orden")


def ejecutar(tel, p):
    validar(p)
    cuentas = normalizar_cuentas(p["cuentas"])
    propia = normalizar_cuenta_propia(p.get("cuenta_propia", ""))
    cantidad = int(p["reels_por_cuenta"])
    tel.cerrar_app(PAQUETE)
    tel.abrir_app(PAQUETE)
    try:
        esperar_inicio(tel)  # 4-12-2026: sin sesión abierta, NoReintentable al momento
    except NoEncontrado:
        comprobar_bloqueo(tel)  # un aviso al abrir Instagram detiene el teléfono sin reintentos
        raise
    if propia:
        verificar_cuenta_activa(tel, propia)
    if varios_telefonos(tel):
        # 4-12-2026 (punto 8b): una cuenta abierta en dos teléfonos hace la ronda una sola vez.
        abierta = propia or leer_cuenta_activa(tel)
        otro = otro_telefono_con_la_cuenta(tel, abierta)
        if otro:
            tel.log(f"@{abierta} también está en {otro}: la ronda se hace desde allí")
            return [{"cuenta": cuenta, "estado": "correcto", "reels revisados": 0, "reels completos": 0, "me gusta": 0,
                     "reposts": 0, "revertidos": 0, "feed": "",
                     "notas": f"La cuenta abierta (@{abierta}) también está en {otro}: la ronda se hace desde allí. "}
                    for cuenta in cuentas]
        if not abierta:
            tel.log("No se pudo leer qué cuenta tiene abierta Instagram; la ronda sigue sin mirar si está repetida")
    filas = []
    for cuenta in cuentas:
        fila = {"cuenta": cuenta, "estado": "correcto", "reels revisados": 0, "reels completos": 0, "me gusta": 0, "reposts": 0,
                "revertidos": 0, "feed": "", "notas": ""}
        filas.append(fila)
        feed = p.get("incluir_feed", True)
        try:
            try:
                ir_a_cuenta(tel, cuenta)
                fallo_reels = None
                if cantidad:
                    try:
                        ronda_reels(tel, p, fila)
                    except NoEncontrado as e:
                        # 24-11-2026: en RFCN20J7MQL el reel falló en los 3 intentos y el feed nunca se hizo.
                        # Un fallo de los reels (sin aviso de Instagram) ya no impide el feed: se vuelve a
                        # abrir el perfil desde el inicio y se sigue; la cuenta queda en error por los reels.
                        comprobar_bloqueo(tel)
                        if not feed or cuenta in p.get("feed_hecho", ()):
                            raise
                        fallo_reels = e
                        tel.log(f"@{cuenta}: reels: {e}; se sigue con el feed")
                        ir_a_cuenta(tel, cuenta)
                if feed and cuenta in p.get("feed_hecho", ()):
                    fila["feed"] = "ya hecho en el intento anterior"
                elif feed:
                    ronda_feed(tel, p, fila)
                if fallo_reels is not None:
                    raise fallo_reels
            except NoEncontrado:
                comprobar_bloqueo(tel)  # si lo que falló es un aviso de Instagram, se para aquí
                raise
        except Bloqueado as e:
            fila["estado"] = "bloqueado"
            fila["notas"] += str(e) + ". "
            tel.log(str(e))
            break
        except NoEncontrado as e:
            fila["estado"] = "error"
            fila["notas"] += f"no se pudo seguir: {e}. "
            tel.log(f"@{cuenta}: {e}")
        tel.log(f"@{cuenta}: {fila['reels revisados']} reels, {fila['me gusta']} me gusta, "
                f"{fila['reposts']} reposts, {fila['revertidos']} reversiones comprobadas")
    return filas
