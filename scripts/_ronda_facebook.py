"""Motor compartido de las rondas normal y reversible de Facebook en Android.

El prefijo _ evita que aparezca como otro script en la interfaz.
Abre cada perfil por su enlace (am start), así que no depende de buscar nombres parecidos.
Facebook oculta los identificadores de sus controles ("(name removed)"): todo se reconoce por
los textos de accesibilidad. Español comprobado el 18-11-2026; los textos en inglés son supuestos.
No sigue perfiles, no comenta ni envía mensajes. Compartir publica en el feed de la cuenta.
"""
import os
import re
import json
import time
import math
import shlex
import random
import hashlib
import threading
import unicodedata
from datetime import datetime
from urllib.parse import parse_qs, urlsplit

from core.motor import Elemento, NoEncontrado, NoReintentable

NOMBRE = "Ronda Facebook (prueba reversible)"
DESCRIPCION = ("Revisa reels y publicaciones de perfiles y páginas en Facebook real. Con revertir_prueba "
               "retira los me gusta que añade y solo abre y cierra la hoja de compartir, sin publicar.")
PARAMETROS = {
    "cuentas": [],
    "cuenta_propia": "",
    "compartir": True,
    "reels_por_cuenta": 1,
    "seleccion_reels": "Más recientes (orden del perfil)",
    "incluir_feed": True,
    "seleccion_posts": "Las más recientes (me gusta a cada una)",
    "posts_a_ver": 5,
    "ver_reel_completo": False,
    "limite_reel_segundos": 600,
    "bloquear_vertical": True,
    "revertir_prueba": True,
    "pausa_min": 0.5,
    "pausa_max": 1.5,
}
OPCIONES = {
    "seleccion_reels": ("Más recientes (orden del perfil)", "Al azar (visibles)"),
    "seleccion_posts": ("Las más recientes (me gusta a cada una)", "Recorrer y elegir al azar"),
}
FEED_RECIENTES = "Las más recientes (me gusta a cada una)"
# 24-11-2026 (igual que en Instagram): «Primera publicación» ya no sale en la lista. Solo miraba la primera
# publicación (y si era un reel o un video la saltaba) aunque posts_a_ver valiera 20; ahora el número manda
# siempre. Si quedó guardada en una configuración o en una tarea programada se acepta y hace lo mismo que
# «Las más recientes».
OPCIONES_ANTIGUAS = {"seleccion_posts": ("Primera publicación",)}
AYUDA_PARAMETROS = {
    "cuentas": ("Un perfil o página por línea: el enlace (facebook.com/usuario o profile.php?id=…), el usuario "
                "del enlace o su número. No se busca por nombre: dos personas pueden llamarse igual."),
    "cuenta_propia": ("Opcional. El nombre de tu perfil tal como se ve en Facebook: antes de empezar se abre la "
                      "pestaña Perfil y, si la sesión abierta es otra, ese teléfono no hace nada."),
    "compartir": ("Usa «Compartir ahora»: publica el reel o la publicación en tu feed con el público que tengas por "
                  "defecto. Solo se comparte lo que aún no tenía tu me gusta, para no repetirlo en cada ciclo. "
                  "Desactívalo para dar solo me gusta."),
    "seleccion_reels": "Usa el orden de la pestaña Reels del perfil o elige al azar entre los reels visibles.",
    "seleccion_posts": ("«Las más recientes» baja por la pestaña Todo del perfil dando me gusta a cada una de sus "
                        "últimas publicaciones, tantas como posts a ver (fotos, videos, reels y lo que comparte; solo "
                        "me gusta, sin compartir). Las publicaciones fijadas y las que otras personas escriben en su "
                        "perfil no se cuentan. «Recorrer» lee esas publicaciones y da me gusta (y comparte) una sola "
                        "elegida al azar entre las fotos y textos; los reels y videos no se eligen."),
    "posts_a_ver": ("Cuántas de las últimas publicaciones del perfil reciben me gusta por cuenta y ciclo (p. ej. 20; "
                    "1 = solo la primera). Con «Recorrer», cuántas publicaciones se leen para elegir una."),
    "bloquear_vertical": ("Fija la pantalla en vertical durante la ronda y al terminar deja la rotación como estaba. "
                          "Sin esto, con el teléfono tumbado Facebook abre algunos reels en horizontal y la ronda falla."),
}
# 3-12-2026 (auditoría 13): solo cómo se ven en la pestaña Scripts; las claves y los valores no cambian.
ETIQUETAS = {
    "cuentas": "Perfiles o páginas",
    "cuenta_propia": "Tu perfil (opcional)",
    "compartir": "Compartir en tu feed",
    "reels_por_cuenta": "Reels por perfil",
    "seleccion_reels": "Qué reels",
    "incluir_feed": "Revisar las publicaciones",
    "seleccion_posts": "Qué publicaciones",
    "posts_a_ver": "Publicaciones a ver",
    "ver_reel_completo": "Ver cada reel completo",
    "limite_reel_segundos": "Límite por reel (s)",
    "bloquear_vertical": "Fijar la pantalla en vertical",
    "revertir_prueba": "Revertir al terminar (prueba)",
    "pausa_min": "Pausa mínima (s)",
    "pausa_max": "Pausa máxima (s)",
}
SECCIONES = [
    ("Qué perfiles", ["cuentas", "cuenta_propia"]),
    ("Qué hacer", ["compartir", "revertir_prueba"]),
    ("Reels", ["reels_por_cuenta", "seleccion_reels", "ver_reel_completo", "limite_reel_segundos"]),
    ("Publicaciones", ["incluir_feed", "seleccion_posts", "posts_a_ver"]),
    ("Ritmo y pantalla", ["pausa_min", "pausa_max", "bloquear_vertical"]),
]
PAQUETE = "com.facebook.katana"

# --- Textos de accesibilidad: español (RFCN104YL0H) e inglés (RFCN801VW9A), vistos el 18-11-2026 ---
# Pestañas del perfil ("Reels, 3 de 4", "All, 1 of 4"); las de la página de resultados de la
# búsqueda ("Resultados de la búsqueda de Todo, 1 de 7", "All search results, 1 of 7") no cuentan.
PESTANA = re.compile(r"^(?P<nombre>.+?), (?P<n>\d+) (?:de|of) (?P<total>\d+)$", re.IGNORECASE)
PESTANA_BUSQUEDA = re.compile(r"resultados de la búsqueda|search results", re.IGNORECASE)
FOTO_PERFIL = re.compile(r"^(?:Foto del perfil|Profile (?:picture|photo))", re.IGNORECASE)
CELDA_REEL = re.compile(r"^Reel (?:number|número|n\.?º) ?(\d+)\b", re.IGNORECASE)
BOTON_ME_GUSTA = re.compile(r'^(?:Botón "Me gusta"|Like button)', re.IGNORECASE)
# Lo que dice Facebook del botón según su estado (20-11-2026). Sin reacción: «Like button. Double tap and
# hold to react.»; con ella: «Like button, pressed. Double tap and hold to change reaction». Ojo: en español
# el texto sin reacción ya contiene «mantén presionado», así que se mira solo lo que va tras el nombre.
ME_GUSTA_SIN_REACCION = re.compile(r'^(?:Botón "Me gusta"|Like button)\.\s*(?:Toca dos veces y mantén presionado '
                                   r'para reaccionar|Double tap and hold to react)\.?$', re.IGNORECASE)
ME_GUSTA_CON_REACCION = re.compile(r'^(?:Botón "Me gusta"|Like button)\s*,\s*(?:presionad[oa]|pulsad[oa]|'
                                   r'seleccionad[oa]|pressed|selected)\b|cambiar (?:la |tu )?reacci[oó]n|'
                                   r'change (?:the |your )?reaction', re.IGNORECASE)
COMPARTIR_REEL = re.compile(r"^(?:Compartir|Share)(?:,|$)", re.IGNORECASE)          # "Compartir, 121 veces compartido"
COMPARTIR_POST = re.compile(r'^(?:Botón "Compartir"|Share button)', re.IGNORECASE)
BOTON_DE_BARRA = re.compile(r"^(?:Comentar|Comment|Reaccionar|React|Guardar|Save)\b", re.IGNORECASE)
COMPARTIR_AHORA = re.compile(r"^(?:Compartir ahora|Share now)$", re.IGNORECASE)
ENVIAR_A = re.compile(r"^(?:Enviar a|Send to) ", re.IGNORECASE)                        # Messenger: nunca se toca
# Hoja de compartir nueva (4-12-2026, RFCN20B8LFE y RFCN20L8H3F): sin «Compartir ahora». Arriba «Search people…» y
# los «Send to X»; debajo «Share to» con Feed, Messenger, Group, Copy link… Vista en inglés; los textos en español
# son los previsibles, sin comprobar todavía.
HOJA_NUEVA_TITULO = re.compile(r"^(?:Share to|Compartir en)$", re.IGNORECASE)
HOJA_NUEVA_BUSCAR = re.compile(r"^(?:Search people|Buscar personas)(?:…|\.\.\.)?$", re.IGNORECASE)
# Foto del autor en el visor: "Ver reels de X[, verificado]" o "View X's reels".
AUTOR_REEL_DESC = re.compile(r"^(?:Ver reels de (.+?)|View (.+?)['’]s? reels)(?:, (?:verificad[oa]|verified))?$",
                             re.IGNORECASE)
AUTOR_REEL_TEXTO = re.compile(r"^(.+?), (?:configuración de privacidad|privacy setting)", re.IGNORECASE)
COMENTARIOS = re.compile(r"^[\d.,\s]+(?:mil|mill\.?|K|M)?\s*(?:comentarios?|comments?)$", re.IGNORECASE)
VISOR_REEL = re.compile(r"^(?:Detalles del reel|Reel details|Buscar reels relacionados|Find related reels)$", re.IGNORECASE)
CONTROLES_VIDEO = re.compile(r"^(?:Toca para mostrar los controles de video|Tap to show video controls)$", re.IGNORECASE)
REPRODUCIR = re.compile(r"^(?:Reproducir|Play)$", re.IGNORECASE)
PAUSAR = re.compile(r"^(?:Pausar|Pause)$", re.IGNORECASE)
TIEMPO = re.compile(r"^(?:(\d+):)?(\d+):(\d\d)$")
# Cabecera de cada publicación: "Más opciones para la publicación de X" o "More options for X’s post".
MAS_OPCIONES_POST = re.compile(r"^(?:Más opciones para la publicación de (?P<es>.+)|More options for (?P<en>.+?)['’]s? post)$",
                               re.IGNORECASE)
PUBLICACION_FIJADA = re.compile(r"Publicación fijada|\bFijad[ao]\b|Pinned post|\bPinned\b", re.IGNORECASE)
MEDIA_VIDEO = re.compile(r"^(?:Reel|Video|Vídeo)\b|^Reproducir (?:reel|video)|^Play (?:reel|video)", re.IGNORECASE)
# Etiquetas que cambian solas dentro de una publicación y no sirven para reconocerla.
DINAMICO = re.compile(r"^(?:(?:Reactivar sonido|Activar sonido|Desactivar sonido|Silenciar|Unmute|Mute|Reproducir|Play"
                      r"|Pausar|Pause)\b.*|más|Ver más|more|See more|Historia \d+ de \d+|Story \d+ of \d+"
                      r"|\d+(?:[.,]\d+)?\s*(?:mil|K|M)?)$", re.IGNORECASE)
# Contadores (en inglés van en una fila aparte, encima de los botones): cambian cada minuto.
CONTADOR = re.compile(r"^[\d.,\s]+(?:mil|mill\.?|millones|K|M|thousand|million)?\s*(?:reacciones|reactions?|comentarios?"
                      r"|comments?|veces compartid[oa]|compartid[oa]s?|shares?|reproducciones|visualizaciones|views?|plays?)\b",
                      re.IGNORECASE)
INICIO_APP = re.compile(r"^(?:Inicio|Home), (?:pestaña|tab) 1 (?:de|of) \d+", re.IGNORECASE)
MENU_APP = re.compile(r"^(?:Menú|Menu)$", re.IGNORECASE)
QUE_PIENSAS = re.compile(r"^(?:¿Qué estás pensando\?|What['’]s on your mind\?)$", re.IGNORECASE)
CUENTA_MENU = re.compile(r"^(?P<nombre>.+), (?:consulta tu perfil|ver tu perfil|see your profile)$", re.IGNORECASE)
# Inicio nuevo de Facebook (4-12-2026): la foto propia arriba a la izquierda y, en el perfil propio, «Edit profile».
IR_AL_PERFIL = re.compile(r"^(?:Go to profile|Ir al perfil|Ir a tu perfil|Ver tu perfil)$", re.IGNORECASE)
EDITAR_PERFIL = re.compile(r"^(?:Edit profile|Editar perfil)$", re.IGNORECASE)
SISTEMA_NAVEGACION = {"back", "home", "recent_apps"}  # botones de Android: lo que caiga debajo no recibe el toque
INICIAR_SESION = re.compile(r"^(?:Iniciar sesión|Log in|Log In|Crear cuenta nueva|Create new account"
                            # 4-12-2026 (S9 1234567): pantalla de bienvenida sin sesión
                            r"|Join Facebook|Únete a Facebook|I already have a profile|Ya tengo un perfil"
                            # 4-12-2026 (RFCN20PPYJX, RFCN600S55V): sesión cerrada con el perfil recordado
                            r"|Use another profile|Usar otro perfil)$")
NO_DISPONIBLE = re.compile(r"contenido no esta disponible|content isn'?t available|esta pagina no esta disponible"
                           r"|this page isn'?t available|perfil no esta disponible|profile isn'?t available")
# Avisos de Facebook que obligan a parar, comparados sin tildes ni mayúsculas (ver _plano).
# No se han visto en un bloqueo real de estos teléfonos: ante la duda, se para de más.
# «Inténtalo más tarde» no está: Facebook lo usa también cuando un video no carga. Si un bloqueo
# solo dice eso, el me gusta no se confirma y el teléfono se detiene igual.
AVISOS_BLOQUEO = re.compile(
    r"bloqueado temporalmente|se te bloqueo|you'?re temporarily blocked|temporarily blocked"
    r"|uso indebido de esta funcion|misusing this feature|ir demasiado rapido|going too fast"
    r"|no puedes usar esta funcion|you can'?t use this feature"
    r"|limitamos la frecuencia|we limit how often"
    r"|confirma tu identidad|confirm your identity|confirma que eres tu|confirm (?:that )?it'?s you"
    r"|actividad (?:sospechosa|inusual)|(?:suspicious|unusual) activity"
    r"|suspendimos tu cuenta|tu cuenta (?:se ha |ha sido |esta |fue )?suspendid[ao]"
    r"|we (?:have )?suspended your account|your account (?:has been |was |is )?suspended"
    r"|inhabilitamos tu cuenta|tu cuenta (?:se ha |ha sido |esta |fue )?inhabilitad[ao]"
    r"|we (?:have )?disabled your account|your account (?:has been |was |is )?disabled"
    r"|captcha|ingresa los caracteres|enter the characters"
)
HOSTS = {"facebook.com", "www.facebook.com", "m.facebook.com", "web.facebook.com", "mbasic.facebook.com",
         "fb.com", "www.fb.com"}
RESERVADAS = {"profile.php", "people", "pages", "pg", "watch", "groups", "events", "marketplace", "reel", "reels",
              "share", "story.php", "permalink.php", "photo", "photo.php", "photos", "videos", "login", "home.php",
              "search", "hashtag", "gaming", "messages", "notifications", "friends", "settings", "help", "privacy"}
# Pestaña Reels de un perfil sin reels (Ana Mileth Contreras, 24-11-2026: «Todavía no hay reels»), comparado
# con _plano. Antes la ronda lo tomaba por una cuadrícula cortada y la cuenta quedaba en error sin hacer el feed.
SIN_REELS = re.compile(r"^(?:todavia no hay reels|aun no hay reels|no hay reels|no reels yet|no reels to show)\b")
# Feed «Las más recientes» (medido el 24-11-2026 en RFCN809KCBJ, pestaña Todo de un perfil): un deslizamiento
# lento mueve la lista entre 0,91 y 1,02 veces lo pedido; uno de 900 ms, 1,2 veces.
INERCIA_FEED = 1.0
DESLIZAR_MINIMO = .03  # gesto más corto que se hace en el feed (fracción de la altura): nunca parece un toque


class Bloqueado(NoReintentable):
    """La app exige detener la ronda en este teléfono."""


class Dudoso(NoEncontrado):
    """No se distingue si ya hay me gusta. Se lanza siempre antes de tocar nada: la ronda puede seguir."""


# --- Parámetros ---

def normalizar_cuenta(entrada):
    """Usuario del enlace en minúsculas o número de perfil; None si la línea está vacía."""
    texto = str(entrada).strip()
    if not texto:
        return None
    if re.match(r"^(?:www\.|m\.|web\.|mbasic\.)?(?:facebook\.com|fb\.com)/", texto, re.IGNORECASE):
        texto = "https://" + texto
    if "://" in texto:
        url = urlsplit(texto)
        if (url.hostname or "").lower() not in HOSTS:
            raise ValueError(f"enlace que no es de Facebook: {entrada}")
        partes = [x for x in url.path.split("/") if x]
        if [x.lower() for x in partes] == ["profile.php"]:
            ids = parse_qs(url.query).get("id", [])
            if len(ids) != 1 or not re.fullmatch(r"\d{5,20}", ids[0]):
                raise ValueError(f"enlace de perfil sin un número válido: {entrada}")
            return ids[0]
        if len(partes) == 3 and partes[0].lower() in ("people", "pages") and re.fullmatch(r"\d{5,20}", partes[2]):
            return partes[2]
        if len(partes) != 1:
            raise ValueError(f"usa el enlace del perfil o de la página, no el de una publicación: {entrada}")
        texto = partes[0]
    texto = texto.lstrip("@")
    if re.fullmatch(r"\d{5,20}", texto):
        return texto
    if texto.lower() in RESERVADAS or not re.fullmatch(r"[A-Za-z0-9.\-]{2,80}", texto):
        raise ValueError(f"perfil no válido: {entrada}")
    return texto.lower()


def normalizar_cuentas(valor):
    entradas = valor.splitlines() if isinstance(valor, str) else valor
    if not isinstance(entradas, (list, tuple)):
        raise ValueError("las cuentas deben ser una lista o un perfil por línea")
    cuentas = []
    for entrada in entradas:
        cuenta = normalizar_cuenta(entrada)
        if cuenta and cuenta not in cuentas:
            cuentas.append(cuenta)
    if not cuentas:
        raise ValueError("indica al menos un perfil o una página de Facebook")
    return cuentas


def normalizar_cuenta_propia(valor):
    """'' desactiva la comprobación; si no, el nombre del perfil tal como lo muestra Facebook."""
    if isinstance(valor, (list, tuple)):
        valor = " ".join(str(v) for v in valor)
    nombre = re.sub(r"\s+", " ", str(valor or "")).strip()
    if len(nombre) > 100:
        raise ValueError("cuenta propia debe ser el nombre de un solo perfil")
    return nombre


def url_de_perfil(cuenta):
    if cuenta.isdigit():
        return f"https://www.facebook.com/profile.php?id={cuenta}"
    return f"https://www.facebook.com/{cuenta}"


# --- Lectura de pantalla ---

def _plano(texto):
    """Minúsculas sin tildes ni marcas invisibles, con apóstrofo recto y espacios simples."""
    texto = unicodedata.normalize("NFKD", str(texto).replace("’", "'"))
    texto = "".join(c for c in texto if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return re.sub(r"\s+", " ", texto).strip().lower()


def revisar_bloqueo(elementos):
    # Los textos largos son pies de publicaciones: un aviso de Facebook es más corto.
    labels = _plano(" ".join(t for e in elementos for t in (e.texto, e.descripcion) if t and len(t) < 400))
    if AVISOS_BLOQUEO.search(labels):
        raise Bloqueado("Facebook pide detenerse o verificar la cuenta")


def leer(tel, limpieza=False):
    for intento in range(3):
        if not limpieza:
            tel.revisar()
        try:
            es = [Elemento(e) for e in tel.ctrl.elements(tel.serie)]
            if not limpieza:
                revisar_bloqueo(es)
            return es
        except RuntimeError:
            if intento == 2:
                raise NoEncontrado("Android no devolvió una interfaz nueva; no se repetirá ningún toque")
            time.sleep(0.4)


def comprobar_bloqueo(tel):
    """Lee la pantalla solo para buscar avisos de Facebook; no toca nada."""
    try:
        es = [Elemento(e) for e in tel.ctrl.elements(tel.serie)]
    except RuntimeError:
        return
    revisar_bloqueo(es)


def aviso_de_bloqueo(tel):
    try:
        comprobar_bloqueo(tel)
    except Bloqueado:
        return True
    return False


def capturar(tel):
    return tel.ctrl.screenshot(tel.serie)[0]


def guardar_caso(tel, nombre, es=None, imagen=None):
    """Guarda la captura (PNG) y los elementos (JSON) del momento de una duda o de un fallo.

    Van a capturas\\casos_facebook. La captura de error de la ventana se hace después de salir del perfil,
    así que no muestra lo que vio la ronda; esta sí. Guardar el caso nunca interrumpe la ronda.
    """
    try:
        if es is None:
            es = [Elemento(e) for e in tel.ctrl.elements(tel.serie)]
        if imagen is None:
            imagen = capturar(tel)
        carpeta = os.path.join(tel.cfg["capture_dir"], "casos_facebook")
        os.makedirs(carpeta, exist_ok=True)
        serie = re.sub(r"[^\w.-]", "_", str(tel.serie))
        base = os.path.join(carpeta, f"{serie}_{nombre}_{datetime.now():%Y%m%d_%H%M%S}")
        imagen.save(base + ".png")
        with open(base + ".json", "w", encoding="utf-8") as f:
            json.dump([dict(e) for e in es], f, ensure_ascii=False, indent=1)
        tel.log(f"pantalla guardada para revisar: {base}.png")
    except Exception:
        pass


def _dentro(e, x, y):
    x1, y1, x2, y2 = e["limites"]
    return x1 <= x <= x2 and y1 <= y <= y2


def tapado(e, es, punto=None):
    """True si otro elemento tocable dibujado encima (más adelante en la lista) cubre el centro de e
    (o `punto`, si se va a tocar en otro sitio de e).

    Pasa con la barra flotante del perfil («Seguir»/«Llamar», «Follow»/«Call now»), que aparece
    abajo al subir por las publicaciones y tapa sus botones: el toque iría a esa barra.
    """
    i = next((n for n, x in enumerate(es) if x is e), None)
    if i is None:
        return False
    x, y = punto or e.centro
    x1, y1, x2, y2 = e["limites"]
    area = max(1, (x2 - x1) * (y2 - y1))
    for otro in es[i + 1:]:
        if not otro.get("tocable") or not _dentro(otro, x, y):
            continue
        ox1, oy1, ox2, oy2 = otro["limites"]
        if x1 <= ox1 and y1 <= oy1 and ox2 <= x2 and oy2 <= y2:
            continue  # está dentro de e: es parte del mismo botón
        if (ox2 - ox1) * (oy2 - oy1) > area * 30:
            continue  # capa de fondo a pantalla completa (el video del reel), no algo flotando
        return True
    return False


def de_facebook(e):
    """Facebook oculta sus identificadores; lo que trae uno propio es de Android o de Samsung
    (reloj, botones de navegación, el asa «Edge panels» del borde…) y no forma parte de la app."""
    return e.id in ("", "(name removed)")


def es_pestana_perfil(e):
    """Match de una pestaña del perfil ("Reels, 3 de 4"); None si no lo es."""
    if e.get("clase") != "TabWidget":
        return None
    m = PESTANA.match(e.descripcion.strip())
    if not m or PESTANA_BUSQUEDA.search(m.group("nombre")):
        return None
    return m


def autor_de(m):
    """Nombre de un match de AUTOR_REEL_DESC (grupo en español o en inglés)."""
    return (m.group(1) or m.group(2) or "").strip()


def zona_superior(es, alto):
    """Borde inferior de lo que queda fijo arriba (barra del perfil y pestañas pegadas)."""
    bordes = [e["limites"][3] for e in es if e.get("clase") == "TabWidget" and e["limites"][1] < alto * .3]
    bordes += [e["limites"][3] for e in es if e.descripcion in ("Atrás", "Back") and e["limites"][1] < alto * .12]
    return max(bordes, default=0)


def fondo_util(es, alto):
    """Borde superior de los botones de Android (Atrás, Inicio, Recientes).

    En algunos teléfonos Facebook dibuja debajo de ellos (su barra de pestañas incluida): un toque
    ahí lo recibe Android, no Facebook.
    """
    return min((e["limites"][1] for e in es if e.id in SISTEMA_NAVEGACION and e["limites"][1] > alto * .5),
               default=alto)


def barra_estado(es, alto):
    """Borde inferior de la barra de estado de Android (reloj, batería): encima no se toca."""
    return max((e["limites"][3] for e in es if e.id in ("clock", "battery", "wifi_combo", "mobile_signal")
                and e["limites"][3] < alto * .1), default=round(alto * .045))


def centro_visible(e, es, alto, tope=0):
    """Centro de la parte de e entre `tope` y los botones de Android; None si no queda sitio."""
    x1, y1, x2, y2 = e["limites"]
    arriba, abajo = max(y1, tope), min(y2, fondo_util(es, alto))
    if abajo - arriba < max(4, alto * .006) or x2 <= x1:
        return None
    return (x1 + x2) // 2, (arriba + abajo) // 2


def inicio_de_deslizamiento(es, imagen, preferidos):
    """(x, y) donde puede empezar un deslizamiento: lejos de cualquier barra de botones.

    El Me gusta de Facebook responde a «pulsar y arrastrar» abriendo el selector de reacciones; si
    el dedo se levantara sobre un emoji, reaccionaría. Ningún deslizamiento empieza en la franja de
    una barra de botones (Me gusta, Comentar, Compartir, Reaccionar, Guardar), ni de lado a lado.
    """
    alto = imagen.height
    peligrosos = [e for e in es if BOTON_ME_GUSTA.match(e.descripcion) or COMPARTIR_POST.match(e.descripcion)
                  or COMPARTIR_REEL.match(e.descripcion.strip()) or BOTON_DE_BARRA.match(e.descripcion.strip())]
    margen = alto * .02
    for fraccion in preferidos:
        y = int(alto * fraccion)
        if not any(e["limites"][1] - margen <= y <= e["limites"][3] + margen for e in peligrosos):
            return int(imagen.width * .5), y
    raise NoEncontrado("no hay un punto libre de botones para deslizar; no se deslizará")


def leer_estable(tel, huella, segundos=6):
    """Lectura cuando dos lecturas seguidas coinciden en lo que importa (carga o inercia)."""
    fin = time.monotonic() + segundos
    anterior = None
    while True:
        es = leer(tel)
        actual = huella(es)
        if actual == anterior or time.monotonic() >= fin:
            return es
        anterior = actual
        tel.pausa(.5)


# --- Inicio, cuenta propia y rotación ---

def fijar_vertical(tel):
    """Guarda la rotación del teléfono y la fija en vertical; restaurar_rotacion la devuelve."""
    antes = {}
    for clave in ("accelerometer_rotation", "user_rotation"):
        valor = tel._shell(f"settings get system {clave}").strip()
        antes[clave] = valor if re.fullmatch(r"\d|null", valor) else None
    tel._shell("settings put system accelerometer_rotation 0")
    tel._shell("settings put system user_rotation 0")
    tel.log("Pantalla fijada en vertical durante la ronda")
    return antes


def restaurar_rotacion(tel, antes):
    # Sin tel._shell: tiene que funcionar también después de pulsar Detener.
    try:
        for clave in ("user_rotation", "accelerometer_rotation"):
            valor = antes.get(clave)
            if valor == "null":
                tel.ctrl.adb.shell(tel.serie, f"settings delete system {clave}")
            elif valor is not None:
                tel.ctrl.adb.shell(tel.serie, f"settings put system {clave} {valor}")
        tel.log("Rotación de la pantalla restaurada")
    except Exception as e:  # el teléfono pudo desconectarse; queda en vertical, que no hace daño
        tel.log(f"no se pudo restaurar la rotación: {e}")


# --- Avisos de Android (24-11-2026) ---
# El enlace profile.php?id=… abría en todos los teléfonos el aviso de Android «Open with / Abrir con» con dos
# «Facebook» y «Just once / Always». La ronda no lo veía y daba «no abrió un perfil… en 60 s». El usuario pidió:
# en ese aviso, Facebook y «Siempre»; y ante cualquier otro aviso parecido, que se revise y se le pregunte, sin
# dar error de inmediato. En los 28 teléfonos que lo mostraban se pulsó «Always» con la segunda «Facebook»
# (la que venía marcada en 27 de ellos) y en todos abrió bien el perfil.
IDS_AVISO = {"alertTitle", "message", "button1", "button2", "button3", "button_always", "button_once",
             "aerr_close", "aerr_wait", "aerr_app_info",  # «Facebook no responde»
             "permission_allow_button", "permission_deny_button", "permission_message"}  # permisos de Android
SEGUNDOS_AVISO = 180  # lo que se espera a que el usuario resuelva en el teléfono un aviso desconocido


def es_abrir_con(es):
    """El aviso de Android que pregunta con qué app abrir el enlace («Open with» / «Abrir con»)."""
    return any(e.id == "button_always" for e in es) and any(e.id == "text1" for e in es)


def texto_aviso(es):
    """Texto de un aviso de Android (no de Facebook) a la vista, o None si no hay ninguno."""
    if not any(e.id in IDS_AVISO for e in es):
        return None
    # Sin la barra de estado (reloj, señal, batería), los botones de Android ni el asa «Edge panels».
    estado = max((e["limites"][3] for e in es if e.id in ("clock", "battery", "wifi_combo", "mobile_signal",
                                                          "battery_percentage_view")), default=0)
    textos = []
    for e in es:
        if (de_facebook(e) or e.id in SISTEMA_NAVEGACION or e.id.startswith("trigger_layout")
                or e["limites"][3] <= estado):
            continue
        for t in (e.texto, e.descripcion):
            t = (t or "").strip()
            if t and t not in textos:
                textos.append(t)
    return " · ".join(textos)[:200] or "aviso sin texto"


def elegir_facebook_siempre(tel, es):
    """En «Open with», marca Facebook y pulsa «Always»/«Siempre». False si el aviso no ofrece Facebook.

    Con dos «Facebook» se marca la segunda: es la que abrió bien el perfil en los 28 teléfonos el 24-11-2026.
    Nunca se toca «Just once» ni otra app.
    """
    apps = [e for e in es if e.id == "text1" and e.texto.strip()]
    facebook = [e for e in apps if _plano(e.texto) == "facebook"]
    if not facebook:
        return False
    objetivo = facebook[-1]
    # La celda tocable que contiene el nombre (icono y texto); si no se identifica, el propio texto.
    celdas = [e for e in es if e.get("tocable") and _dentro(e, *objetivo.centro) and e.id not in IDS_AVISO]
    celda = min(celdas, key=_area) if celdas else objetivo
    tel.tocar(celda)  # en Samsung solo la marca; en otros Android puede abrirla ya (una vez)
    tel.pausa(.8)
    es = leer(tel)
    siempre = [e for e in es if e.id == "button_always" and e.get("tocable")]
    if es_abrir_con(es) and len(siempre) == 1:
        tel.tocar(siempre[0])
        tel.log("Android preguntó con qué abrir el enlace: se eligió Facebook y «Siempre» (pedido por el usuario)")
    else:
        tel.log("Android preguntó con qué abrir el enlace: se eligió Facebook")
    return True


def esperar_aviso(tel, es, texto, segundos=SEGUNDOS_AVISO):
    """Aviso de Android desconocido: no se toca. Se avisa en el Registro, se guarda su pantalla y se espera a que
    alguien lo resuelva en el teléfono (desde la ventana). Si sigue ahí, error con el texto del aviso."""
    guardar_caso(tel, "aviso_android", es)
    tel.log(f"Android muestra un aviso: «{texto}». No se toca: resuélvelo en el teléfono; "
            f"la ronda espera hasta {segundos} s")
    fin = time.monotonic() + segundos
    while time.monotonic() < fin:
        tel.pausa(3)
        actual = leer(tel)
        if texto_aviso(actual) is None:
            tel.log("El aviso de Android ya no está; la ronda sigue")
            return
        if es_abrir_con(actual) and elegir_facebook_siempre(tel, actual):
            return
    raise NoEncontrado(f"Android muestra un aviso sin resolver: «{texto}»; no se tocó nada (revísalo en el teléfono)")


def resolver_aviso(tel, es):
    """True si había un aviso de Android y se resolvió (Facebook y «Siempre», o alguien lo cerró a mano)."""
    if es_abrir_con(es) and elegir_facebook_siempre(tel, es):
        return True
    texto = texto_aviso(es)
    if texto is None:
        return False
    esperar_aviso(tel, es, texto)
    return True


def esperar_inicio(tel, segundos=30):
    fin = time.monotonic() + segundos
    while True:
        es = leer(tel)
        if any(INICIO_APP.match(e.descripcion) or MENU_APP.match(e.descripcion.strip())
               or QUE_PIENSAS.match((e.texto or e.descripcion).strip()) for e in es):
            return
        if resolver_aviso(tel, es):
            fin = max(fin, time.monotonic() + 15)
            continue
        if any(INICIAR_SESION.match((e.texto or e.descripcion).strip()) for e in es):
            raise NoReintentable("Facebook no tiene una sesión abierta en este teléfono; no se hará nada")
        if time.monotonic() >= fin:
            raise NoEncontrado(f"Facebook no mostró su pantalla principal en {segundos} s")
        tel.pausa(1)


def nombre_perfil(es):
    """Nombre bajo la foto del perfil (o de la página), arriba de las pestañas; None si no se ve."""
    fotos = [e for e in es if FOTO_PERFIL.match(e.descripcion.strip())]
    if not fotos:
        return None
    foto = min(fotos, key=lambda e: e["limites"][1])
    fx1, fy1, fx2, fy2 = foto["limites"]
    techo = fy2 - (fy2 - fy1) * .2
    suelo = min((e["limites"][1] for e in es if es_pestana_perfil(e)), default=float("inf"))

    def junto_a_la_foto(e):
        # Perfiles en modo profesional (20-11-2026): el nombre va a la derecha de la foto, a su
        # altura, y debajo queda la categoría («Digital creator»), que no es el nombre.
        x1, y1, x2, y2 = e["limites"]
        return x1 >= fx2 - 2 and fy1 <= (y1 + y2) / 2 <= fy2

    def en_su_sitio(e):
        return e.texto.strip() and e["limites"][3] <= suelo and (e["limites"][1] >= techo or junto_a_la_foto(e))

    candidatos = [e for e in es if e.get("clase") == "Button" and en_su_sitio(e)]
    if not candidatos:
        # 4-12-2026 (RFCN206SPWB, RFCN303S02H, RFCN80JBZVE): en la versión nueva de Facebook el nombre ya no es
        # un botón sino un texto (ViewGroup) bajo la foto. Solo se mira si no hay ningún botón con texto, así los
        # teléfonos con la versión anterior leen exactamente lo mismo que antes. El más alto es el nombre (debajo
        # van seguidores, «Add to story», etc.).
        candidatos = [e for e in es if e.get("clase") in ("ViewGroup", "TextView") and en_su_sitio(e)]
    if not candidatos:
        return None
    return min(candidatos, key=lambda e: (e["limites"][1], e["limites"][0])).texto.strip()


def boton_ir_al_perfil(es, alto):
    """La foto propia de arriba a la izquierda («Go to profile») del inicio nuevo de Facebook; None si no está."""
    botones = [e for e in es if e.get("tocable") and IR_AL_PERFIL.match(e.descripcion.strip())
               and e.centro[1] < alto * .15]
    return botones[0] if len(botones) == 1 else None


def cuenta_por_perfil(tel, boton, segundos=12):
    """Nombre de la cuenta abierta leído en su propio perfil; None si no se pudo. Siempre vuelve atrás.

    4-12-2026 (RFCN206SPWB, RFCN303S02H, RFCN80JBZVE): la versión nueva de Facebook no tiene el botón Menú arriba
    (va en la barra de abajo, que Android no deja leer). La foto de arriba a la izquierda abre el perfil propio,
    que se reconoce por «Edit profile» / «Editar perfil». Solo navegación.
    """
    tel.tocar(boton)
    fin = time.monotonic() + segundos
    nombre = None
    while nombre is None:
        tel.pausa(.7)
        es = leer(tel)
        if any(EDITAR_PERFIL.match((e.descripcion or e.texto).strip()) for e in es):
            nombre = nombre_perfil(es)
        if nombre is None and time.monotonic() >= fin:
            break
    tel.atras()  # vuelve al inicio
    return nombre


class SinMenu(NoEncontrado):
    """No se vio ni el botón Menú ni la foto «Go to profile» para leer la cuenta."""


def verificar_cuenta_activa(tel, propia):
    """Abre el menú de Facebook y exige ver el nombre esperado en su cabecera.

    El menú dice «Caro Andrea, consulta tu perfil» («…, see your profile» en inglés). Se usa el botón
    Menú de arriba porque en algunos teléfonos la pestaña Perfil queda bajo los botones de Android.
    """
    try:
        nombre = leer_cuenta_activa(tel)
    except SinMenu:
        raise NoReintentable("no se encontró el botón Menú de Facebook para comprobar la cuenta; no se hará nada") from None
    if nombre and _plano(nombre) == _plano(propia):
        tel.log(f"Sesión de Facebook confirmada: {nombre}")
        return
    raise NoReintentable(f"la sesión abierta en Facebook no es «{propia}» (el menú muestra: "
                         f"{nombre or 'ningún nombre'}); no se hará nada en este teléfono")


def leer_cuenta_activa(tel):
    """Nombre de la cuenta abierta, del menú o del perfil propio; None si no se pudo leer. Vuelve al inicio.

    Es la lectura que hacía verificar_cuenta_activa (4-12-2026, separada para el punto 8b). Lanza SinMenu si no
    hay por dónde leerla.
    """
    punto = None
    for _ in range(4):
        es = leer(tel)
        imagen = capturar(tel)
        alto = imagen.height
        inicio = next((e for e in es if INICIO_APP.match(e.descripcion)), None)
        if inicio is not None and not inicio.activo and centro_visible(inicio, es, alto):
            tel.tocar(centro_visible(inicio, es, alto))  # Facebook quedó en otra pestaña: volver a Inicio
            tel.pausa(1.5)
            continue
        menu = next((e for e in es if e.get("tocable") and MENU_APP.match(e.descripcion.strip())), None)
        if menu is not None:
            # Al bajar por el inicio, la barra de arriba queda medio tapada por la de estado:
            # se toca la franja que asoma, nunca la barra de estado.
            x1, y1, x2, y2 = menu["limites"]
            arriba = max(y1, barra_estado(es, alto))
            if y2 - arriba >= alto * .01:
                punto = ((x1 + x2) // 2, (arriba + y2) // 2)
                break
        elif boton_ir_al_perfil(es, alto) is not None:  # 4-12-2026: Facebook nuevo, sin Menú arriba
            punto = boton_ir_al_perfil(es, alto)
            break
        x, y = inicio_de_deslizamiento(es, imagen, (.35, .3, .4, .25, .45))
        tel._shell(f"input swipe {x} {y} {x} {y + int(alto * .3)} 400")  # muestra la barra de arriba
        tel.pausa(1)
    if punto is None:
        raise SinMenu("no se encontró el botón Menú de Facebook para leer la cuenta")
    if not isinstance(punto, tuple):
        return cuenta_por_perfil(tel, punto)
    tel.tocar(punto)
    fin = time.monotonic() + 10
    nombre = None
    while nombre is None:
        es = leer(tel)
        nombre = next((CUENTA_MENU.match(e.descripcion.strip()).group("nombre").strip() for e in es
                       if CUENTA_MENU.match(e.descripcion.strip())), None)
        if nombre is None:
            if time.monotonic() >= fin:
                break
            tel.pausa(.5)
    tel.atras()  # cierra el menú
    return nombre


# --- Cuentas repetidas en una misma ejecución (4-12-2026, punto 8b; igual que en la ronda de Instagram) ---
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


def cuenta_para_ronda(tel, intentos=3):
    """Nombre de la cuenta abierta para saber si está repetida; None si no se pudo leer (la ronda sigue igual)."""
    for vez in range(1, intentos + 1):
        try:
            nombre = leer_cuenta_activa(tel)
        except NoEncontrado as e:
            tel.log(f"{e} (lectura {vez}/{intentos})")
            nombre = None
        if nombre:
            return nombre
        if vez < intentos:
            try:
                esperar_inicio(tel)
            except NoEncontrado:
                return None
    return None


# --- Perfil y pestañas ---

def hay_perfil_o_visor(es):
    # No sirve buscar botones Me gusta: el inicio de Facebook también los tiene.
    return any(es_pestana_perfil(e) or VISOR_REEL.match(e.descripcion.strip())
               or COMPARTIR_AHORA.match((e.descripcion or e.texto).strip()) for e in es) or hoja_nueva(es)


def salir_del_perfil(tel, intentos=4):
    """Atrás hasta que no se vea un perfil, un visor o la hoja de compartir (solo navegación).

    Devuelve True si ya no se ve ninguno. Atrás en el inicio de Facebook solo lo cierra.
    """
    for intento in range(intentos + 1):
        try:
            es = leer(tel, limpieza=True)
        except NoEncontrado:
            return False
        if not hay_perfil_o_visor(es):
            return True
        if intento < intentos:
            tel.atras()
    return False


def en_inicio(es):
    """El inicio de Facebook a la vista (su pestaña Inicio activa o «¿Qué estás pensando?»), sin perfil."""
    if hay_perfil_o_visor(es):
        return False
    return any((INICIO_APP.match(e.descripcion) and e.activo) or QUE_PIENSAS.match((e.texto or e.descripcion).strip())
               for e in es)


def abrir_perfil(tel, cuenta, segundos=60):
    """Abre el perfil por su enlace y devuelve el nombre que muestra Facebook.

    24-11-2026: con 39 teléfonos a la vez y un enlace profile.php?id=…, el perfil tardaba 21-29 s en abrirse
    (justo después de abrir Facebook): con 25 s de espera casi todos los teléfonos daban error. Ahora 60 s.
    """
    # Si siguiera en pantalla el perfil anterior, un enlace que no abre nada se confundiría con él.
    if not salir_del_perfil(tel):
        raise NoEncontrado("no se pudo salir del perfil anterior; no se abrirá otro encima")
    url = url_de_perfil(cuenta)
    tel.progreso(f"Abriendo {cuenta}")
    orden = f"am start -a android.intent.action.VIEW -d {shlex.quote(url)} {PAQUETE}"
    tel._shell(orden)
    inicio = time.monotonic()
    fin = inicio + segundos
    anterior = None
    reenviado = False
    while True:
        tel.pausa(1)
        es = leer(tel)
        if resolver_aviso(tel, es):  # «Open with»: Facebook y «Siempre»; otro aviso: se espera al usuario
            fin = max(fin, time.monotonic() + 20)
            continue
        nombre = nombre_perfil(es)
        if nombre and buscar_pestana(es, "primera"):
            if nombre == anterior:  # dos lecturas iguales: el perfil terminó de cargar
                return nombre
            anterior = nombre
        else:
            anterior = None
            # Solo sin perfil en pantalla: una publicación compartida y borrada dice lo mismo.
            if NO_DISPONIBLE.search(_plano(" ".join(e.texto + " " + e.descripcion for e in es))):
                raise NoEncontrado("Facebook dice que el perfil no está disponible; revisa el enlace")
            # A veces Facebook recibe el enlace pero se queda en su inicio (RFCN206SPWB, 20-11-2026):
            # pasados unos segundos en el inicio, el enlace se envía una vez más.
            if not reenviado and time.monotonic() - inicio >= 8 and en_inicio(es):
                reenviado = True
                tel.log(f"{cuenta}: Facebook se quedó en el inicio; se envía el enlace otra vez")
                tel._shell(orden)
                fin = max(fin, time.monotonic() + 15)
        if time.monotonic() >= fin:
            guardar_caso(tel, "perfil_no_abrio", es)
            raise NoEncontrado(f"el enlace {url} no abrió un perfil de Facebook con pestañas en {segundos} s")


def buscar_pestana(es, cual):
    """'primera' (Todo o Publicaciones) o 'reels', por su descripción "Reels, 3 de 4"."""
    for e in es:
        m = es_pestana_perfil(e)
        if m and ((cual == "primera" and m.group("n") == "1") or (cual == "reels" and _plano(m.group("nombre")) == "reels")):
            return e
    return None


def esperar_pestana(tel, cual, segundos):
    fin = time.monotonic() + segundos
    while True:
        pestana = buscar_pestana(leer(tel), cual)
        if pestana is not None:
            return pestana
        if time.monotonic() >= fin:
            nombre = "Reels" if cual == "reels" else "de publicaciones"
            raise NoEncontrado(f"el perfil no muestra la pestaña {nombre}")
        tel.pausa(.5)


def abrir_pestana(tel, cual):
    # El perfil puede moverse mientras carga: solo se toca una pestaña quieta.
    nombre = "Reels" if cual == "reels" else "de publicaciones"
    for intento in range(1, 4):
        pestana = esperar_pestana(tel, cual, 15)
        if pestana.activo:
            return
        tel.pausa(.3)
        actual = esperar_pestana(tel, cual, 5)
        if actual.activo:
            return
        if actual["limites"] != pestana["limites"]:
            tel.log(f"Pestaña {nombre}: se movió mientras cargaba; se volverá a localizar")
            continue
        es = leer(tel)
        actual = buscar_pestana(es, cual) or actual
        punto = centro_visible(actual, es, capturar(tel).height)
        if punto is None or tapado(actual, es, punto):
            raise NoEncontrado(f"la pestaña {nombre} está tapada o bajo los botones de Android; no se tocará")
        tel.tocar(punto)
        fin = time.monotonic() + 5
        while time.monotonic() < fin:
            ahora = buscar_pestana(leer(tel), cual)
            if ahora is not None and ahora.activo:
                return
            tel.pausa(.5)
        tel.log(f"Pestaña {nombre}: el toque no la activó (intento {intento}/3)")
    raise NoEncontrado(f"no se pudo activar la pestaña {nombre} tras 3 comprobaciones")


# --- Reels ---

def celdas_reel(es, alto):
    """{número: celda} de la pestaña Reels; solo celdas con buena parte visible.

    El centro de cada celda devuelta es el de su parte visible: entre las pestañas pegadas arriba
    y los botones de Android abajo, donde el toque sí le llega a Facebook.
    """
    tope, fondo = zona_superior(es, alto), fondo_util(es, alto)
    celdas = {}
    for e in es:
        m = CELDA_REEL.match(e.descripcion.strip())
        if not m or not e.get("tocable"):
            continue
        x1, y1, x2, y2 = e["limites"]
        if x2 <= x1 or min(y2, fondo) - max(y1, tope) < alto * .09:
            continue  # recortada por un borde: no se abre
        punto = centro_visible(e, es, alto, tope)
        if tapado(e, es, punto):
            continue  # algo flotando encima (barra «Seguir»…): el toque no le llegaría
        celdas.setdefault(int(m.group(1)), Elemento({**e, "centro": list(punto)}))
    return celdas


def cuadricula_reels(tel, necesarios):
    """Celdas visibles de la pestaña Reels; si faltan y la cuadrícula queda abajo, sube el perfil una vez."""
    def huella(es):
        return sorted((e.descripcion, tuple(e["limites"])) for e in es
                      if CELDA_REEL.match(e.descripcion.strip()) or e.get("clase") == "TabWidget")
    es = leer_estable(tel, huella)
    alto = capturar(tel).height
    celdas = celdas_reel(es, alto)
    if all(n in celdas for n in necesarios):
        return celdas
    pestana = buscar_pestana(es, "reels")
    if pestana is None or pestana["limites"][1] < alto * .4:
        return celdas  # las pestañas ya están arriba: lo que falta no es por el borde
    x, inicio = inicio_de_deslizamiento(es, capturar(tel), (.8, .75, .85, .7))
    fin = int(max(alto * .1, inicio - (pestana["limites"][1] - alto * .25)))
    tel.log("La cuadrícula de reels queda cortada abajo; se desliza el perfil para verla")
    tel._shell(f"input swipe {x} {inicio} {x} {fin} 1200")
    tel.pausa(1)
    return celdas_reel(leer_estable(tel, huella), alto)


def autores_reel(es):
    nombres = set()
    for e in es:
        m = AUTOR_REEL_DESC.match(e.descripcion.strip())
        if m:
            nombres.add(_plano(autor_de(m)))
        m = AUTOR_REEL_TEXTO.match(e.texto.strip())
        if m:
            nombres.add(_plano(m.group(1)))
    return nombres


def identidad_reel(es):
    """Pie del reel en pantalla (el que contiene la foto del autor) y su número de comentarios."""
    avatar = next((e for e in es if AUTOR_REEL_DESC.match(e.descripcion.strip())), None)
    if avatar is None:
        return None
    x, y = avatar.centro
    pies = [e for e in es if e.get("clase") == "ViewGroup" and e.descripcion.strip() and _dentro(e, x, y) and de_facebook(e)
            and e["limites"][3] - e["limites"][1] > (avatar["limites"][3] - avatar["limites"][1]) * 3]
    pie = min(pies, key=lambda e: (e["limites"][3] - e["limites"][1]), default=None)
    comentarios = next((e.descripcion.strip() for e in es if e.get("tocable") and COMENTARIOS.match(e.descripcion.strip())), "")
    return ((pie.descripcion.strip()[:200] if pie else ""), comentarios)


def mismo_reel(a, b):
    """Compara por el pie; el número de comentarios solo cuenta si el reel no tiene pie
    (mientras se ve un reel largo pueden llegar comentarios nuevos)."""
    if a is None or b is None:
        return False
    if a[0] or b[0]:
        return a[0] == b[0]
    return a[1] == b[1]


def controles_reel(es, nombre, ident=None):
    if _plano(nombre) not in autores_reel(es):
        raise NoEncontrado(f"no se confirmó que el reel abierto sea de {nombre}")
    if ident is not None and not mismo_reel(identidad_reel(es), ident):
        raise NoEncontrado("el visor ya muestra otro reel; no se tocará")
    likes = [e for e in es if e.get("tocable") and BOTON_ME_GUSTA.match(e.descripcion)]
    if len(likes) != 1:
        raise NoEncontrado("no hay un único botón Me gusta en el visor del reel")
    compartir = [e for e in es if e.get("tocable") and COMPARTIR_REEL.match(e.descripcion.strip())]
    if tapado(likes[0], es) or (len(compartir) == 1 and tapado(compartir[0], es)):
        raise NoEncontrado("hay algo encima de los botones del reel; no se tocará")
    return {"like": likes[0], "compartir": compartir[0] if len(compartir) == 1 else None}


def abrir_visor(tel, nombre, segundos=20):
    """Espera el visor del reel recién tocado, en vertical y de este autor; devuelve su identidad."""
    fin = time.monotonic() + segundos
    while True:
        tel.pausa(.8)
        es = leer(tel)
        if any(e.id == "land_guide_text" for e in es):
            raise NoEncontrado("Android muestra su aviso de pantalla completa sobre el reel; acéptalo una vez a mano "
                               "o activa «bloquear vertical»")
        imagen = capturar(tel)
        if imagen.width > imagen.height:
            raise NoEncontrado("Facebook abrió el reel en horizontal (teléfono tumbado con giro automático); "
                               "activa «bloquear vertical»")
        try:
            controles_reel(es, nombre)
            ident = identidad_reel(es)
            if ident is not None:
                return ident
        except NoEncontrado as e:
            if time.monotonic() >= fin:
                raise NoEncontrado(f"el visor del reel no mostró sus controles: {e}")
        if time.monotonic() >= fin:
            raise NoEncontrado("no se pudo identificar el reel abierto")


def _segundos(texto):
    m = TIEMPO.match(texto.strip())
    if not m:
        return None
    horas, minutos, segundos = m.groups()
    return int(horas or 0) * 3600 + int(minutos) * 60 + int(segundos)


def _area(e):
    x1, y1, x2, y2 = e["limites"]
    return max(0, x2 - x1) * max(0, y2 - y1)


def tiempo_reel(es):
    """(avance entre 0 y 1, duración en s o None) con la barra del video a la vista; None si no se ve.

    Facebook solo muestra la barra con el reel en pausa: un SeekBar con texto de 0.0 a 1000.0 y,
    al lado, «0:17 / 0:26».
    """
    barras = [e for e in es if e.get("clase") == "SeekBar"]
    if len(barras) != 1:
        return None
    barra = barras[0]
    try:
        valor = float(barra.texto.strip().replace(",", "."))
    except ValueError:
        return None
    if not math.isfinite(valor) or not 0 <= valor <= 1000.5:
        return None
    alto_barra = barra["limites"][3] - barra["limites"][1]
    tiempos = sorted((e for e in es if e.get("clase") == "TextView" and _segundos(e.texto) is not None
                      and abs(e.centro[1] - barra.centro[1]) <= alto_barra * 1.5), key=lambda e: e["limites"][0])
    duracion = _segundos(tiempos[-1].texto) if len(tiempos) >= 2 else None
    return min(valor / 1000, 1.0), duracion


def punto_del_video(es, nombre):
    """Punto del video del reel abierto lejos de sus botones: tocarlo lo pausa y muestra la barra."""
    avatar = next((e for e in es if AUTOR_REEL_DESC.match(e.descripcion.strip())
                   and _plano(autor_de(AUTOR_REEL_DESC.match(e.descripcion.strip()))) == _plano(nombre)), None)
    if avatar is None:
        raise NoEncontrado("no se encontró el autor del reel para ubicar su video")
    marcos = [e for e in es if CONTROLES_VIDEO.match(e.descripcion.strip()) and _dentro(e, *avatar.centro)]
    if not marcos:
        raise NoEncontrado("no se encontró el video del reel abierto")
    marco = min(marcos, key=_area)
    x1, y1, x2, y2 = marco["limites"]
    x, y = int(x1 + (x2 - x1) * .35), int(y1 + (y2 - y1) * .32)
    for e in es:
        if e is not marco and e.get("tocable") and _dentro(e, x, y) and _area(e) < _area(marco) * .5:
            raise NoEncontrado(f"hay un control sobre el video («{(e.descripcion or e.texto)[:30]}»); no se tocará")
    return x, y


def pausar_y_leer(tel, nombre, segundos=6):
    """Pausa el reel (tocando el video o «Pausar»).

    Devuelve (avance, duración, botón Reproducir, momento del toque, elementos en pausa).
    """
    es = leer(tel)
    reproducir = next((e for e in es if e.get("tocable") and REPRODUCIR.match(e.descripcion.strip())), None)
    tiempo = tiempo_reel(es)
    momento = time.monotonic()
    if reproducir is None or tiempo is None:
        pausar = next((e for e in es if e.get("tocable") and PAUSAR.match(e.descripcion.strip())), None)
        tel.tocar(pausar if pausar is not None else punto_del_video(es, nombre), espera=0)
        momento = time.monotonic()
        fin = momento + segundos
        while True:
            tel.pausa(.4)
            es = leer(tel)
            reproducir = next((e for e in es if e.get("tocable") and REPRODUCIR.match(e.descripcion.strip())), None)
            tiempo = tiempo_reel(es)
            if reproducir is not None and tiempo is not None:
                break
            if time.monotonic() >= fin:
                raise NoEncontrado("al tocar el video no apareció el reel en pausa con su barra de avance")
    return tiempo[0], tiempo[1], reproducir, momento, es


def reanudar(tel, reproducir, segundos=5):
    """Toca Reproducir y devuelve el momento del toque, cuando se confirma que el reel siguió."""
    tel.tocar(reproducir, espera=0)
    momento = time.monotonic()
    fin = momento + segundos
    while True:
        tel.pausa(.3)
        if not any(e.get("tocable") and REPRODUCIR.match(e.descripcion.strip()) for e in leer(tel)):
            return momento
        if time.monotonic() >= fin:
            raise NoEncontrado("el reel no se reanudó al tocar Reproducir")


def _distancia_circular(a, b):
    d = abs(a - b) % 1
    return min(d, 1 - d)


def esperar_viendo(tel, ident, segundos, etiqueta):
    """Espera con el reel en marcha; True si Facebook pasó solo a otro reel."""
    fin = time.monotonic() + segundos
    while True:
        falta = fin - time.monotonic()
        if falta <= 0:
            return False
        tel.progreso(etiqueta)
        tel.pausa(min(4.0, falta))
        if falta > 4.0:
            actual = identidad_reel(leer(tel))
            if actual is not None and not mismo_reel(actual, ident):
                return True


def volver_al_reel(tel, nombre, ident):
    """Facebook pasó al siguiente reel al terminar: se vuelve uno atrás deslizando hacia abajo."""
    imagen = capturar(tel)
    x, y = inicio_de_deslizamiento(leer(tel), imagen, (.3, .25, .35, .2))
    tel._shell(f"input swipe {x} {y} {x} {y + int(imagen.height * .45)} 600")
    fin = time.monotonic() + 8
    while time.monotonic() < fin:
        tel.pausa(.8)
        es = leer(tel)
        if _plano(nombre) in autores_reel(es) and mismo_reel(identidad_reel(es), ident):
            return
    raise NoEncontrado("Facebook pasó a otro reel y no se pudo volver al que se vio; no se tocará")


def ver_completo(tel, p, fila, nombre, ident):
    """Ve el reel entero: lo pausa para leer avance y duración, lo deja correr y comprueba que dio
    la vuelta mirando la barra en pausa justo antes y justo después del final. Termina en pausa.

    Facebook no expone el avance mientras el video corre, así que cada comprobación es pausar,
    leer y seguir (solo los controles del reproductor: nunca Avanzar ni Retroceder).
    """
    limite = float(p.get("limite_reel_segundos", 600))
    inicio = time.monotonic()
    pos, duracion, reproducir, _, _ = pausar_y_leer(tel, nombre)
    if not duracion:
        raise NoEncontrado("Facebook no mostró la duración del reel; no se dará por visto completo")
    # Si ya empezó, primero hasta el final y luego una vuelta completa (como en Instagram).
    vueltas_necesarias = 1 if pos <= .02 else 2
    if duracion * (vueltas_necesarias - pos) > limite:
        raise NoEncontrado(f"el reel dura {duracion} s y no cabe en el límite de espera de {limite:g} s")
    tel.log(f"Viendo reel completo ({duracion} s); esperando el final de la reproducción")
    # Cada pausa tarda ~1 s: además de la barra, se cuenta con el tiempo real entre Reproducir y
    # la pausa, para que en reels muy cortos la muestra no caiga siempre en el mismo punto.
    tolerancia = min(2.0, duracion * .2)
    margen = min(2.5, duracion * .25)
    vueltas, sin_avance = 0, 0.0
    while vueltas < vueltas_necesarias:
        if time.monotonic() - inicio > limite:
            raise NoEncontrado(f"no se confirmó el final del reel en {limite:g} s (límite de espera)")
        inicio_vuelta = reanudar(tel, reproducir)
        restante = (1 - pos) * duracion
        # Se mira la barra poco antes del final y, cuando ya está cerca, poco después.
        espera = restante - margen if restante > margen + .5 else restante + margen
        etiqueta = f"Viendo reel · vuelta {vueltas + 1}/{vueltas_necesarias} · dura {duracion} s"
        avanzo = esperar_viendo(tel, ident, espera, etiqueta)
        if not avanzo:
            try:
                nuevo, _, reproducir, pausado, es = pausar_y_leer(tel, nombre)
                actual = identidad_reel(es)
                avanzo = actual is not None and not mismo_reel(actual, ident)
            except NoEncontrado:
                es = leer(tel)
                if _plano(nombre) in autores_reel(es) and mismo_reel(identidad_reel(es), ident):
                    raise  # sigue el mismo reel: el fallo es real
                avanzo = True  # el visor ya muestra otro reel (puede ser de otro autor)
        if avanzo:
            # Al terminar, Facebook puede pasar solo al siguiente reel: eso también es un final.
            volver_al_reel(tel, nombre, ident)
            vueltas += 1
            pos, _, reproducir, _, _ = pausar_y_leer(tel, nombre)
            continue
        esperado = pos + (pausado - inicio_vuelta) / duracion
        coherente = _distancia_circular(nuevo, esperado % 1) * duracion <= tolerancia
        if nuevo < pos - .02:
            vueltas += max(1, int(esperado)) if coherente else 1  # la barra volvió atrás: dio la vuelta
            sin_avance = 0.0
        elif coherente and int(esperado) >= 1:
            vueltas += int(esperado)  # reel corto: dio la vuelta y pasó del punto de antes
            sin_avance = 0.0
        elif nuevo - pos < .005:
            sin_avance += pausado - inicio_vuelta
            if sin_avance > 60:
                raise NoEncontrado("el reel no avanza desde hace 60 s (¿sin conexión?); no se confirmó el reel completo")
        else:
            sin_avance = 0.0
        pos = nuevo
    fila["reels completos"] = fila.get("reels completos", 0) + 1
    tel.log("Reel completo confirmado: su barra dio la vuelta y quedó en pausa")


def sin_reels(es):
    """True si la pestaña Reels dice que el perfil no tiene reels y no se ve ninguna celda."""
    return (not any(CELDA_REEL.match(e.descripcion.strip()) for e in es)
            and any(SIN_REELS.match(_plano(e.texto or e.descripcion)) for e in es))


def esperar_reels_o_vacio(tel, segundos=8):
    """Tras abrir la pestaña Reels: True si el perfil no tiene reels; False en cuanto asoma una celda
    (o si no se sabe: entonces decide cuadricula_reels, como siempre)."""
    fin = time.monotonic() + segundos
    while True:
        es = leer(tel)
        if any(CELDA_REEL.match(e.descripcion.strip()) for e in es):
            return False
        if sin_reels(es):
            return True
        if time.monotonic() >= fin:
            return False
        tel.pausa(.5)


def ronda_reels(tel, p, fila, nombre, propia):
    cantidad = int(p["reels_por_cuenta"])
    numeros = None
    for turno in range(cantidad):
        abrir_pestana(tel, "reels")
        if numeros is None and esperar_reels_o_vacio(tel):
            fila["notas"] += "el perfil no tiene reels. "
            tel.log(f"{nombre}: el perfil no tiene reels; se sigue con sus publicaciones")
            return
        celdas = cuadricula_reels(tel, list(range(1, cantidad + 1)) if numeros is None else [numeros[turno]])
        if not celdas and sin_reels(leer(tel)):
            fila["notas"] += "el perfil no tiene reels. "
            tel.log(f"{nombre}: el perfil no tiene reels; se sigue con sus publicaciones")
            return
        if numeros is None:
            if p.get("seleccion_reels", OPCIONES["seleccion_reels"][0]) == "Al azar (visibles)":
                if cantidad > len(celdas):
                    raise NoEncontrado(f"se pidieron {cantidad} reels al azar, pero solo se ven {len(celdas)}")
                numeros = random.sample(sorted(celdas), cantidad)
            else:
                numeros = list(range(1, cantidad + 1))
        numero = numeros[turno]
        if numero not in celdas:
            raise NoEncontrado(f"el reel {numero} del perfil no está visible; no se abrirán celdas no identificadas")
        tel.progreso(f"Reel {turno + 1}/{cantidad} · número {numero} del perfil")
        tel.tocar(celdas[numero])
        ident = abrir_visor(tel, nombre)
        if p.get("ver_reel_completo", False):
            ver_completo(tel, p, fila, nombre, ident)
        try:
            ya_estaba = interactuar(tel, p, fila, "reel",
                                    lambda limpieza=False: controles_reel(leer(tel, limpieza), nombre, ident), propia)
        except Dudoso as e:
            # Como en Instagram (23-11-2026): un reel que no deja leer su botón no para la cuenta. No se tocó
            # nada; se anota, nunca cuenta como «ya estaba» y se sigue con el siguiente.
            fila["notas"] += f"reel {numero}: no se tocó porque no se distinguió si ya tenía tu me gusta ({e}). "
            tel.log(f"Reel {numero}: {e}; no se tocó y la ronda sigue")
            ya_estaba = False
        fila["reels revisados"] += 1
        tel.atras()
        esperar_pestana(tel, "reels", 10)
        if ya_estaba:
            fila["notas"] += "se detuvo en un reel que ya tenía tu me gusta. "
            return


# --- Me gusta y compartir ---

def _fracciones(imagen, caja):
    x1, y1, x2, y2 = (int(round(v)) for v in caja)
    if x1 < 0 or y1 < 0 or x2 > imagen.width or y2 > imagen.height or x2 <= x1 or y2 <= y1:
        raise NoEncontrado("el botón está fuera de la captura")
    img = imagen.crop((x1, y1, x2, y2)).convert("RGB")
    pixeles = list(img.get_flattened_data()) if hasattr(img, "get_flattened_data") else list(img.getdata())
    n = len(pixeles)
    # Azul de Facebook (#0866FF, #1877F2 y el del tema oscuro), color de cualquier otra reacción
    # (rojo, amarillo…) y blanco del contorno del icono sobre el video.
    azul = sum(b >= 180 and r <= 90 and 70 <= g <= 170 and b - g >= 70 for r, g, b in pixeles) / n
    color = sum(max(c) - min(c) > 60 and max(c) > 100 for c in pixeles) / n
    blanco = sum(min(c) >= 225 for c in pixeles) / n
    return azul, color, blanco


def estado_me_gusta(imagen, boton, tipo):
    """True si ya hay me gusta (u otra reacción), False si no; ante la duda, no se toca.

    Manda lo que Facebook dice del botón («…, pressed» / «… to react.»). Solo si la descripción no es
    ninguna de las conocidas se decide por el color del icono.
    """
    descripcion = (boton.descripcion or "").strip()
    if boton.activo or ME_GUSTA_CON_REACCION.search(descripcion):
        return True
    if ME_GUSTA_SIN_REACCION.match(descripcion):
        # Sin reacción según Facebook. En un reel el icono es un contorno blanco y por dentro se ve el
        # video, así que un fondo de colores no significa nada (fallo del 20-11-2026). Solo se duda si
        # el icono se ve claramente relleno de azul: entonces Facebook y la imagen no coinciden.
        if _relleno_azul(imagen, boton):
            raise NoEncontrado(f"Facebook dice que no hay me gusta pero el botón se ve azul ({descripcion[:60]}); "
                               "no se tocará")
        return False
    return estado_visual_me_gusta(imagen, boton, tipo)


def _relleno_azul(imagen, boton):
    x1, y1, x2, y2 = boton["limites"]
    cx, cy = boton.centro
    radio = max(3, round(min(x2 - x1, y2 - y1) * .22))
    azul_centro, _, _ = _fracciones(imagen, (cx - radio, cy - radio, cx + radio, cy + radio))
    azul, _, _ = _fracciones(imagen, (x1, y1, x2, y2))
    return azul_centro >= .25 or azul >= .08


def estado_visual_me_gusta(imagen, boton, tipo):
    """Estado por el color del icono (True/False); si no está claro, error y no se toca.

    Sin me gusta, el icono es gris (publicaciones) o un contorno blanco sobre el video (reels).
    Con me gusta se vuelve azul; con otra reacción, del color de esa reacción.
    """
    x1, y1, x2, y2 = boton["limites"]
    if tipo == "reel":
        # El contorno blanco del icono deja ver el video por dentro: el centro del icono dice si
        # está relleno (azul con me gusta, rojo o amarillo con otra reacción).
        cx, cy = boton.centro
        radio = max(3, round(min(x2 - x1, y2 - y1) * .22))
        azul_centro, color_centro, _ = _fracciones(imagen, (cx - radio, cy - radio, cx + radio, cy + radio))
        azul, color, blanco = _fracciones(imagen, (x1, y1, x2, y2))
        if azul_centro >= .25 or azul >= .08:
            return True
        if color_centro >= .25:
            if blanco < .015:
                return True  # otra reacción: sin contorno blanco y relleno de color
        elif azul_centro <= .02 and azul <= .01 and blanco >= .015:
            return False
    else:
        azul, color, blanco = _fracciones(imagen, (x1, y1, x2, y2))
        if azul >= .02 or color >= .03:
            return True
        if color <= .005:
            return False
    raise NoEncontrado(f"estado visual ambiguo del botón Me gusta (azul {azul:.3f}, color {color:.3f}, "
                       f"blanco {blanco:.3f}); no se tocará")


def esperar_estado(tel, localizar, tipo, esperado, limpieza=False):
    ultimo = None
    for _ in range(8):
        try:
            boton = localizar(limpieza=limpieza)["like"]
            if estado_me_gusta(capturar(tel), boton, tipo) == esperado:
                return boton
        except NoEncontrado as e:
            ultimo = e
        time.sleep(0.5)
    detalle = f" ({ultimo})" if ultimo else ""
    raise NoEncontrado(f"no se confirmó el me gusta {'puesto' if esperado else 'retirado'}{detalle}; "
                       "no se repetirá el toque")


def hoja_nueva(es):
    """True si se ve la hoja de compartir nueva (sin «Compartir ahora»): su cabecera «Share to» y «Search people…»."""
    textos = [(e.texto or e.descripcion).strip() for e in es]
    return any(HOJA_NUEVA_TITULO.match(t) for t in textos) and any(HOJA_NUEVA_BUSCAR.match(t) for t in textos)


def abrir_hoja_compartir(tel, boton, propia, nueva_vale=False):
    """Toca Compartir y devuelve «Compartir ahora» de la hoja, sin tocarlo.

    4-12-2026: si sale la hoja nueva (sin «Compartir ahora»), con nueva_vale (Envío de mensaje, que solo usa su botón
    Messenger) devuelve None; si no, la cierra y da error en seguida, sin esperar los 8 s.
    """
    tel.tocar(boton)
    fin = time.monotonic() + 8
    while True:
        es = leer(tel)
        ahora = [e for e in es if e.get("tocable") and COMPARTIR_AHORA.match((e.descripcion or e.texto).strip())]
        if ahora:
            break
        if hoja_nueva(es):
            if nueva_vale:
                return None
            salir_de_la_hoja(tel)
            raise NoEncontrado("no apareció «Compartir ahora»: Facebook muestra la hoja de compartir nueva, que no lo "
                               "tiene; no se compartió nada")
        if time.monotonic() >= fin:
            salir_de_la_hoja(tel)
            raise NoEncontrado("no apareció «Compartir ahora» en la hoja de compartir")
        tel.pausa(.5)
    x, y = ahora[0].centro
    if len(ahora) != 1 or tapado(ahora[0], es) or any(ENVIAR_A.match(e.descripcion) and _dentro(e, x, y) for e in es):
        salir_de_la_hoja(tel)
        raise NoEncontrado("«Compartir ahora» no es un botón único y separado de los envíos por Messenger")
    if propia and not any(_plano(e.texto) == _plano(propia) for e in es):
        salir_de_la_hoja(tel)
        raise Bloqueado(f"la hoja de compartir no muestra la cuenta «{propia}»; no se compartirá nada")
    return ahora[0]


def hoja_abierta(tel, limpieza=False):
    es = leer(tel, limpieza)
    return any(COMPARTIR_AHORA.match((e.descripcion or e.texto).strip()) for e in es) or hoja_nueva(es)


def salir_de_la_hoja(tel, segundos=6):
    """Cierra la hoja de compartir con Atrás (nunca con sus botones) y comprueba que se cerró."""
    if not hoja_abierta(tel, limpieza=True):
        return
    tel.ctrl.adb.shell(tel.serie, "input keyevent 4")
    fin = time.monotonic() + segundos
    while hoja_abierta(tel, limpieza=True):
        if time.monotonic() >= fin:
            raise NoEncontrado("la hoja de compartir no se cerró con Atrás")
        time.sleep(.5)


def compartir_ahora(tel, boton, propia):
    ahora = abrir_hoja_compartir(tel, boton, propia)
    tel.revisar()
    tel.tocar(ahora)
    comprobar_bloqueo(tel)
    # Al publicar, la hoja se cierra. Si sigue abierta no se insiste: podría publicarse dos veces.
    fin = time.monotonic() + 15
    while hoja_abierta(tel, limpieza=True):
        if time.monotonic() >= fin:
            comprobar_bloqueo(tel)
            raise Bloqueado("la hoja de compartir no se cerró tras «Compartir ahora»; no se repetirá")
        time.sleep(.5)
    comprobar_bloqueo(tel)


def probar_hoja_compartir(tel, boton, propia):
    """Ronda reversible: comprueba la hoja de compartir y la cierra sin publicar."""
    abrir_hoja_compartir(tel, boton, propia)
    salir_de_la_hoja(tel)


def estado_inicial(tel, localizar, tipo, intentos=3):
    """Estado del me gusta antes de tocar nada (True/False).

    Si la imagen no deja decidirlo, se vuelve a leer al rato (en un reel el video sigue y los iconos quedan
    sobre otro fotograma); lo que se lea con seguridad en cualquier lectura vale. Si sigue dudoso, la pantalla
    se guarda en capturas\\casos_facebook y se lanza Dudoso: quien llama decide si sigue con lo siguiente.
    """
    ultimo = None
    for intento in range(intentos):
        controles = localizar()  # si la publicación ya no se identifica, NoEncontrado normal
        imagen = capturar(tel)
        try:
            return estado_me_gusta(imagen, controles["like"], tipo)
        except NoEncontrado as e:
            ultimo = e
        if intento < intentos - 1:
            tel.pausa(1.5)
    guardar_caso(tel, f"estado_dudoso_{tipo}", imagen=imagen)
    raise Dudoso(str(ultimo))


def interactuar(tel, p, fila, tipo, localizar, propia=""):
    """Me gusta y, si corresponde, compartir en lo que devuelve localizar().

    localizar(limpieza=False) lee la pantalla de nuevo y devuelve {"like", "compartir"} del reel o la
    publicación elegidos, o lanza NoEncontrado si ya no se identifican. Devuelve True si ya tenía el
    me gusta: entonces no se toca nada, tampoco Compartir, para no publicarlo otra vez.
    Si no se distingue si ya tenía el me gusta, lanza Dudoso sin haber tocado nada.
    """
    revertir = p.get("revertir_prueba", True)
    compartir = p.get("compartir", True)
    if estado_inicial(tel, localizar, tipo):
        return True
    puesto = False
    try:
        tel.revisar()
        controles = localizar()
        try:
            ya = estado_me_gusta(capturar(tel), controles["like"], tipo)
        except NoEncontrado as e:
            raise Dudoso(str(e)) from e  # aún no se tocó nada
        if ya:
            raise Bloqueado("el me gusta apareció antes del toque; revisar el teléfono")
        descripcion = controles["like"].descripcion
        puesto = True  # registrar antes de actuar, por si falla la confirmación
        tel.tocar(controles["like"])
        comprobar_bloqueo(tel)  # los avisos aparecen justo después del toque
        try:
            boton = esperar_estado(tel, localizar, tipo, True)
        except NoEncontrado as e:
            comprobar_bloqueo(tel)
            # Un toque sin confirmar no se repite ni se pasa a otra cuenta: puede ser un bloqueo.
            raise Bloqueado(f"{e}; se detiene este teléfono para no insistir (revisar si Facebook mostró un aviso)") from e
        fila["me gusta"] += 1
        cambio = f" (ahora dice «{boton.descripcion[:60]}»)" if boton.descripcion != descripcion else ""
        tel.log(f"{tipo}: me gusta confirmado{cambio}")
        tel.pausa(p["pausa_min"], p["pausa_max"])
        if compartir:
            controles = localizar()
            if controles["compartir"] is None:
                fila["notas"] += f"{tipo}: no se encontró el botón Compartir. "
            elif revertir:
                probar_hoja_compartir(tel, controles["compartir"], propia)
                fila["notas"] += f"{tipo}: hoja de compartir comprobada sin publicar. "
                tel.log(f"{tipo}: hoja de compartir comprobada y cerrada sin publicar")
            else:
                compartir_ahora(tel, controles["compartir"], propia)
                fila["compartidos"] += 1
                tel.log(f"{tipo}: compartido en tu feed")
            tel.pausa(p["pausa_min"], p["pausa_max"])
    finally:
        if revertir and puesto:
            revertir_me_gusta(tel, fila, tipo, localizar)
    return False


def revertir_me_gusta(tel, fila, tipo, localizar):
    # La limpieza no se cancela con Detener: solo retira el me gusta añadido aquí.
    try:
        if aviso_de_bloqueo(tel):
            raise NoEncontrado("Facebook muestra un aviso en pantalla; no se tocó nada")
        salir_de_la_hoja(tel)
        boton = localizar(limpieza=True)["like"]
        if estado_me_gusta(capturar(tel), boton, tipo):
            x, y = boton.centro
            tel.ctrl.adb.shell(tel.serie, f"input tap {x} {y}")
        esperar_estado(tel, localizar, tipo, False, limpieza=True)
    except Exception as e:
        fila["notas"] += f"REVERSIÓN PENDIENTE: me gusta: {e}. "
        raise Bloqueado("no se pudo confirmar la reversión; revisar este teléfono antes de continuar") from e
    fila["revertidos"] += 1
    tel.log(f"{tipo}: me gusta de prueba retirado y comprobado")


# --- Publicaciones del perfil ---

def posts_en_pantalla(es, alto, nombre):
    """Publicaciones con cabecera visible, de arriba abajo.

    Cada publicación va de su botón «Más opciones para la publicación de X» a su barra de Me gusta.
    Un botón Me gusta sin cabecera visible encima no se asigna a ninguna publicación.
    """
    tope, fondo = zona_superior(es, alto), fondo_util(es, alto)
    cabeceras = sorted((e for e in es if MAS_OPCIONES_POST.match(e.descripcion.strip())), key=lambda e: e["limites"][1])
    likes = sorted((e for e in es if e.get("tocable") and BOTON_ME_GUSTA.match(e.descripcion)),
                   key=lambda e: e["limites"][1])
    compartidos = [e for e in es if e.get("tocable") and COMPARTIR_POST.match(e.descripcion)]
    posts = []
    for i, cab in enumerate(cabeceras):
        arriba = cab["limites"][1]
        if arriba < tope - 2:
            continue  # tapada por la barra fija: su autor y si está fijada no se leen bien
        siguiente = cabeceras[i + 1]["limites"][1] if i + 1 < len(cabeceras) else float("inf")
        like = next((l for l in likes if arriba < l["limites"][1] < siguiente), None)
        fin = like["limites"][1] if like else min(siguiente, alto)
        borde_cabecera = cab["limites"][3] + alto * .02
        fila_cabecera = [e for e in es if arriba - 2 <= e.centro[1] <= borde_cabecera and de_facebook(e)]
        contenido = [e for e in es if borde_cabecera < e.centro[1] < fin and e is not cab and de_facebook(e)]
        m = MAS_OPCIONES_POST.match(cab.descripcion.strip())
        autor = (m.group("es") or m.group("en")).strip()
        # Identidad: pie y fotos; sin contadores ni etiquetas que cambian solas.
        partes = [e.descripcion.strip() for e in contenido if e.descripcion.strip()
                  and not DINAMICO.match(e.descripcion.strip()) and not CONTADOR.match(e.descripcion.strip())]
        alto_like = like["limites"][3] - like["limites"][1] if like else 0
        compartir = None
        if like is not None:
            compartir = next((s for s in compartidos if abs(s.centro[1] - like.centro[1]) < alto * .03), None)
        completa = (like is not None and like["limites"][1] >= tope and like["limites"][3] <= fondo
                    and alto_like >= alto * .035 and not tapado(like, es)
                    and (compartir is None or not tapado(compartir, es))
                    # 24-11-2026 (RFCN809KCBJ): uiautomator recorta la lista en y=1148 y el botón salía con 73x47
                    # en vez de 73x70. Entero mide al menos lo que el botón «Más opciones» (≈ 66).
                    and alto_like >= .85 * (cab["limites"][3] - cab["limites"][1]))
        # Huella corta para volver a encontrarla aunque no se vea entera: autor y el texto bajo la cabecera.
        pie = next((e.descripcion.strip() for e in sorted(contenido, key=lambda e: e["limites"][1])
                    if e.get("clase") == "ViewGroup" and len(e.descripcion.strip()) >= 15
                    and e["limites"][1] <= cab["limites"][3] + alto * .12
                    and not DINAMICO.match(e.descripcion.strip()) and not CONTADOR.match(e.descripcion.strip())
                    and not MEDIA_VIDEO.match(e.descripcion.strip())), None)
        # Para «Las más recientes» (24-11-2026): la fila de la cabecera (autor, «1 oct•Compartido con…») y lo
        # primero que hay debajo (la foto, el reel o el texto) reconocen la publicación mientras se baja.
        textos_cabecera = []
        for e in sorted(fila_cabecera, key=lambda e: (e["limites"][1], e["limites"][0])):
            t = (e.texto or e.descripcion).strip()
            if t and e is not cab and t not in textos_cabecera:
                textos_cabecera.append(t)
        media = next((e.descripcion.strip()[:120] for e in sorted(contenido, key=lambda e: e["limites"][1])
                      if e.descripcion.strip() and not DINAMICO.match(e.descripcion.strip())
                      and not CONTADOR.match(e.descripcion.strip())), None)
        cx1, cy1, cx2, cy2 = cab["limites"]
        posts.append({
            "arriba": arriba,
            # Textos de la fila de la cabecera de arriba abajo; si queda cortada por abajo faltan los últimos
            # (la fecha), por eso misma_publicacion compara solo la parte que se ve en las dos lecturas.
            "firma": tuple(re.sub(r"\d+", "#", _plano(t)) for t in textos_cabecera),
            "media": media,
            # Botón «Más opciones» casi cuadrado (67x66 y 70x66 en las pantallas guardadas; cortado, 70x24): la
            # cabecera no está cortada por abajo.
            "cabecera_entera": cx2 > cx1 and cy2 - cy1 >= .9 * (cx2 - cx1) and len(textos_cabecera) >= 2,
            # La huella completa solo vale con la publicación entera: con un trozo saldría otra.
            "clave": (hashlib.sha256("\n".join([_plano(autor)] + partes).encode()).hexdigest()
                      if completa and partes else None),
            "pie": hashlib.sha256(f"{_plano(autor)}\n{pie}".encode()).hexdigest() if pie else None,
            "autor": autor,
            "propia": _plano(autor) == _plano(nombre),
            "fijada": any(PUBLICACION_FIJADA.search(e.texto + " " + e.descripcion) for e in fila_cabecera),
            "video": any(MEDIA_VIDEO.match(e.descripcion.strip()) for e in contenido),
            "cabecera": cab,
            "like": like,
            "compartir": compartir,
            "completa": completa,
        })
    return posts


def leer_publicaciones(tel, segundos=6):
    """Lectura con la lista quieta: dos lecturas seguidas ven cabeceras y botones en el mismo sitio.

    Tras deslizar, la lista de Facebook sigue moviéndose por inercia un par de segundos.
    """
    return leer_estable(tel, lambda es: tuple((e.descripcion, tuple(e["limites"])) for e in es
                                              if MAS_OPCIONES_POST.match(e.descripcion.strip())
                                              or BOTON_ME_GUSTA.match(e.descripcion)), segundos)


def localizar_post(tel, nombre, clave, limpieza=False):
    es = leer(tel, limpieza)
    alto = capturar(tel).height
    posts = [x for x in posts_en_pantalla(es, alto, nombre) if x["clave"] == clave]
    if len(posts) != 1 or not posts[0]["completa"]:
        raise NoEncontrado("la publicación elegida ya no está identificada en pantalla; no se tocarán otros botones")
    return {"like": posts[0]["like"], "compartir": posts[0]["compartir"]}


def alinear_cabecera(tel, cabecera, imagen, es):
    """Sube la publicación hasta dejar su cabecera bajo la barra fija; False si ya está ahí.

    Se deja un margen de ~4 % de la pantalla: el deslizamiento sigue un poco por inercia y, sin
    margen, la cabecera acababa escondida bajo las pestañas pegadas arriba.
    """
    alto = imagen.height
    delta = cabecera["limites"][1] - (zona_superior(es, alto) + alto * .05)
    if delta < alto * .03:
        return False
    x, inicio = inicio_de_deslizamiento(es, imagen, (.8, .75, .85, .7, .65))
    fin = int(max(alto * .12, inicio - delta))
    # Lento para que apenas quede inercia; luego se espera a que la lista se pare.
    tel._shell(f"input swipe {x} {inicio} {x} {fin} {max(900, int((inicio - fin) / alto * 4000))}")
    tel.pausa(1.2)
    return True


def destapar_cabecera(tel, es, imagen):
    """Si una cabecera quedó justo bajo las pestañas fijas (por la inercia), baja la lista lo justo.

    La cabecera tapada sigue en la lista de elementos, así que se sabe cuánto falta.
    """
    alto = imagen.height
    tope = zona_superior(es, alto)
    tapadas = [e for e in es if MAS_OPCIONES_POST.match(e.descripcion.strip())
               and tope - alto * .15 <= e["limites"][1] < tope - 2]
    if not tapadas:
        return False
    delta = int(tope + alto * .05 - max(e["limites"][1] for e in tapadas))
    x, inicio = inicio_de_deslizamiento(es, imagen, (.45, .4, .5, .35, .55))
    tel._shell(f"input swipe {x} {inicio} {x} {inicio + delta} {max(900, int(delta / alto * 4000))}")
    tel.pausa(1.2)
    return True


def desplazar(tel, es, imagen, hacia="abajo", fraccion=.45):
    """Desplazamiento lento de una fracción de la pantalla por las publicaciones.

    Empieza siempre lejos de las barras de botones (ver inicio_de_deslizamiento).
    """
    alto = imagen.height
    if hacia == "abajo":
        x, inicio = inicio_de_deslizamiento(es, imagen, (.8, .75, .85, .7, .65))
        fin = int(max(alto * .1, inicio - alto * fraccion))
    else:
        x, inicio = inicio_de_deslizamiento(es, imagen, (.35, .3, .4, .25, .45))
        fin = int(min(alto * .9, inicio + alto * fraccion))
    tel._shell(f"input swipe {x} {inicio} {x} {fin} 900")
    tel.pausa(.8)


def resultado_feed(p, ya_estaba):
    return "ya estaba" if ya_estaba else ("probado y revertido" if p.get("revertir_prueba", True) else "hecho")


def primera_publicacion(tel, p, fila, nombre, propia, limite=16):
    alineada, pie_alineada = False, None  # si ya se subió la publicación para verla entera, y su huella corta
    recuperada = False
    for _ in range(limite):
        tel.revisar()
        es = leer_publicaciones(tel)
        imagen = capturar(tel)
        objetivo = next((x for x in posts_en_pantalla(es, imagen.height, nombre) if x["propia"] and not x["fijada"]), None)
        if objetivo is None:
            if alineada:
                # La inercia pudo esconder su cabecera bajo las pestañas: se baja la lista lo justo, una vez.
                if not recuperada and destapar_cabecera(tel, es, imagen):
                    recuperada = True
                    continue
                raise NoEncontrado("la primera publicación se perdió al subirla; no se tocará otra")
            desplazar(tel, es, imagen)
            continue
        if pie_alineada is not None and objetivo["pie"] != pie_alineada:
            raise NoEncontrado("tras subir la primera publicación aparece otra; no se tocará a ciegas")
        if objetivo["video"]:
            fila["feed"] = "saltado (reel o video)"
            return
        if not objetivo["completa"]:
            if not alineada and alinear_cabecera(tel, objetivo["cabecera"], imagen, es):
                alineada, pie_alineada = True, objetivo["pie"]
                continue
            raise NoEncontrado("la primera publicación no cabe entera en la pantalla; no se tocará a ciegas")
        if objetivo["clave"] is None:
            raise NoEncontrado("la primera publicación no tiene contenido identificable; no se tocará")
        clave = objetivo["clave"]
        ya_estaba = interactuar(tel, p, fila, "feed",
                                lambda limpieza=False: localizar_post(tel, nombre, clave, limpieza), propia)
        fila["feed"] = resultado_feed(p, ya_estaba)
        return
    raise NoEncontrado("no se encontró una publicación del perfil en los primeros desplazamientos")


def recorrer_posts(tel, p, fila, nombre, propia):
    cantidad = int(p.get("posts_a_ver", 5))
    limite = 3 * cantidad + 6
    vistos, elegibles, alineadas = {}, {}, set()
    anterior, quieto = None, 0
    fila["posts vistos"] = 0
    # Primero se recorre; elegir entre lo realmente encontrado evita escoger una posición inexistente.
    for paso in range(limite + 1):
        tel.revisar()
        es = leer_publicaciones(tel)
        imagen = capturar(tel)
        huella = tuple((e.descripcion, tuple(e["limites"])) for e in es
                       if MAS_OPCIONES_POST.match(e.descripcion.strip()) or BOTON_ME_GUSTA.match(e.descripcion))
        quieto = quieto + 1 if huella == anterior else 0
        anterior = huella
        alinear = None
        for post in posts_en_pantalla(es, imagen.height, nombre):
            marca = post["pie"] or post["clave"]  # la misma publicación, se vea entera o no
            if not post["propia"] or post["fijada"] or marca is None or marca in vistos:
                continue
            if not post["completa"] and not post["video"] and marca not in alineadas:
                alinear = alinear or post  # aún no se ve entera: primero se sube
                continue
            vistos[marca] = len(vistos) + 1
            fila["posts vistos"] = len(vistos)
            if (not post["video"] and post["completa"] and post["clave"]
                    and (post["compartir"] is not None or not p.get("compartir", True))):
                elegibles[marca] = (post["pie"], post["clave"])
            tel.log(f"Publicación {len(vistos)}/{cantidad}: lectura sin interacciones")
            tel.pausa(p["pausa_min"], p["pausa_max"])
            if len(vistos) >= cantidad:
                break
        if len(vistos) >= cantidad or paso == limite or quieto >= 2:
            break
        if alinear is not None:
            alineadas.add(alinear["pie"] or alinear["clave"])
            if alinear_cabecera(tel, alinear["cabecera"], imagen, es):
                continue
        desplazar(tel, es, imagen)
    if not elegibles:
        pedidos = "me gusta y compartir" if p.get("compartir", True) else "me gusta"
        raise NoEncontrado(f"no se identificaron publicaciones del perfil (sin video) con {pedidos}; no se interactuó")
    if len(vistos) < cantidad:
        fila["notas"] += f"se identificaron {len(vistos)} de {cantidad} publicaciones dentro del límite de desplazamientos. "
    marca = random.choice(sorted(elegibles))
    pie, clave = elegibles[marca]
    fila["post elegido"] = vistos[marca]
    tel.log(f"Elegida al azar la publicación {vistos[marca]} entre {len(elegibles)} elegibles")
    # Volver a localizarla con una lectura nueva, nunca con coordenadas guardadas. Se sube a pasos
    # cortos para que quede entera en alguna lectura; si asoma solo su texto, se alinea una vez.
    limite_vuelta = 4 * limite + 6
    alineada = False
    for paso in range(limite_vuelta + 1):
        tel.revisar()
        es, imagen = leer_publicaciones(tel), capturar(tel)
        posts = posts_en_pantalla(es, imagen.height, nombre)
        if any(x["clave"] == clave for x in posts):
            ya_estaba = interactuar(tel, p, fila, "feed",
                                    lambda limpieza=False: localizar_post(tel, nombre, clave, limpieza), propia)
            fila["feed"] = resultado_feed(p, ya_estaba)
            return
        parecida = next((x for x in posts if pie and x["pie"] == pie), None)
        if parecida is not None:
            if not alineada and alinear_cabecera(tel, parecida["cabecera"], imagen, es):
                alineada = True
                continue
            if parecida["completa"]:
                raise NoEncontrado("la publicación elegida cambió desde que se vio; no se interactuó")
        if paso < limite_vuelta:
            desplazar(tel, es, imagen, "arriba", .3)
    raise NoEncontrado("no se pudo volver a identificar la publicación elegida; no se interactuó con otra")


# --- Feed: «Las más recientes (me gusta a cada una)» (24-11-2026) ---
# Igual que en Instagram: la ronda baja por la pestaña Todo del perfil de publicación en publicación. Cada una
# se deja con su cabecera justo bajo las pestañas pegadas arriba (o al menos con su botón Me gusta entero a la
# vista), se da el me gusta con las comprobaciones de siempre y se sube hasta la siguiente. Ningún deslizamiento
# empieza sobre una barra de botones (pulsar y arrastrar sobre Me gusta abre las reacciones).

def zona_feed(es, alto):
    """(arriba, abajo) de la parte visible del feed: bajo la barra y las pestañas pegadas, sobre Android."""
    return zona_superior(es, alto), fondo_util(es, alto)


def publicaciones_feed(es, alto, nombre):
    """Publicaciones con la cabecera entera a la vista, de arriba abajo (ver posts_en_pantalla)."""
    return [q for q in posts_en_pantalla(es, alto, nombre) if q["cabecera_entera"]]


def misma_firma(a, b):
    """Las dos filas de cabecera coinciden en lo que se ve en ambas (al menos foto y nombre del autor)."""
    n = min(len(a), len(b))
    return n >= 2 and tuple(a[:n]) == tuple(b[:n])


def misma_publicacion(a, b):
    """Misma fila de cabecera (los números, como «5 h» o «3 d», pueden avanzar) y lo mismo debajo si se ve."""
    return misma_firma(a["firma"], b["firma"]) and (not a["media"] or not b["media"] or a["media"] == b["media"])


def la_mas_cercana(posts, objetivo, y, distancia):
    """La publicación igual a `objetivo` más cerca de la altura `y` (a no más de `distancia`)."""
    cerca = sorted((abs(q["arriba"] - y), i) for i, q in enumerate(posts)
                   if misma_publicacion(q, objetivo) and abs(q["arriba"] - y) <= distancia)
    return posts[cerca[0][1]] if cerca else None


def _sobre_boton(es, x, y, ancho, alto):
    """True si (x, y) cae sobre un botón o un icono pequeño. Las superficies grandes (foto, video, la fila
    entera de una cabecera) no cuentan: el gesto empieza moviéndose y nunca es más corto que DESLIZAR_MINIMO."""
    for e in es:
        x1, y1, x2, y2 = e["limites"]
        if not (x1 <= x <= x2 and y1 <= y <= y2) or not de_facebook(e):
            continue
        if x2 - x1 >= ancho * .6:
            continue  # imagen, video, texto o fila de lado a lado
        if e.get("tocable") or e.get("clase") in ("Button", "ImageView"):
            return True
    return False


def desplazar_feed(tel, es, imagen, delta):
    """Sube el feed unos `delta` píxeles (negativo: lo baja) con un deslizamiento lento.

    Nunca empieza en la franja de una barra de botones (Me gusta, Comentar, Compartir…) ni sobre un botón,
    ni es tan corto que Android lo tome por un toque. Recorre como mucho lo que cabe en la zona visible;
    devuelve lo que pidió mover (0 si no hizo nada).
    """
    alto, ancho = imagen.height, imagen.width
    arriba, abajo = zona_feed(es, alto)
    margen = int(alto * .04)
    peligrosos = [e for e in es if BOTON_ME_GUSTA.match(e.descripcion) or COMPARTIR_POST.match(e.descripcion)
                  or COMPARTIR_REEL.match(e.descripcion.strip()) or BOTON_DE_BARRA.match(e.descripcion.strip())]
    franja = alto * .02
    filas = (.85, .8, .75, .7, .65, .6) if delta > 0 else (.3, .35, .4, .45, .5)
    for fy in filas:
        y = int(alto * fy)
        if not arriba + margen <= y <= abajo - margen:
            continue
        if any(e["limites"][1] - franja <= y <= e["limites"][3] + franja for e in peligrosos):
            continue
        for fx in (.5, .62, .38, .75):
            x = int(ancho * fx)
            if _sobre_boton(es, x, y, ancho, alto):
                continue
            fin = int(max(arriba + margen, min(abajo - margen, y - delta)))
            if abs(y - fin) < alto * DESLIZAR_MINIMO:
                return 0  # tan corto, Android podría tomarlo por un toque sobre la publicación
            # Despacio para que la lista no siga por inercia y deje atrás una publicación.
            ms = int(min(3000, max(1200, abs(y - fin) * 2.5)))
            tel._shell(f"input swipe {x} {y} {x} {fin} {ms}")
            tel.pausa(1)
            return y - fin
    guardar_caso(tel, "feed_sin_sitio_para_deslizar", es, imagen)
    raise NoEncontrado("no hay un sitio libre de botones para deslizar el feed; no se tocará nada")


def primera_del_feed(tel, nombre, limite=12):
    """Baja desde arriba del perfil (foto, datos, destacados…) hasta la primera publicación y la deja arriba."""
    anterior = None
    for _ in range(limite):
        tel.revisar()
        es = leer_publicaciones(tel)
        imagen = capturar(tel)
        posts = publicaciones_feed(es, imagen.height, nombre)
        if posts:
            return poner_arriba(tel, nombre, posts[0], lectura=(es, imagen))
        huella = [(e.descripcion, e.texto, tuple(e["limites"])) for e in es]
        if huella == anterior:
            break  # la lista ya no se mueve
        anterior = huella
        arriba, abajo = zona_feed(es, imagen.height)
        if desplazar_feed(tel, es, imagen, int((abajo - arriba) * .6)) == 0:
            break
    guardar_caso(tel, "feed_sin_publicaciones")
    raise NoEncontrado("no apareció ninguna publicación en la pestaña de publicaciones del perfil")


def poner_arriba(tel, nombre, objetivo, intentos=6, lectura=None):
    """Deja la publicación `objetivo` con su cabecera justo bajo las pestañas pegadas (o al menos con su botón
    Me gusta entero a la vista) y la devuelve leída ahí.

    Se reconoce por su cabecera y lo que tiene debajo y, si hubiera dos iguales a la vista, por la altura a la
    que debía quedar. Si la lista corrió de más y la tapó, se baja un poco a buscarla.
    `lectura` = (elementos, captura) de la pantalla que se acaba de leer, sin moverla desde entonces: ahorra
    volver a leerla (cada lectura de Facebook tarda varios segundos).
    """
    y = objetivo["arriba"]
    movido = 0
    for intento in range(intentos):
        if intento == 0 and lectura is not None:
            es, imagen = lectura
        else:
            es = leer_publicaciones(tel)
            imagen = capturar(tel)
        alto = imagen.height
        arriba, abajo = zona_feed(es, alto)
        q = la_mas_cercana(publicaciones_feed(es, alto, nombre), objetivo, y, alto * .3)
        if q is None:
            if movido > 0 and intento < intentos - 1:
                tel.log("El feed corrió de más y tapó la publicación siguiente; se baja un poco para buscarla")
                movido = desplazar_feed(tel, es, imagen, -int((abajo - arriba) * .25))
                y -= movido * INERCIA_FEED
                continue
            raise NoEncontrado("no se volvió a ver la publicación siguiente del feed; no se tocará otra")
        # Se apunta un 4 % por debajo de las pestañas pegadas: una cabecera que pasa bajo ellas ya no se lee
        # (como en alinear_cabecera, que deja un 5 %), y los gestos cortos se desvían unos píxeles.
        delta = q["arriba"] - (arriba + int(alto * .04))
        # Con la cabecera ya casi arriba no se afina más (cada gesto cuesta varias lecturas): si aun así no se ve
        # su Me gusta, la publicación es más alta que la pantalla y bajar_hasta_el_corazon sube lo que falte.
        if q["completa"] or abs(delta) <= alto * DESLIZAR_MINIMO or intento == intentos - 1:
            return q
        # Tramos largos al 75 % y se ajusta en la vuelta siguiente: así la cabecera no pasa bajo las pestañas.
        # En los cortos Android se come unos píxeles al empezar: se piden unos de más.
        pedir = int(delta * .75) if delta >= alto * .1 else delta + int(alto * .008)
        if 0 < pedir < alto * DESLIZAR_MINIMO:
            # Falta muy poco: un gesto tan corto podría ser un toque. Primero se baja un poco la lista y en la
            # vuelta siguiente se sube lo que falte, ya con un gesto largo.
            pedir = -int(alto * DESLIZAR_MINIMO * 1.5)
        movido = desplazar_feed(tel, es, imagen, pedir)
        objetivo, y = q, q["arriba"] - movido * INERCIA_FEED
    raise NoEncontrado("no se pudo colocar la publicación del feed")  # no se llega aquí


def like_entero(e, arriba, abajo, alto):
    # Entero mide ≈ 5,5 % del alto (70 de 1280); recortado por abajo salió con 47 (3,7 %).
    x1, y1, x2, y2 = e["limites"]
    return arriba <= y1 and y2 <= abajo and x2 > x1 and y2 - y1 >= alto * .045


def bajar_hasta_el_corazon(tel, nombre, actual, pasos=6):
    """Publicación más alta que la zona visible: con su cabecera ya comprobada, se sube la lista de poco en poco
    hasta que asome su botón Me gusta entero.

    Lo que queda por encima de la primera cabecera siguiente es de esta publicación (la anterior ya salió por
    arriba y la siguiente empieza en su cabecera), así que el primer Me gusta que aparece ahí es el suyo.
    Devuelve (objetivo para localizar_en_feed o None si no aparece, altura estimada de su cabecera).
    """
    y = actual["arriba"]
    for _ in range(pasos):
        es = leer_publicaciones(tel)
        imagen = capturar(tel)
        alto = imagen.height
        arriba, abajo = zona_feed(es, alto)
        tope = min([e["limites"][1] for e in es if MAS_OPCIONES_POST.match(e.descripcion.strip())
                    and e["limites"][1] > y + alto * .05] or [abajo])
        likes = [e for e in es if e.get("tocable") and BOTON_ME_GUSTA.match(e.descripcion)
                 and e["limites"][1] > y and e.centro[1] < tope]
        enteros = [e for e in likes if like_entero(e, arriba, min(tope, abajo), alto) and not tapado(e, es)]
        if len(enteros) == 1 and len(likes) == 1:
            return {"sin_cabecera": True, "like": list(enteros[0]["limites"]), "firma": actual["firma"],
                    "media": actual["media"], "arriba": y}, y
        if len(likes) > 1:
            return None, y
        movido = desplazar_feed(tel, es, imagen, int((abajo - arriba) * .2))
        if movido == 0:
            return None, y
        y -= movido * INERCIA_FEED
    return None, y


def localizar_en_feed(tel, nombre, objetivo, limpieza=False):
    """{"like", "compartir"} de la publicación elegida con una lectura nueva; NoEncontrado si ya no se identifica.

    Mientras se le da me gusta el feed no se mueve: la misma cabecera, a la misma altura. Si la cabecera ya
    salió por arriba (publicación alta), su botón es el único Me gusta entre las pestañas y la cabecera
    siguiente, donde estaba (al poner el me gusta puede aparecer encima la fila de contadores).
    """
    es = leer(tel, limpieza)
    alto = capturar(tel).height
    arriba, abajo = zona_feed(es, alto)
    if objetivo.get("sin_cabecera"):
        x1, y1, _, _ = objetivo["like"]
        likes = [e for e in es if e.get("tocable") and BOTON_ME_GUSTA.match(e.descripcion)
                 and abs(e["limites"][0] - x1) <= alto * .03 and abs(e["limites"][1] - y1) <= alto * .06]
        if len(likes) != 1 or not like_entero(likes[0], arriba, abajo, alto) or tapado(likes[0], es):
            raise NoEncontrado("la publicación del feed ya no está identificada en pantalla; no se tocarán otros botones")
        # Si encima del botón asoma alguna cabecera, la más cercana tiene que ser la de esta publicación.
        encima = [q for q in posts_en_pantalla(es, alto, nombre) if q["arriba"] < likes[0]["limites"][1]]
        if encima and not misma_firma(max(encima, key=lambda q: q["arriba"])["firma"], objetivo["firma"]):
            raise NoEncontrado("la publicación del feed ya no está identificada en pantalla; no se tocarán otros botones")
        return {"like": likes[0], "compartir": None}
    encontrados = [q for q in publicaciones_feed(es, alto, nombre)
                   if misma_publicacion(q, objetivo) and abs(q["arriba"] - objetivo["arriba"]) <= alto * .05
                   and q["propia"] and q["completa"]]
    if len(encontrados) != 1:
        raise NoEncontrado("la publicación del feed ya no está identificada en pantalla; no se tocarán otros botones")
    return {"like": encontrados[0]["like"], "compartir": encontrados[0]["compartir"]}


def misma_zona(antes, despues, arriba, abajo):
    """True si la parte visible del feed se ve prácticamente igual en las dos capturas."""
    from PIL import ImageChops, ImageStat
    if antes.size != despues.size:
        return False
    caja = (0, int(arriba), antes.width, int(abajo))
    a, b = (img.crop(caja).convert("L").resize((48, 96)) for img in (antes, despues))
    return ImageStat.Stat(ImageChops.difference(a, b)).mean[0] < 3


def siguiente_publicacion(tel, nombre, actual, intentos=6):
    """Sube el feed hasta la publicación que va justo después de `actual`. None si ya no hay más.

    La siguiente es la primera cabecera por debajo de donde está (o estaría, si ya salió por arriba) la actual:
    así no se salta ninguna aunque dos publicaciones tengan la misma cabecera.
    """
    y, movido = actual["arriba"], 0
    for _ in range(intentos):
        es = leer_publicaciones(tel)
        imagen = capturar(tel)
        alto = imagen.height
        arriba, abajo = zona_feed(es, alto)
        posts = publicaciones_feed(es, alto, nombre)
        if movido:
            # Se vuelve a situar la actual donde está de verdad: al final del feed la lista se mueve menos de lo
            # pedido (o nada) y, con la altura supuesta, la actual parecería la siguiente.
            previa = y + movido * INERCIA_FEED
            sigue = [q for q in posts if misma_publicacion(q, actual)
                     and previa - movido * 1.6 - alto * .05 <= q["arriba"] <= previa + alto * .02]
            if sigue:
                y = min(sigue, key=lambda q: abs(q["arriba"] - y))["arriba"]
        siguientes = [q for q in posts if q["arriba"] > y + alto * .1]
        if siguientes:
            q = siguientes[0]
            if q["fijada"] or not q["propia"]:
                return q  # no se le da me gusta: basta con saber dónde está para buscar la siguiente
            return poner_arriba(tel, nombre, q, lectura=(es, imagen))
        antes = [(e.descripcion, e.texto, tuple(e["limites"])) for e in es]
        # La siguiente aún no asoma (publicación alta o final del feed): se sube media zona visible.
        movido = desplazar_feed(tel, es, imagen, int((abajo - arriba) * .5))
        y -= movido * INERCIA_FEED
        if movido == 0:
            return None
        # La lista ya no se mueve (final del feed) si no cambian ni los elementos ni la imagen.
        if ([(e.descripcion, e.texto, tuple(e["limites"])) for e in leer_publicaciones(tel)] == antes
                and misma_zona(imagen, capturar(tel), arriba, abajo)):
            return None
    return None


def feed_recientes(tel, p, fila, nombre, propia):
    """Me gusta a cada una de las `posts_a_ver` publicaciones más recientes del perfil (fotos, videos, reels,
    textos y lo que comparte).

    Solo me gusta: compartir cada una llenaría el perfil que hace la ronda. Lo que no se pueda leer con
    seguridad no se toca: se anota y se sigue con la siguiente (tres seguidas, se para). La fijada y las que
    escriben otras personas en el perfil (cumpleaños, «X ▶ perfil») se saltan sin contarlas.
    """
    cantidad = int(p.get("posts_a_ver", 5))
    p_feed = {**p, "compartir": False}
    me_gusta_antes = fila["me gusta"]
    revisadas = ya = ajenas = seguidas = vistas = 0
    limite = 3 * cantidad + 15  # publicaciones (de cualquiera) que se miran como mucho
    saltadas = []
    fin_del_feed = False
    fila["posts vistos"] = 0
    try:
        actual = primera_del_feed(tel, nombre)
        while True:
            tel.revisar()
            vistas += 1
            if actual["fijada"]:
                tel.log("Feed: publicación fijada; no es de las más recientes y no se cuenta")
            elif not actual["propia"]:
                ajenas += 1
                tel.log(f"Feed: publicación de otra persona ({actual['autor']}); no se cuenta ni se toca")
            else:
                revisadas += 1
                fila["posts vistos"] = revisadas
                tel.progreso(f"Feed · publicación {revisadas}/{cantidad}")
                objetivo = actual
                if not actual["completa"]:
                    objetivo, y = bajar_hasta_el_corazon(tel, nombre, actual)
                    actual = {**actual, "arriba": y}  # para buscar la siguiente desde donde quedó
                if objetivo is None:
                    saltadas.append(f"{revisadas} (su botón Me gusta no cabe entero en la pantalla)")
                else:
                    try:
                        ya_estaba = interactuar(tel, p_feed, fila, "feed",
                                                lambda limpieza=False, o=objetivo: localizar_en_feed(tel, nombre, o, limpieza),
                                                propia)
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
                        tel.log(f"Feed: publicación {revisadas}/{cantidad}: "
                                f"{'ya tenía me gusta' if ya_estaba else 'me gusta confirmado'}")
                if revisadas >= cantidad:
                    break
                tel.pausa(p["pausa_min"], p["pausa_max"])
            if vistas >= limite:
                fila["notas"] += f"el feed se dejó tras mirar {vistas} publicaciones (límite de desplazamientos). "
                break
            siguiente = siguiente_publicacion(tel, nombre, actual)
            if siguiente is None:
                fin_del_feed = True
                break
            actual = siguiente
    finally:
        nuevos = fila["me gusta"] - me_gusta_antes
        de_prueba = "de prueba (revertidos)" if p.get("revertir_prueba", True) else "nuevos"
        fila["feed"] = (f"{revisadas} de {cantidad} revisadas: {nuevos} me gusta {de_prueba}, {ya} ya lo tenían"
                        + (f", {len(saltadas)} sin tocar" if saltadas else ""))
        if saltadas:
            fila["notas"] += "feed sin tocar: publicación " + "; ".join(saltadas) + ". "
    if fin_del_feed and revisadas < cantidad:
        fila["notas"] += f"el perfil solo mostró {revisadas} publicaciones propias. "
    fila["feed completo"] = True  # para que un reintento por los reels no lo repita


def ronda_feed(tel, p, fila, nombre, propia):
    abrir_pestana(tel, "primera")
    if p.get("seleccion_posts", FEED_RECIENTES) == "Recorrer y elegir al azar":
        return recorrer_posts(tel, p, fila, nombre, propia)
    # «Las más recientes» y la antigua «Primera publicación»: me gusta a las posts_a_ver más recientes.
    # primera_publicacion() queda en el archivo, pero ya no se usa.
    return feed_recientes(tel, p, fila, nombre, propia)


# --- Ronda ---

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
    for clave in ("compartir", "incluir_feed", "ver_reel_completo", "bloquear_vertical"):
        if not isinstance(p.get(clave, PARAMETROS[clave]), bool):
            raise ValueError(f"{clave.replace('_', ' ')} debe ser una casilla sí/no")
    for key, opciones in OPCIONES.items():
        if p.get(key, PARAMETROS[key]) not in opciones + OPCIONES_ANTIGUAS.get(key, ()):
            raise ValueError(f"elige una opción válida para {key.replace('_', ' ')}")
    n = p.get("posts_a_ver", 5)
    if isinstance(n, bool) or not re.fullmatch(r"[0-9]+", str(n)) or not 1 <= int(n) <= 30:
        raise ValueError("posts a ver debe ser un entero entre 1 y 30")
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
    filas = []
    rotacion = None
    tel.cerrar_app(PAQUETE)
    try:
        if p.get("bloquear_vertical", True):
            rotacion = fijar_vertical(tel)
        tel.abrir_app(PAQUETE)
        try:
            esperar_inicio(tel)
        except NoEncontrado:
            comprobar_bloqueo(tel)  # un aviso al abrir Facebook detiene el teléfono sin reintentos
            raise
        if propia:
            verificar_cuenta_activa(tel, propia)
        if varios_telefonos(tel):
            # 4-12-2026 (punto 8b): una cuenta abierta en dos teléfonos hace la ronda una sola vez.
            abierta = propia or cuenta_para_ronda(tel)
            otro = otro_telefono_con_la_cuenta(tel, _plano(abierta) if abierta else None)
            if otro:
                tel.log(f"{abierta} también está en {otro}: la ronda se hace desde allí")
                return [{"cuenta": cuenta, "perfil": "", "estado": "correcto", "reels revisados": 0,
                         "reels completos": 0, "me gusta": 0, "compartidos": 0, "revertidos": 0, "feed": "",
                         "notas": f"La cuenta abierta ({abierta}) también está en {otro}: la ronda se hace desde allí. "}
                        for cuenta in cuentas]
            if not abierta:
                tel.log("No se pudo leer qué cuenta tiene abierta Facebook; la ronda sigue sin mirar si está repetida")
        bloqueado = False
        for cuenta in cuentas:
            fila = {"cuenta": cuenta, "perfil": "", "estado": "correcto", "reels revisados": 0, "reels completos": 0,
                    "me gusta": 0, "compartidos": 0, "revertidos": 0, "feed": "", "notas": ""}
            filas.append(fila)
            feed = p.get("incluir_feed", True)
            try:
                try:
                    nombre = abrir_perfil(tel, cuenta)
                    fila["perfil"] = nombre
                    tel.log(f"{cuenta}: perfil de {nombre}")
                    fallo_reels = None
                    if cantidad:
                        try:
                            ronda_reels(tel, p, fila, nombre, propia)
                        except NoEncontrado as e:
                            # Como en Instagram (24-11-2026): un fallo de los reels (sin aviso de Facebook) ya no
                            # impide el feed. Se vuelve a abrir el perfil y se sigue; la cuenta queda en error
                            # por los reels y el reintento solo los repite.
                            comprobar_bloqueo(tel)
                            if not feed or cuenta in p.get("feed_hecho", ()):
                                raise
                            fallo_reels = e
                            tel.log(f"{cuenta}: reels: {e}; se sigue con las publicaciones")
                            nombre = abrir_perfil(tel, cuenta)
                    if feed and cuenta in p.get("feed_hecho", ()):
                        fila["feed"] = "ya hecho en el intento anterior"
                    elif feed:
                        ronda_feed(tel, p, fila, nombre, propia)
                    if fallo_reels is not None:
                        raise fallo_reels
                except NoEncontrado:
                    comprobar_bloqueo(tel)  # si lo que falló es un aviso de Facebook, se para aquí
                    raise
            except Bloqueado as e:
                fila["estado"] = "bloqueado"
                fila["notas"] += str(e) + ". "
                tel.log(str(e))
                bloqueado = True
                break
            except NoEncontrado as e:
                fila["estado"] = "error"
                fila["notas"] += f"no se pudo seguir: {e}. "
                tel.log(f"{cuenta}: {e}")
            tel.log(f"{cuenta}: {fila['reels revisados']} reels, {fila['me gusta']} me gusta, "
                    f"{fila['compartidos']} compartidos, {fila['revertidos']} reversiones comprobadas")
        if not bloqueado:  # con un aviso en pantalla no se toca nada: la captura del error lo muestra
            salir_del_perfil(tel)
    finally:
        if rotacion is not None:
            restaurar_rotacion(tel, rotacion)
    return filas
