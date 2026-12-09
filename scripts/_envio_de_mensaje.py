"""Motor de «Envío de mensaje»: las cuentas de la granja se envían en círculo la publicación N de un perfil.

El prefijo _ evita que aparezca como otro script en la interfaz; la entrada es envio_de_mensaje.py.

Cómo funciona (decidido con el usuario el 25/26-11-2026):
- Todos los teléfonos corren «a la vez». Cada uno lee qué cuenta tiene abierta (no se fía de perfiles.csv)
  y la apunta en un registro compartido de la ejecución.
- Con todas las cuentas apuntadas se forma un círculo (orden alfabético): cada cuenta envía la publicación
  a la siguiente y la recibe de la anterior. Una cuenta abierta en dos teléfonos cuenta una sola vez: la
  maneja el teléfono de serie más baja y el otro no hace nada.
- Instagram: Compartir → buscar el usuario → marcar su casilla → Enviar. Al final cada teléfono mira su
  lista de Mensajes (sin abrir chats) y busca la fila «…, Sent a reel by <perfil> ·, 6m» llegada después
  de que enviara la cuenta anterior (ver recibidas_ig; probado de verdad el 26-11-2026).
- Facebook: Compartir → «Messenger» → buscar el nombre → marcar → Enviar. Los chats de Facebook piden un PIN
  que crea el usuario; hasta ver esa pantalla con PIN, la llegada no se comprueba («sin revisar»).
- Solo se envía la publicación, sin texto. Nunca se repite un envío: si no se confirma tras tocar Enviar,
  queda «dudoso» y el reintento no lo vuelve a enviar.
- Pantallas vistas el 26-11-2026 (solo navegación) en .preparacion-pruebas/envio_de_mensaje.
"""
import re
import threading
import time
import unicodedata
from pathlib import Path

from core.motor import Detenido, NoEncontrado, NoReintentable, Script

_ig = Script(str(Path(__file__).with_name("_ronda_instagram.py"))).modulo
_fb = Script(str(Path(__file__).with_name("_ronda_facebook.py"))).modulo

NOMBRE = "Envío de mensaje"
DESCRIPCION = ("Las cuentas de los teléfonos se envían por mensaje, en círculo, la publicación que elijas de un "
               "perfil (Instagram o Facebook): cada una la envía a la siguiente y la recibe de la anterior.")
REDES = ("Instagram", "Facebook")
PARAMETROS = {
    "red": "Instagram",
    "perfil": "loginproject",
    "numero_post": 1,
    "revisar_recibido": True,
    "espera_minutos": 20,
}
OPCIONES = {"red": REDES}
AYUDA_PARAMETROS = {
    "red": "Desde qué app se envía. Ejecuta siempre en modo «a la vez»: los teléfonos se esperan entre sí.",
    "perfil": ("Instagram: el usuario del perfil (o su enlace). Facebook: el usuario o el enlace del perfil o de "
               "la página."),
    "numero_post": "1 = la publicación más reciente del perfil (las fijadas no cuentan), 2 = la anterior…",
    "revisar_recibido": ("Al final cada teléfono abre el chat con la cuenta anterior y comprueba que le llegó. "
                         "En Facebook todavía no se comprueba (los chats piden un PIN)."),
    "espera_minutos": "Lo máximo que un teléfono espera a los demás en cada paso compartido.",
}
# 3-12-2026 (auditoría 13): solo cómo se ven en la pestaña Scripts; las claves y los valores no cambian.
ETIQUETAS = {
    "red": "Red",
    "perfil": "Perfil de la publicación",
    "numero_post": "Publicación nº",
    "revisar_recibido": "Comprobar que llegó",
    "espera_minutos": "Espera máxima (min)",
}
SECCIONES = [
    ("Qué se envía", ["red", "perfil", "numero_post"]),
    ("Comprobación", ["revisar_recibido", "espera_minutos"]),
]
PAQUETE = ""  # depende de la red; se comprueba al empezar (ver app_instalada)
PAQUETES = {"Instagram": _ig.PAQUETE, "Facebook": _fb.PAQUETE}
FUERA = "(fuera del círculo)"

USUARIO_IG = re.compile(r"[a-z0-9._]{1,30}")
AHORA_NO = re.compile(r"^(?:Not now|Ahora no)$", re.IGNORECASE)
ENVIAR = re.compile(r"^(?:Send|Enviar)$", re.IGNORECASE)
ENVIADO = re.compile(r"^(?:Sent|Enviad[oa])$", re.IGNORECASE)
SOLICITUDES = re.compile(r"^(?:Requests|Solicitudes)(?: \(\d+\))?$", re.IGNORECASE)  # «Requests (1)» si hay
SIN_LEER = re.compile(r"^(?:unread|no leid[oa]s?|sin leer)$")  # comparado sin tildes (ver _plano)
CERRAR = re.compile(r"^(?:Close|Cerrar)$", re.IGNORECASE)
BOTONES_AVISO = ("primary_button", "negative_button", "igds_headline_primary_action_button",
                 "igds_headline_secondary_action_text_button")
SPAM = re.compile(r"^(?:Spam|Correo no deseado|No deseados?)$", re.IGNORECASE)
POG_MARCADO = re.compile(r"^(?P<nombre>.+?)(?: Verified| Verificad[oa])? (?:Chat selected|Chat seleccionado)$",
                         re.IGNORECASE)
# Hora relativa al final de una fila de Mensajes, sin tildes y en minúsculas (ver _plano): «6m», «11w», «now»…
TIEMPO_FILA = re.compile(r"^(?:(?P<n>\d+)\s*(?P<u>seg|sec|sem|min|s|m|h|d|w|y|a)\b\.?(?: ago)?"
                         r"|(?P<ahora>now|just now|ahora|justo ahora))$")
MINUTOS_POR = {"s": 0, "seg": 0, "sec": 0, "m": 1, "min": 1, "h": 60, "d": 1440, "w": 10080, "sem": 10080,
               "y": 525600, "a": 525600}
TITULO_SELECTOR_FB = re.compile(r"^(?:Enviar a|Send to)$", re.IGNORECASE)
BUSCAR = re.compile(r"^(?:Buscar|Search)$", re.IGNORECASE)
CASILLA_VACIA = re.compile(r"desmarcad|unchecked|not checked|sin marcar", re.IGNORECASE)
PIN_FB = re.compile(r"crea un pin|create a pin|ingresa tu pin|introduce tu pin|enter your pin|restaura tus chats"
                    r"|restore your chats")


class EnvioDudoso(NoReintentable):
    """Se tocó Enviar y no se pudo confirmar: nunca se repite."""


class PinFacebook(NoReintentable):
    """Facebook pide el PIN de los chats: lo crea el usuario en el teléfono."""


class DestinoNoDisponible(NoReintentable):
    """La búsqueda de la hoja de compartir carga resultados, pero la cuenta de destino no está entre ellos.

    26-11-2026, granja: isadiaz786 buscó @ivannacastillo14 tres veces y Instagram solo ofreció @ivannacastillom y
    @ivanna.castillo.14811 (seguramente esa cuenta no acepta mensajes de quien no sigue). Reintentar no sirve.
    """


def _plano(texto):
    return _fb._plano(texto)


def _sin_tildes(texto):
    texto = unicodedata.normalize("NFKD", str(texto))
    return "".join(c for c in texto if not unicodedata.combining(c))


def _centro_y(e):
    return (e["limites"][1] + e["limites"][3]) / 2


def _contiene(caja, e):
    x1, y1, x2, y2 = caja["limites"]
    cx, cy = e.centro
    return x1 <= cx <= x2 and y1 <= cy <= y2


def captura_de(tel, intentos=5):
    """Captura de pantalla que se repite si falla: el 26-11-2026, en la primera prueba real, el puente devolvió
    «captura vacía» en RFCN1040HHA justo después de cerrar un aviso de Instagram y el teléfono se paró."""
    for intento in range(intentos):
        try:
            return _ig.capturar(tel)
        except Exception:
            if intento == intentos - 1:
                raise NoEncontrado("no se pudo capturar la pantalla del teléfono") from None
            tel.pausa(1)


def alto_de(tel):
    """Alto de la pantalla en las coordenadas de lectura (no cambia durante la ejecución: se guarda).

    26-11-2026: en RFCN1040HHA la pantalla de Mensajes de Instagram no se deja capturar («captura vacía»; el
    inicio sí). Por eso se mide en el inicio de la app (ver leer_cuenta_ig) y, si aun así la captura falla, sale
    de lo más bajo que dibuja la pantalla (la barra de Android), sin guardarlo.
    """
    alto = getattr(tel, "_envio_alto", None)
    if alto:
        return alto
    try:
        alto = tel._envio_alto = captura_de(tel, 3).height
        return alto
    except NoEncontrado:
        alto = max((e["limites"][3] for e in _ig.leer(tel, limpieza=True)), default=0)
        if not alto:
            raise NoEncontrado("no se pudo saber el alto de la pantalla") from None
        return alto


def caso_ig(tel, nombre, es=None):
    """Guarda la pantalla para revisarla (capturas/casos_instagram). Nunca interrumpe el envío."""
    try:
        if es is None:
            es = _ig.leer(tel, limpieza=True)
        _ig.guardar_caso(tel, nombre, es, captura_de(tel, 2))
    except Exception:
        pass


# --- Parámetros ---

def normalizar_perfil(red, perfil):
    if red == "Instagram":
        cuentas = _ig.normalizar_cuentas([perfil])
    else:
        cuentas = _fb.normalizar_cuentas([perfil])
    if len(cuentas) != 1:
        raise ValueError("indica un solo perfil")
    return cuentas[0]


def validar(p):
    red = p.get("red", "Instagram")
    if red not in REDES:
        raise ValueError("elige Instagram o Facebook en red")
    if not str(p.get("perfil", "")).strip():
        raise ValueError("indica el perfil de la publicación")
    normalizar_perfil(red, p["perfil"])
    n = p.get("numero_post", 1)
    if isinstance(n, bool) or not re.fullmatch(r"[0-9]+", str(n)) or not 1 <= int(n) <= 30:
        raise ValueError("número post debe ser un entero entre 1 y 30")
    if not isinstance(p.get("revisar_recibido", True), bool):
        raise ValueError("revisar recibido debe ser una casilla sí/no")
    m = p.get("espera_minutos", 20)
    if isinstance(m, bool) or not re.fullmatch(r"[0-9]+", str(m)) or not 1 <= int(m) <= 120:
        raise ValueError("espera minutos debe ser un entero entre 1 y 120")


def parametros_reintento(p, filas):
    """Solo se repite lo que falta. Un envío hecho (o dudoso) nunca se repite."""
    if not filas:
        return p
    f = filas[-1]
    estado = str(f.get("estado", "")).lower()
    if estado == "bloqueado" or estado not in ("error", "fallo") or f.get("envía a") == FUERA:
        return None
    enviado = str(f.get("enviado", ""))
    recibido = str(f.get("recibido", ""))
    # «no (destino no disponible)»: Instagram no ofrece la cuenta; reenviar no sirve (sí comprobar lo que falte).
    ya_enviado = enviado.startswith(("sí", "dudoso", "no (destino"))
    falta_recibir = recibido.startswith(("no", "pendiente"))
    if ya_enviado and not falta_recibir:
        return None
    # 7-12-2026: se pasa cómo acabó el envío, no solo que no se repite. Antes un «no (destino no disponible)»
    # salía en el reintento como «sí (intento anterior)» y quien recibía buscaba un mensaje que nunca salió.
    return {**p, "_no_enviar": enviado if ya_enviado else False}


# --- Registro compartido entre los teléfonos de una ejecución ---

_CANDADO = threading.Lock()
_RONDAS = {}


def estado_ronda(run):
    """Registro de la ejecución (y su ciclo): cuentas leídas, círculo, líneas base y envíos.

    Los hilos de todos los teléfonos de una ejecución usan este mismo módulo, así que se ven aquí.
    Los reintentos son la misma ejecución y el mismo ciclo: encuentran el círculo ya formado.
    """
    clave = (id(run), getattr(run, "ciclo", 0))
    with _CANDADO:
        for k in [k for k, v in _RONDAS.items()
                  if (v["run"] is run and k != clave) or (v["run"] is not run and not getattr(v["run"], "activa", True))]:
            del _RONDAS[k]
        if clave not in _RONDAS:
            _RONDAS[clave] = {"run": run, "cond": threading.Condition(), "cuentas": {}, "anillo": None,
                              "sin_llegar": [], "envios": {}, "nombres": {}}
        return _RONDAS[clave]


def series_del_ciclo(run):
    return list(getattr(run, "_params_actuales", None) or getattr(run, "serials", []))


def termino(run, serie):
    """True si ese teléfono ya no va a llegar a ningún paso compartido (falló o se detuvo)."""
    texto = str(getattr(run, "estado", {}).get(serie, ""))
    # En un reintento el teléfono sigue en `errores` (del intento anterior) mientras corre otra vez: lo que
    # manda es su estado. 26-11-2026, segunda prueba real: RFCN809KCBJ no esperó a RFCN1040HHA por esto.
    if texto in ("corriendo", "esperando reintento"):
        return False
    return serie in getattr(run, "errores", {}) or texto.startswith(("error", "detenido"))


def clave_cuenta(red, cuenta):
    return cuenta if red == "Instagram" else _plano(cuenta)


def formar_circulo(cuentas, red):
    """[(cuenta, serie que la maneja)] en orden alfabético; cada cuenta una vez (la serie más baja)."""
    duenos = {}
    for serie, cuenta in sorted(cuentas.items()):
        duenos.setdefault(clave_cuenta(red, cuenta), (cuenta, serie))
    return [duenos[k] for k in sorted(duenos)]


def vecinos(circulo, cuenta, red):
    """(índice, siguiente, anterior) de la cuenta en el círculo; None si no está."""
    claves = [clave_cuenta(red, c) for c, _ in circulo]
    k = clave_cuenta(red, cuenta)
    if k not in claves:
        return None
    i = claves.index(k)
    return i, circulo[(i + 1) % len(circulo)], circulo[(i - 1) % len(circulo)]


def esperar_circulo(tel, estado, cuenta, red, segundos):
    """Apunta la cuenta de este teléfono y espera a los demás; el primero que deja de esperar fija el círculo."""
    run = tel._run
    cond = estado["cond"]
    with cond:
        estado["cuentas"][tel.serie] = cuenta
        cond.notify_all()
    fin = time.monotonic() + segundos
    avisado = False
    while True:
        tel.revisar()
        faltan = []
        with cond:
            if estado["anillo"] is None:
                faltan = [s for s in series_del_ciclo(run) if s not in estado["cuentas"] and not termino(run, s)]
                if not faltan or time.monotonic() >= fin:
                    estado["anillo"] = formar_circulo(estado["cuentas"], red)
                    estado["sin_llegar"] = faltan
                    cond.notify_all()
            anillo, sin_llegar = estado["anillo"], list(estado["sin_llegar"])
        if anillo is not None:
            if sin_llegar:
                tel.log("El círculo se formó sin esperar más a: " + ", ".join(sin_llegar))
            return anillo
        if not avisado:
            avisado = True
            tel.progreso(f"Esperando a {len(faltan)} teléfono(s) para formar el círculo")
        with cond:
            cond.wait(1.0)


def anotar_envio(tel, estado, cuenta, resultado):
    """Apunta cómo terminó el envío de `cuenta`. "t" es cuándo salió: un reintento que no reenvía la conserva."""
    run = tel._run
    clave = clave_cuenta(estado.get("red", "Instagram"), cuenta)
    with estado["cond"]:
        antes = estado["envios"].get(clave) or {}
        salio = antes.get("t") if antes.get("estado") in ("enviado", "dudoso") else None
        estado["envios"][clave] = {"estado": resultado, "intento": getattr(run, "intentos", {}).get(tel.serie, 1),
                                   "t": salio or time.monotonic()}
        estado["cond"].notify_all()


def momento_envio(estado, cuenta):
    with estado["cond"]:
        return (estado["envios"].get(clave_cuenta(estado.get("red", "Instagram"), cuenta)) or {}).get("t")


def esperar_envio_de(tel, estado, cuenta, dueno, segundos):
    """'enviado' / 'dudoso' cuando la cuenta anterior ya envió; 'error' si no lo hará; 'tiempo' si no se supo."""
    run = tel._run
    cond = estado["cond"]
    clave = clave_cuenta(estado.get("red", "Instagram"), cuenta)
    fin = time.monotonic() + segundos
    avisado = False
    while True:
        tel.revisar()
        with cond:
            info = estado["envios"].get(clave)
        if info and info["estado"] in ("enviado", "dudoso"):
            return info["estado"]
        texto = str(getattr(run, "estado", {}).get(dueno, ""))
        intento = getattr(run, "intentos", {}).get(dueno, 1)
        reintentando = texto == "esperando reintento" or (texto == "corriendo" and info is not None
                                                          and intento > info["intento"])
        if not reintentando and (info is not None or termino(run, dueno)):
            return "error"
        if time.monotonic() >= fin:
            return "tiempo"
        if not avisado:
            avisado = True
            tel.progreso(f"Esperando a que {cuenta} envíe")
        with cond:
            cond.wait(2.0)


# --- Comunes ---

def app_instalada(tel, paquete):
    try:
        salida = tel.ctrl.adb.shell(tel.serie, f"pm list packages {paquete}", timeout=15)
    except Exception:
        return True  # sin forma de saberlo aquí: al abrirla se verá
    return f"package:{paquete}" in str(salida).splitlines()


# --- Instagram: pantallas (funciones puras, probadas con pantallas guardadas) ---

def promo_ig(es):
    """Botón que cierra un aviso propio de Instagram sin cambiar nada: «Ahora no» («Introducing instants»,
    privacidad de solicitudes…) o, en un aviso a pantalla completa sin esa opción, «Close» (26-11-2026,
    RFCN303S02H: «We've added scam protection to Hidden Words», con «Close» y «Review settings»)."""
    ahora_no = next((e for e in es if e.get("tocable") and AHORA_NO.match((e.texto or e.descripcion).strip())), None)
    if ahora_no is not None or not any(e.id == "igds_headline_headline" for e in es):
        return ahora_no
    return next((e for e in es if e.get("tocable") and e.id in BOTONES_AVISO
                 and CERRAR.match((e.texto or e.descripcion).strip())), None)


def en_mensajes_ig(es):
    """True con la lista de Mensajes a la vista (su pestaña marcada)."""
    return any(e.id == "direct_tab" and e.activo for e in es)


def usuarios_en_resultados(es):
    return [_ig._sin_formato(e.texto) for e in es if e.id == "row_user_secondary_name" and e.texto.strip()]


def fila_spam(es):
    """La fila «Spam» de Solicitudes: ahí van las solicitudes que Instagram cree no deseadas (26-11-2026,
    RFCN20CJ3WJ: lo que envió luciacaballerorios estaba ahí como «…, unread, New message ·, 22m»)."""
    titulos = [e for e in es if e.id == "row_title" and SPAM.match(e.texto.strip())]
    return next((e for e in es if e.id == "row_inbox_container" and e.get("tocable")
                 and any(_contiene(e, t) for t in titulos)), None)


def cuenta_en_bandeja_ig(es, alto):
    """Usuario de la sesión: título de Mensajes («anahibarreto226» en RFCN809KCBJ, 26-11-2026)."""
    for e in es:
        if e.id == "igds_action_bar_title" and e.centro[1] < alto * .15:
            texto = _ig._sin_formato(e.texto)
            if USUARIO_IG.fullmatch(texto):
                return texto
    return None


def fila_destinatario_ig(es, usuario):
    """(fila, punto de su casilla) del usuario exacto en los resultados de la hoja de compartir; None si no.

    Cada resultado es un botón con nombre, usuario (row_user_secondary_name) y una casilla a la derecha
    (≈ 89 % del ancho de la fila en RFCN809KCBJ). Si el usuario saliera dos veces, None: no se elige.
    """
    lista = next((e for e in es if e.id == "direct_private_share_recipients_recycler_view"), None)
    nombres = [e for e in es if e.id == "row_user_secondary_name" and _ig._sin_formato(e.texto) == usuario]
    if lista is None or len(nombres) != 1:
        return None
    lx1, ly1, lx2, ly2 = lista["limites"]
    # Dentro de la lista: el fondo oscuro de la hoja («Dismiss») también es un botón que lo cubre todo.
    filas = [e for e in es if e.get("tocable") and e.get("clase") == "Button" and _contiene(e, nombres[0])
             and lx1 <= e["limites"][0] and ly1 <= e["limites"][1] and e["limites"][2] <= lx2
             and e["limites"][3] <= ly2 and e is not lista]
    if len(filas) != 1:
        return None
    x1, y1, x2, y2 = filas[0]["limites"]
    nombre = next((e.texto.strip() for e in es if e.id == "row_user_primary_name" and _contiene(filas[0], e)), None)
    return filas[0], (int(x2 - (x2 - x1) * .113), int((y1 + y2) / 2)), nombre


def seleccionados_ig(es):
    """Nombres marcados en la hoja de compartir. Al marcar, Instagram borra la búsqueda y pone a la persona
    primera: «Isabel Hernandez Diaz Chat selected» (las demás, «… Chat not selected»), 26-11-2026."""
    out = []
    for e in es:
        if e.id != "direct_share_sheet_grid_view_pog":
            continue
        m = POG_MARCADO.match(e.descripcion.strip())
        if m:
            out.append(m.group("nombre"))
    return out


def boton_enviar_ig(es, alto):
    """El botón Enviar de la hoja de compartir (aparece al marcar a alguien); None si no hay uno solo."""
    botones = [e for e in es if e.get("tocable") and ENVIAR.match((e.texto or e.descripcion).strip())
               and e.centro[1] > alto * .5]
    return botones[0] if len(botones) == 1 else None


def hoja_ig_abierta(es):
    return any(e.id in ("search_edit_text", "direct_private_share_recipients_recycler_view") for e in es)


def envio_confirmado_ig(es):
    return not hoja_ig_abierta(es) or any(ENVIADO.match((e.texto or e.descripcion).strip()) for e in es)


def minutos_de(texto):
    """Minutos de la hora relativa de una fila de Mensajes («6m», «11w», «now»; «6 min», «ahora»…); None si no es."""
    m = TIEMPO_FILA.match(_plano(texto).strip())
    if not m:
        return None
    if m.group("ahora"):
        return 0
    return int(m.group("n")) * MINUTOS_POR[m.group("u")]


def recibidas_ig(es, autor):
    """Filas de Mensajes de una publicación de `autor` que llegó: [(nombre, minutos, descripción)].

    Primera prueba real (26-11-2026): en Mensajes cada chat es una fila con una descripción como
    «Anahi Barreto, unread, Sent a reel by neofitafer ·, 6m» (lo recibido) o «Anahi Barreto, Sent 4m ago» (lo
    enviado). Instagram puede abrir dos chats con la misma persona: uno para lo que llega y otro para lo que
    se envía, así que se mira la fila y no el chat.
    """
    patron = re.compile(r"\b(?:by|de) @?" + re.escape(autor.lower()) + r"(?![\w.])")
    out = []
    for e in es:
        partes = [x.strip() for x in e.descripcion.split(",")]
        if len(partes) < 3 or not patron.search(_plano(e.descripcion)):
            continue
        out.append((partes[0], minutos_de(partes[-1]), e.descripcion))
    return out


def sin_leer_de(es, nombre):
    """Filas de Mensajes de `nombre` con mensajes sin leer: [(nombre, minutos, descripción)].

    Prueba con 3 teléfonos (26-11-2026): con dos mensajes sin leer de la misma persona la fila ya no dice de
    quién es la publicación: «Isabel Hernandez Diaz, unread, 2 new messages ·, 4m». Entonces vale el nombre
    visible de la cuenta anterior (leído en su perfil al empezar) con «unread» y una hora reciente.
    """
    out = []
    for e in es:
        partes = [x.strip() for x in e.descripcion.split(",")]
        if (len(partes) >= 3 and _plano(partes[0]) == _plano(nombre)
                and any(SIN_LEER.match(_plano(x)) for x in partes[1:-1])):
            out.append((partes[0], minutos_de(partes[-1]), e.descripcion))
    return out


def recibida_reciente(es, autor, minutos_max, nombre=None):
    """La fila (nombre, minutos, descripción) de lo que llegó hace como mucho `minutos_max`: una publicación de
    `autor` o, si se sabe el nombre visible de la cuenta anterior, mensajes suyos sin leer."""
    filas = recibidas_ig(es, autor) + (sin_leer_de(es, nombre) if nombre else [])
    filas = [f for f in filas if f[1] is not None and f[1] <= minutos_max]
    return min(filas, key=lambda f: f[1]) if filas else None


def nombre_visible_ig(es):
    """Nombre visible del perfil abierto («Caro Andrea» en profile_header_full_name_above_vanity)."""
    return next((e.texto.strip() for e in es if e.id.startswith("profile_header_full_name") and e.texto.strip()), None)


def boton_solicitudes(es):
    return next((e for e in es if e.get("tocable") and SOLICITUDES.match((e.texto or e.descripcion).strip())), None)


# --- Facebook: pantallas ---

def boton_messenger(es):
    botones = [e for e in es if e.get("tocable") and _plano(e.descripcion) == "messenger"]
    return botones[0] if len(botones) == 1 else None


def selector_fb_abierto(es):
    return any(TITULO_SELECTOR_FB.match((e.texto or e.descripcion).strip()) for e in es)


def campo_buscar_fb(es):
    campos = [e for e in es if e.get("clase") == "EditText" and BUSCAR.match((e.texto or e.descripcion).strip())]
    return campos[0] if len(campos) == 1 and selector_fb_abierto(es) else None


def filas_fb(es, alto):
    """Personas del selector «Enviar a»: [{nombre, fila, marcada}].

    Cada persona es una fila tocable a lo ancho («Casilla desmarcada para Julio Serpa, toca dos veces…») con
    su nombre dentro como texto. Se usa el texto, no la descripción: así vale en cualquier idioma.
    """
    ancho = max((e["limites"][2] for e in es), default=0)
    filas = [e for e in es if e.get("tocable") and e.get("clase") == "View" and e.descripcion
             and e["limites"][2] - e["limites"][0] >= ancho * .8 and e["limites"][3] - e["limites"][1] <= alto * .12]
    out = []
    for fila in filas:
        nombres = [e for e in es if e is not fila and e.texto.strip() and e.get("clase") != "EditText"
                   and _contiene(fila, e)]
        if len(nombres) != 1:
            continue
        out.append({"nombre": nombres[0].texto.strip(), "fila": fila,
                    "marcada": not CASILLA_VACIA.search(fila.descripcion)})
    return out


# --- Facebook: foto de perfil para distinguir cuentas con el mismo nombre (4-12-2026) ---
# El selector «Enviar a» busca en todo Facebook: «Maria Gomez» salía 4 veces y «Valeria Gomez» 5, y no se enviaba
# nada. Cada teléfono guarda una huella de su propia foto (la de «Go to profile», arriba en el inicio) al leer su
# cuenta; quien envía elige la fila cuya foto coincide. Medido con capturas reales: la misma foto da ≈ 4 (aunque
# se vea a otro tamaño) y fotos distintas, 47 o más. Solo se elige si una sola fila queda cerca y las demás lejos.
FOTO_IGUAL = 20
FOTO_DISTINTA = 35
FOTO_VARIACION_MINIMA = 8  # una foto aún sin cargar (gris liso) no sirve para comparar
FOTOS_PROPIAS = {}  # serie → huella de su foto, de leer_cuenta_fb a ejecutar


def huella_foto(imagen, caja, lado=12):
    """Huella de una foto de perfil redonda: el cuadrado central (sin el borde ni el punto verde), reducido.
    None si la caja no es una foto utilizable."""
    from PIL import Image
    x1, y1, x2, y2 = caja
    ancho, alto = x2 - x1, y2 - y1
    if ancho < 20 or alto < 20 or abs(ancho - alto) > max(ancho, alto) * .2:
        return None
    recorte = imagen.convert("RGB").crop((round(x1 + ancho * .25), round(y1 + alto * .25),
                                          round(x2 - ancho * .25), round(y2 - alto * .25)))
    huella = [tuple(p) for p in recorte.resize((lado, lado), Image.BOX).getdata()]
    grises = [sum(p) / 3 for p in huella]
    media = sum(grises) / len(grises)
    variacion = (sum((g - media) ** 2 for g in grises) / len(grises)) ** .5
    return huella if variacion >= FOTO_VARIACION_MINIMA else None


def distancia_fotos(a, b):
    return sum(abs(p - q) for pa, pb in zip(a, b) for p, q in zip(pa, pb)) / (len(a) * 3)


# --- Facebook: la misma persona dos veces en el selector (7-12-2026) ---
# En la ejecución de las 10:38 los 23 teléfonos fallaron: el selector nuevo («Search» / «Buscar») muestra a la
# persona buscada dos veces seguidas, con la misma foto y el mismo nombre («Salome Pastrana Valle» ×2), y no se
# elegía ninguna. Medido en esas capturas: las dos filas repetidas dan 0–2,1; personas distintas, 29 o más.
# Las cuentas sin foto llevan todas la misma silueta gris (RFCN505YCYR: tres «Isabel Hernández Díaz» distintas
# con la silueta), así que esas no se juntan nunca.
FOTO_REPETIDA = 10


def foto_generica(huella):
    """La silueta gris de Facebook para quien no tiene foto: todos sus puntos son grises."""
    return all(max(p) - min(p) <= 12 for p in huella)


def sin_repetidas_fb(es, filas, imagen):
    """Las filas del selector sin la repetición de una misma persona: una fila que sigue a otra con el mismo nombre
    exacto, la misma foto (que no sea la silueta) y el mismo estado de la casilla se cuenta una sola vez."""
    if imagen is None or len(filas) < 2:
        return filas
    out, previa, h_previa = [], None, None
    for f in sorted(filas, key=lambda f: f["fila"]["limites"][1]):
        caja = foto_de_fila(es, f)
        h = huella_foto(imagen, caja) if caja else None
        if (previa is not None and h is not None and h_previa is not None and f["nombre"] == previa["nombre"]
                and f["marcada"] == previa["marcada"] and not foto_generica(h)
                and distancia_fotos(h, h_previa) <= FOTO_REPETIDA):
            continue
        out.append(f)
        previa, h_previa = f, h
    return out


def foto_de_fila(es, fila):
    """Caja de la foto (ImageView) a la izquierda de una fila del selector; None si no hay una sola."""
    x1, _, x2, _ = fila["fila"]["limites"]
    fotos = [e for e in es if e.get("clase") == "ImageView" and _contiene(fila["fila"], e)
             and e.centro[0] < x1 + (x2 - x1) * .25]
    return fotos[0]["limites"] if len(fotos) == 1 else None


def elegir_fila_fb(es, filas, nombre, imagen=None, foto=None):
    """La fila de `nombre` en el selector, o None si no se puede asegurar cuál es.

    Con una sola fila de ese nombre (sin tildes ni mayúsculas), esa, como siempre; si hay foto de la cuenta y la
    de la fila es claramente otra, ninguna. Con varias: con foto, la única que coincide (las demás, claramente
    distintas); sin foto, la única escrita exactamente igual (con tildes y mayúsculas).
    Antes de nada, una persona repetida en filas seguidas cuenta una sola vez (7-12-2026, ver sin_repetidas_fb).
    """
    filas = sin_repetidas_fb(es, filas, imagen)
    iguales = [f for f in filas if _plano(f["nombre"]) == _plano(nombre)]
    if not iguales:
        return None
    if foto is None or imagen is None:
        if len(iguales) == 1:
            return iguales[0]
        exactas = [f for f in iguales if f["nombre"] == nombre]
        return exactas[0] if len(exactas) == 1 else None
    distancias = []
    for f in iguales:
        caja = foto_de_fila(es, f)
        huella = huella_foto(imagen, caja) if caja else None
        distancias.append((distancia_fotos(foto, huella) if huella else None, f))
    if len(iguales) == 1:
        d, f = distancias[0]
        return None if d is not None and d >= FOTO_DISTINTA else f
    cerca = [f for d, f in distancias if d is not None and d <= FOTO_IGUAL]
    dudosas = [f for d, f in distancias if f not in cerca and (d is None or d < FOTO_DISTINTA)]
    return cerca[0] if len(cerca) == 1 and not dudosas else None


def boton_enviar_fb(es, alto):
    """El botón Enviar del selector si se puede tocar (antes de marcar a alguien no se puede); None si no."""
    textos = [e for e in es if ENVIAR.match(e.texto.strip()) and e.centro[1] > alto * .7]
    botones = [b for b in es if b.get("tocable") and any(_contiene(b, t) for t in textos)
               and b["limites"][3] - b["limites"][1] < alto * .15]
    return botones[0] if len(botones) == 1 else None


def pide_pin(es):
    return bool(PIN_FB.search(_plano(" ".join(e.texto + " " + e.descripcion for e in es))))


# --- Instagram: pasos ---

def cerrar_promos_ig(tel, es):
    promo = promo_ig(es)
    if promo is None:
        return False
    tel.log("Instagram muestra un aviso propio; se cierra con «Ahora no»")
    tel.tocar(promo)
    return True


def leer_cuenta_ig(tel):
    _ig.volver_al_inicio(tel)
    # Instagram puede reabrirse en Mensajes, que en algunos teléfonos no se deja capturar: el alto de la
    # pantalla se mide antes, en el inicio. Algunas versiones no tienen pestaña Inicio (RFCN60545KB, 26-11-2026:
    # cuatro pestañas y «Feed / For you» arriba): entonces se mide donde se esté.
    if tel.tocar_si(segundos=5, id="feed_tab"):
        tel.pausa(1.5)
    alto_de(tel)
    abrir_mensajes_ig(tel)
    fin = time.monotonic() + 30
    es = []
    while True:
        tel.pausa(1)
        try:
            es = _ig.leer(tel)
            if cerrar_promos_ig(tel, es):
                continue
            cuenta = cuenta_en_bandeja_ig(es, alto_de(tel))
        except NoEncontrado as e:  # lectura o captura fallida mientras se cierra un aviso: se vuelve a mirar
            if time.monotonic() >= fin:
                raise
            tel.log(f"Mensajes: {e}; se vuelve a leer")
            continue
        if cuenta:
            break
        if time.monotonic() >= fin:
            caso_ig(tel, "envio_cuenta_no_leida", es)
            raise NoEncontrado("no se pudo leer qué cuenta tiene abierta Instagram (título de Mensajes)")
    return cuenta, leer_nombre_visible_ig(tel)


def abrir_mensajes_ig(tel, intentos=3):
    """Abre la pestaña Mensajes y comprueba que se abrió; devuelve su lectura.

    26-11-2026, granja: en RFCN20FDJ3H el toque en Mensajes no la abrió y la comprobación leyó Explorar. Si no
    queda marcada, Atrás (cierra lo que tape la barra, como el teclado) y se vuelve a tocar: solo navegación.
    """
    for intento in range(1, intentos + 1):
        _ig.volver_al_inicio(tel)
        tel.tocar(tel.esperar(id="direct_tab"))
        fin = time.monotonic() + 8
        while time.monotonic() < fin:
            tel.pausa(1)
            es = _ig.leer(tel)
            if cerrar_promos_ig(tel, es):
                continue
            if en_mensajes_ig(es):
                return es
        if intento < intentos:
            tel.log(f"Mensajes no se abrió (intento {intento}/{intentos}); se vuelve a tocar")
            tel.atras()
    caso_ig(tel, "envio_mensajes_no_abrio")
    raise NoEncontrado("no se pudo abrir la pestaña Mensajes de Instagram")


def leer_nombre_visible_ig(tel, segundos=8):
    """Nombre visible de la cuenta abierta, en su pestaña Perfil; None si no tiene o no se ve (no es grave:
    entonces la llegada se reconoce solo por «… by <perfil>»)."""
    tel.tocar(tel.esperar(id="profile_tab"))
    fin = time.monotonic() + segundos
    while True:
        tel.pausa(1)
        try:
            nombre = nombre_visible_ig(_ig.leer(tel))
        except NoEncontrado:
            nombre = None
        if nombre or time.monotonic() >= fin:
            return nombre


def boton_compartir_ig(tel, perfil, actual):
    """Botón Enviar publicación (avión) de la publicación `actual`, entero en pantalla."""
    es = _ig.leer_feed(tel)
    imagen = captura_de(tel)
    arriba, abajo = _ig.zona_feed(es, imagen)
    posts = [q for q in _ig.publicaciones_en_pantalla(es, imagen, perfil)
             if _ig.misma_publicacion(q, actual) and abs(q["arriba"] - actual["arriba"]) <= imagen.height * .05]
    if len(posts) == 1:
        botones = [e for e in posts[0]["elementos"] if e.id == "row_feed_button_share" and _ig.like_entero(e, arriba, abajo)]
        if len(botones) == 1:
            return botones[0]
    # Publicación más alta que la pantalla: se sube hasta que asoma su barra de botones.
    objetivo, _ = _ig.bajar_hasta_el_corazon(tel, perfil, actual)
    if objetivo is None:
        raise NoEncontrado("la barra de botones de la publicación no cabe entera en la pantalla")
    es = _ig.leer(tel)
    imagen = captura_de(tel)
    arriba, abajo = _ig.zona_feed(es, imagen)
    y_like = (objetivo["like"][1] + objetivo["like"][3]) / 2
    botones = [e for e in es if e.id == "row_feed_button_share" and abs(_centro_y(e) - y_like) <= imagen.height * .03
               and _ig.like_entero(e, arriba, abajo)]
    if len(botones) != 1:
        raise NoEncontrado("no se identificó el botón Enviar de la publicación")
    return botones[0]


def abrir_publicacion_ig(tel, perfil, n):
    """Abre el perfil, baja por su feed hasta su publicación número n y devuelve su botón Enviar (sin tocarlo)."""
    _ig.ir_a_cuenta(tel, perfil)
    _ig.abrir_pestana(tel, "Publicaciones")
    cards = _ig.cuadricula(tel, "feed", perfil)
    if not cards:
        raise NoEncontrado("no hay publicaciones completas identificadas en la cuadrícula")
    tel.tocar(cards[0])  # la más reciente sin fijar
    tel.esperar(segundos=15, id="row_feed_photo_profile_name",
                texto=re.compile(r"(?:^|\s)" + re.escape(perfil) + r"(?:\s|$)"))
    actual = _ig.poner_arriba(tel, perfil)
    propias = ajenas = 0
    while True:
        tel.revisar()
        if actual["autor"] == perfil:
            propias += 1
            tel.progreso(f"Publicación {propias}/{n} de @{perfil}")
            if propias >= n:
                return boton_compartir_ig(tel, perfil, actual)
        else:
            ajenas += 1
            if ajenas > 3:
                raise NoEncontrado(f"el feed de @{perfil} muestra publicaciones de otras cuentas; no se sigue")
        siguiente = _ig.siguiente_publicacion(tel, perfil, actual)
        if siguiente is None:
            raise NoEncontrado(f"@{perfil} solo mostró {propias} publicaciones; no hay publicación número {n}")
        actual = siguiente


def esperar_destinatario_ig(tel, usuario, segundos=20):
    """La fila del usuario en la búsqueda de la hoja, cuando dos lecturas seguidas la ven en el mismo sitio."""
    anterior = None
    fin = time.monotonic() + segundos
    while True:
        tel.pausa(.7)
        encontrada = fila_destinatario_ig(_ig.leer(tel), usuario)
        if encontrada and anterior and encontrada[0]["limites"] == anterior[0]["limites"]:
            return encontrada
        anterior = encontrada
        if time.monotonic() >= fin:
            return None


def cerrar_hoja_ig(tel):
    for _ in range(3):
        if not hoja_ig_abierta(_ig.leer(tel, limpieza=True)):
            return
        tel.atras()


def enviar_ig(tel, perfil, n, destino):
    boton = abrir_publicacion_ig(tel, perfil, n)
    tel.tocar(boton)
    campo = tel.esperar(segundos=10, id="search_edit_text")
    tel.tocar(campo)
    tel.pausa(.5)
    tel.escribir(destino)
    encontrada = esperar_destinatario_ig(tel, destino)
    if encontrada is None:
        tel.borrar_campo()
        tel.escribir(destino)
        encontrada = esperar_destinatario_ig(tel, destino, 30)
    if encontrada is None:
        es = _ig.leer(tel)
        caso_ig(tel, "envio_sin_destinatario", es)
        vistos = usuarios_en_resultados(es)
        cerrar_hoja_ig(tel)
        if vistos and destino not in vistos:
            # La búsqueda cargó y la cuenta no está: Instagram no la ofrece para enviar. Reintentar no sirve.
            raise DestinoNoDisponible(
                f"Instagram no ofrece a @{destino} para enviarle mensajes (la búsqueda solo muestra "
                f"{', '.join('@' + v for v in vistos[:3])}); puede que esa cuenta no acepte mensajes de cuentas "
                "que no sigue. No se envió nada")
        raise NoEncontrado(f"@{destino} no apareció una sola vez en la búsqueda de la hoja de compartir; no se envió nada")
    fila, casilla, nombre = encontrada
    tel.tocar(casilla)
    fin = time.monotonic() + 8
    enviar = None
    while enviar is None:
        tel.pausa(.5)
        es = _ig.leer(tel)
        alto = alto_de(tel)
        if any(ENVIADO.match((e.texto or e.descripcion).strip()) for e in es):
            # Algunas versiones envían al marcar: entonces ya está hecho y no se toca nada más.
            caso_ig(tel, "envio_al_marcar", es)
            tel.log(f"Instagram envió la publicación a @{destino} al marcarla")
            return
        if not hoja_ig_abierta(es):
            caso_ig(tel, "envio_hoja_cerrada_al_marcar", es)
            raise EnvioDudoso(f"la hoja de compartir se cerró al marcar a @{destino}; no se sabe si salió y no se repetirá")
        enviar = boton_enviar_ig(es, alto)
        marcados = seleccionados_ig(es)
        correcto = len(marcados) == 1 and (nombre is None or _plano(marcados[0]) == _plano(nombre))
        if enviar is not None and not correcto:
            enviar = None  # el botón ya está, pero la marca todavía no (o no es la de @destino): se vuelve a mirar
        if enviar is None and time.monotonic() >= fin:
            caso_ig(tel, "envio_sin_boton_enviar", es)
            cerrar_hoja_ig(tel)
            raise NoEncontrado(f"tras marcar a @{destino} no se vio solo a «{nombre or destino}» marcado con Enviar "
                               f"(marcados: {', '.join(marcados) or 'ninguno'}); no se envió nada")
    # Se guarda la pantalla justo antes de enviar para poder revisarla.
    caso_ig(tel, "envio_listo", es)
    tel.pausa(1, 2.5)
    tel.revisar()
    tel.tocar(enviar)
    fin = time.monotonic() + 12
    while True:
        tel.pausa(.7)
        es = _ig.leer(tel)
        if envio_confirmado_ig(es):
            return
        if time.monotonic() >= fin:
            caso_ig(tel, "envio_sin_confirmar", es)
            raise EnvioDudoso(f"se tocó Enviar para @{destino} y no se confirmó; no se repetirá")


def comprobar_recibido_ig(tel, autor, desde, nombre=None, segundos=40):
    """(nombre, minutos, descripción, carpeta) de lo que llegó de la cuenta anterior después de `desde`
    (time.monotonic() de su envío): «… by <autor>» o, con su nombre visible, sus mensajes sin leer. Se mira en
    Mensajes, en Solicitudes y en su carpeta Spam. None si no aparece. No abre ningún chat: no marca nada como
    visto, y nunca toca «Delete all» ni otros botones de las listas.

    Granja, 26-11-2026: lo que llega como solicitud no dice de quién es la publicación («Anahi Barreto, unread,
    Sent a reel to you ·, 1m», «…, Sent you a reel ·, 1m», en Spam «…, New message ·, 22m»): ahí vale el nombre.
    """
    def limite():
        return (time.monotonic() - desde) / 60 + 2  # «6m» es redondeo hacia abajo; margen para relojes

    def mirar(lecturas, carpeta):
        es = []
        for _ in range(lecturas):
            tel.pausa(2)
            es = _ig.leer(tel)
            if cerrar_promos_ig(tel, es):
                continue
            fila = recibida_reciente(es, autor, limite(), nombre)
            if fila:
                return fila + (carpeta,), es
        return None, es

    try:
        es = abrir_mensajes_ig(tel)
        fin = time.monotonic() + segundos
        while True:
            fila = recibida_reciente(es, autor, limite(), nombre)
            if fila:
                return fila + ("Mensajes",)
            if time.monotonic() >= fin:
                break
            tel.pausa(2)
            es = _ig.leer(tel)
            cerrar_promos_ig(tel, es)
        # Quien no sigue a la cuenta que envía lo recibe como solicitud («Requests (1)»), a veces en Spam.
        boton = boton_solicitudes(es)
        if boton is not None:
            tel.tocar(boton)
            fila, es = mirar(4, "Solicitudes")
            if fila:
                return fila
            spam = fila_spam(es)
            if spam is not None:
                tel.tocar(spam)
                fila, es = mirar(3, "Spam")
                if fila:
                    return fila
        caso_ig(tel, "envio_no_recibido", es)
        return None
    finally:
        _ig.volver_al_inicio(tel)


# --- Facebook: pasos ---

def leer_cuenta_fb(tel):
    """Nombre de la cuenta abierta, del menú («Caro Andrea, consulta tu perfil»). Ver _fb.verificar_cuenta_activa.

    De paso deja en FOTOS_PROPIAS la huella de la foto propia, si se ve (4-12-2026, ver elegir_fila_fb)."""
    FOTOS_PROPIAS.pop(tel.serie, None)
    punto = None
    for _ in range(4):
        es = _fb.leer(tel)
        imagen = captura_de(tel)
        alto = imagen.height
        inicio = next((e for e in es if _fb.INICIO_APP.match(e.descripcion)), None)
        if inicio is not None and not inicio.activo and _fb.centro_visible(inicio, es, alto):
            tel.tocar(_fb.centro_visible(inicio, es, alto))
            tel.pausa(1.5)
            continue
        foto = _fb.boton_ir_al_perfil(es, alto)
        if foto is not None and foto["limites"][1] >= _fb.barra_estado(es, alto):
            # 4-12-2026: huella de la foto propia, entera y fuera de la barra de estado (ver elegir_fila_fb)
            FOTOS_PROPIAS[tel.serie] = huella_foto(imagen, foto["limites"]) or FOTOS_PROPIAS.get(tel.serie)
        menu = next((e for e in es if e.get("tocable") and _fb.MENU_APP.match(e.descripcion.strip())), None)
        if menu is not None:
            x1, y1, x2, y2 = menu["limites"]
            arriba = max(y1, _fb.barra_estado(es, alto))
            if y2 - arriba >= alto * .01:
                punto = ((x1 + x2) // 2, (arriba + y2) // 2)
                break
        elif _fb.boton_ir_al_perfil(es, alto) is not None:  # 4-12-2026: Facebook nuevo, sin Menú arriba
            punto = _fb.boton_ir_al_perfil(es, alto)
            break
        x, y = _fb.inicio_de_deslizamiento(es, imagen, (.35, .3, .4, .25, .45))
        tel._shell(f"input swipe {x} {y} {x} {y + int(alto * .3)} 400")
        tel.pausa(1)
    if punto is None:
        raise NoEncontrado("no se encontró el botón Menú de Facebook para leer la cuenta")
    if not isinstance(punto, tuple):
        nombre = _fb.cuenta_por_perfil(tel, punto)
    else:
        tel.tocar(punto)
        fin = time.monotonic() + 10
        nombre = None
        while nombre is None:
            es = _fb.leer(tel)
            nombre = next((_fb.CUENTA_MENU.match(e.descripcion.strip()).group("nombre").strip() for e in es
                           if _fb.CUENTA_MENU.match(e.descripcion.strip())), None)
            if nombre is None:
                if time.monotonic() >= fin:
                    break
                tel.pausa(.5)
        tel.atras()  # cierra el menú
    if not nombre:
        raise NoEncontrado("no se pudo leer qué cuenta tiene abierta Facebook (menú)")
    return nombre


def abrir_publicacion_fb(tel, perfil, n):
    """Abre el perfil y baja hasta su publicación número n (sin fijadas ni ajenas). Devuelve su botón Compartir."""
    nombre = _fb.abrir_perfil(tel, perfil)
    _fb.abrir_pestana(tel, "primera")
    actual = _fb.primera_del_feed(tel, nombre)
    propias = vistas = 0
    while True:
        tel.revisar()
        vistas += 1
        if not actual["fijada"] and actual["propia"]:
            propias += 1
            tel.progreso(f"Publicación {propias}/{n} de {nombre}")
            if propias >= n:
                break
        if vistas >= 3 * n + 15:
            raise NoEncontrado(f"se miraron {vistas} publicaciones sin llegar a la número {n}")
        siguiente = _fb.siguiente_publicacion(tel, nombre, actual)
        if siguiente is None:
            raise NoEncontrado(f"el perfil solo mostró {propias} publicaciones propias; no hay publicación número {n}")
        actual = siguiente
    if actual.get("completa") and actual.get("compartir") is not None:
        return actual["compartir"]
    objetivo, _ = _fb.bajar_hasta_el_corazon(tel, nombre, actual)
    if objetivo is None:
        raise NoEncontrado("la barra de botones de la publicación no cabe entera en la pantalla")
    es = _fb.leer(tel)
    alto = alto_de(tel)
    y_like = (objetivo["like"][1] + objetivo["like"][3]) / 2
    botones = [e for e in es if e.get("tocable") and _fb.COMPARTIR_POST.match(e.descripcion)
               and abs(_centro_y(e) - y_like) <= alto * .03 and not _fb.tapado(e, es)]
    if len(botones) != 1:
        raise NoEncontrado("no se identificó el botón Compartir de la publicación")
    return botones[0]


def esperar_fila_fb(tel, nombre, segundos=20, foto=None, info=None):
    """La fila de `nombre`, cuando sale igual en dos lecturas seguidas; None si no se puede asegurar a tiempo.
    En `info` deja cuántas personas distintas con ese nombre se vieron la última vez ("iguales")."""
    anterior = None
    fin = time.monotonic() + segundos
    while True:
        tel.pausa(.7)
        es = _fb.leer(tel)
        alto = alto_de(tel)
        # 4-12-2026: nombres repetidos (ver elegir_fila_fb). 7-12-2026: la captura también hace falta sin foto
        # propia, para juntar la misma persona repetida (ver sin_repetidas_fb).
        try:
            imagen = captura_de(tel, 2)
        except NoEncontrado:
            imagen = None
        filas = filas_fb(es, alto)
        actual = elegir_fila_fb(es, filas, nombre, imagen, foto)
        if info is not None:
            info["iguales"] = sum(1 for f in sin_repetidas_fb(es, filas, imagen) if _plano(f["nombre"]) == _plano(nombre))
        if actual and anterior and actual["fila"]["limites"] == anterior["fila"]["limites"]:
            return actual
        anterior = actual
        if time.monotonic() >= fin:
            return None


def cerrar_selector_fb(tel):
    for _ in range(3):
        es = _fb.leer(tel, limpieza=True)
        if not selector_fb_abierto(es):
            break
        tel.atras()
    _fb.salir_de_la_hoja(tel)


def enviar_fb(tel, perfil, n, destino, foto=None):
    boton = abrir_publicacion_fb(tel, perfil, n)
    # Comprueba la hoja; «Compartir ahora» no se toca nunca. 4-12-2026 (punto 7a): también vale la hoja nueva
    # (RFCN20B8LFE, RFCN20L8H3F), sin «Compartir ahora»; su «Messenger» abre el mismo selector «Send to».
    _fb.abrir_hoja_compartir(tel, boton, "", nueva_vale=True)
    messenger = boton_messenger(_fb.leer(tel))
    if messenger is None:
        _fb.salir_de_la_hoja(tel)
        raise NoEncontrado("la hoja de compartir no muestra un único botón «Messenger»")
    tel.tocar(messenger)
    fin = time.monotonic() + 15
    while True:
        tel.pausa(.7)
        es = _fb.leer(tel)
        if pide_pin(es):
            _fb.guardar_caso(tel, "envio_pide_pin", es)
            cerrar_selector_fb(tel)
            raise PinFacebook("Facebook pide el PIN de los chats; créalo en este teléfono y vuelve a ejecutar")
        campo = campo_buscar_fb(es)
        if campo is not None:
            break
        if time.monotonic() >= fin:
            _fb.guardar_caso(tel, "envio_sin_selector", es)
            cerrar_selector_fb(tel)
            raise NoEncontrado("no se abrió el selector «Enviar a» de Messenger; no se envió nada")
    tel.tocar(campo)
    tel.pausa(.5)
    tel.escribir(_sin_tildes(destino))  # sin tildes: no hace falta el teclado ADBKeyBoard
    info = {}
    fila = esperar_fila_fb(tel, destino, foto=foto, info=info)
    if fila is None or fila["marcada"]:
        _fb.guardar_caso(tel, "envio_sin_destinatario")
        cerrar_selector_fb(tel)
        iguales = info.get("iguales", 0)
        if fila is not None:
            motivo = f"«{destino}» ya salía marcada en el selector"
        elif iguales == 0:
            motivo = f"«{destino}» no apareció en el selector"
        elif iguales == 1:
            motivo = (f"la única «{destino}» del selector tiene otra foto" if foto is not None
                      else f"«{destino}» no se quedó quieta en el selector")
        elif foto is None:
            motivo = (f"en el selector hay {iguales} personas distintas llamadas «{destino}» y de esa cuenta no se "
                      f"pudo guardar la foto para distinguirla")
        else:
            motivo = f"en el selector hay {iguales} personas llamadas «{destino}» y ninguna foto coincide claramente"
        raise NoEncontrado(f"{motivo}; no se envió nada")
    tel.tocar(fila["fila"])
    fin = time.monotonic() + 8
    while True:
        tel.pausa(.5)
        es = _fb.leer(tel)
        alto = alto_de(tel)
        try:
            imagen = captura_de(tel, 2)
        except NoEncontrado:
            imagen = None
        # 7-12-2026: si Facebook marca a la vez las dos filas repetidas de la persona, cuentan como una
        marcadas = [f for f in sin_repetidas_fb(es, filas_fb(es, alto), imagen) if f["marcada"]]
        enviar = boton_enviar_fb(es, alto)
        if len(marcadas) == 1 and _plano(marcadas[0]["nombre"]) == _plano(destino) and enviar is not None:
            break
        if time.monotonic() >= fin:
            _fb.guardar_caso(tel, "envio_sin_marcar", es)
            cerrar_selector_fb(tel)
            raise NoEncontrado(f"no se confirmó «{destino}» como único marcado con Enviar disponible; no se envió nada")
    _fb.guardar_caso(tel, "envio_listo", es)
    tel.pausa(1, 2.5)
    tel.revisar()
    tel.tocar(enviar)
    fin = time.monotonic() + 15
    while True:
        tel.pausa(.7)
        es = _fb.leer(tel)
        if pide_pin(es):
            _fb.guardar_caso(tel, "envio_pide_pin_al_enviar", es)
            raise EnvioDudoso("al tocar Enviar Facebook pidió el PIN de los chats; no se sabe si salió y no se repetirá")
        if not selector_fb_abierto(es) or any(ENVIADO.match((e.texto or e.descripcion).strip()) for e in es):
            break
        if time.monotonic() >= fin:
            _fb.guardar_caso(tel, "envio_sin_confirmar", es)
            raise EnvioDudoso(f"se tocó Enviar para «{destino}» y no se confirmó; no se repetirá")
    _fb.salir_de_la_hoja(tel)


# --- Ejecución ---

def ejecutar(tel, p):
    validar(p)
    run = tel._run
    red = p["red"]
    perfil = normalizar_perfil(red, p["perfil"])
    n = int(p["numero_post"])
    espera = int(p["espera_minutos"]) * 60
    revisar = bool(p.get("revisar_recibido", True)) and red == "Instagram"
    fila = {"cuenta": "", "envía a": "", "recibe de": "", "publicación": f"{n} de {perfil} ({red})",
            "enviado": "no", "recibido": "pendiente" if revisar else "sin revisar", "estado": "correcto", "notas": ""}
    if red == "Facebook" and p.get("revisar_recibido", True):
        fila["notas"] += "Llegada sin revisar: falta ver los chats de Facebook con el PIN creado. "
    if not getattr(run, "paralelo", False):
        raise NoReintentable("«Envío de mensaje» necesita el modo «a la vez»: los teléfonos se esperan entre sí")
    if 0 < getattr(run, "por_tanda", 0) < len(getattr(run, "serials", [])):
        # 30-11-2026: con tandas, los de la tanda 1 esperarían a los de la 2, que no arrancan hasta que acabe la 1.
        raise NoReintentable("«Envío de mensaje» necesita «Teléfonos en paralelo» (todos a la vez), no «En tandas»: "
                             "los teléfonos se esperan entre sí")
    paquete = PAQUETES[red]
    if not app_instalada(tel, paquete):
        raise NoReintentable(f"{paquete} no está instalada en este teléfono")
    estado = estado_ronda(run)
    estado.setdefault("red", red)
    ya_enviado = bool(p.get("_no_enviar"))
    previo = p.get("_no_enviar") if isinstance(p.get("_no_enviar"), str) else "sí"
    resultado_previo = "enviado"
    if ya_enviado:
        # 7-12-2026: el reintento dice lo que de verdad pasó en el intento anterior (ver parametros_reintento)
        if previo.startswith("no (destino"):
            fila["enviado"], resultado_previo = previo, "error"
        elif previo.startswith("dudoso"):
            fila["enviado"], resultado_previo = "dudoso (intento anterior)", "dudoso"
        else:
            fila["enviado"] = "sí (intento anterior)"
    dueno = False
    envio_anotado = False
    rotacion = None
    tel.cerrar_app(paquete)
    try:
        if red == "Facebook":
            rotacion = _fb.fijar_vertical(tel)
        tel.abrir_app(paquete)
        try:
            if red == "Instagram":
                _ig.esperar_inicio(tel)  # 4-12-2026: sin sesión abierta, NoReintentable al momento
            else:
                _fb.esperar_inicio(tel)
        except NoEncontrado:
            (_ig if red == "Instagram" else _fb).comprobar_bloqueo(tel)
            raise
        if red == "Instagram":
            propia, visible = leer_cuenta_ig(tel)
            if visible:
                with estado["cond"]:
                    estado["nombres"][propia] = visible
        else:
            # 4-12-2026 (RFCN20FDJ3H, RFCN80JDGFM): una lectura fallida del menú hacía perder el intento y, en el
            # reintento, el círculo ya estaba formado sin esa cuenta. Se vuelve a mirar dentro del mismo intento.
            for vez in range(1, 4):
                try:
                    propia = leer_cuenta_fb(tel)
                    break
                except NoEncontrado as e:
                    if vez == 3:
                        raise
                    tel.log(f"{e} (lectura {vez}/3); se vuelve a mirar")
                    _fb.esperar_inicio(tel)
            foto = FOTOS_PROPIAS.pop(tel.serie, None)  # 4-12-2026: para que quien le envía la distinga
            if foto is not None:
                with estado["cond"]:
                    estado.setdefault("fotos", {})[propia] = foto
            else:  # 7-12-2026: para saber, cuando falla el selector, si faltaba la foto
                tel.log("No se guardó la foto de esta cuenta: si en Facebook hay otras con su mismo nombre, "
                        "quien le envía no podrá distinguirla")
        fila["cuenta"] = propia
        tel.log(f"Cuenta abierta: {propia}")
        circulo = estado["anillo"] or esperar_circulo(tel, estado, propia, red, espera)
        sitio = vecinos(circulo, propia, red)
        if sitio is None:
            fila["envía a"] = fila["recibe de"] = FUERA
            fila["estado"] = "error"
            fila["notas"] += "Esta cuenta llegó cuando el círculo ya estaba formado; ejecuta otra vez. "
            return [fila]
        i, (siguiente, _), (anterior, dueno_anterior) = sitio
        if len(circulo) < 2:
            # 26-11-2026, primera prueba real: el otro teléfono falló antes de leer su cuenta. Nadie ha enviado
            # nada, así que se deshace el círculo: un reintento lo vuelve a formar con los que fallaron.
            with estado["cond"]:
                if estado["anillo"] is circulo:
                    estado["anillo"] = None
            fila["envía a"] = fila["recibe de"] = "—"
            fila["estado"] = "error"
            fila["notas"] += "No llegó ninguna otra cuenta al círculo; no se envió nada. "
            return [fila]
        if circulo[i][1] != tel.serie:
            fila["envía a"] = fila["recibe de"] = "—"
            fila["enviado"] = fila["recibido"] = "—"
            fila["notas"] += f"Esta cuenta también está en {circulo[i][1]}: envía y recibe desde allí. "
            return [fila]
        dueno = True
        fila["envía a"], fila["recibe de"] = siguiente, anterior
        tel.log(f"Círculo de {len(circulo)} cuentas: envía a {siguiente}, recibe de {anterior}")
        if not ya_enviado:
            tel.progreso(f"Enviando la publicación {n} de {perfil} a {siguiente}")
            try:
                if red == "Instagram":
                    enviar_ig(tel, perfil, n, siguiente)
                else:
                    enviar_fb(tel, perfil, n, siguiente, foto=estado.get("fotos", {}).get(siguiente))
            except EnvioDudoso:
                fila["enviado"] = "dudoso"
                anotar_envio(tel, estado, propia, "dudoso")
                envio_anotado = True
                raise
            fila["enviado"] = "sí"
            anotar_envio(tel, estado, propia, "enviado")
            envio_anotado = True
            tel.log(f"Publicación enviada a {siguiente}")
        else:
            anotar_envio(tel, estado, propia, resultado_previo)
            envio_anotado = True
        if revisar:
            llegada = esperar_envio_de(tel, estado, anterior, dueno_anterior, espera)
            if llegada == "error":
                fila["recibido"] = f"no: {anterior} no pudo enviar"
                fila["notas"] += f"No llegó porque {anterior} no pudo enviar. "
            elif llegada == "tiempo":
                fila["recibido"] = f"no: {anterior} no terminó de enviar a tiempo"
                fila["notas"] += f"{anterior} no terminó de enviar dentro de la espera. "
            else:
                with estado["cond"]:
                    visible_anterior = estado["nombres"].get(anterior)
                fila_mensajes = comprobar_recibido_ig(tel, perfil, momento_envio(estado, anterior) or time.monotonic(),
                                                      visible_anterior)
                if fila_mensajes:
                    carpeta = fila_mensajes[3]
                    fila["recibido"] = "sí" if carpeta == "Mensajes" else f"sí (en {carpeta})"
                    tel.log(f"Recibida en {carpeta}: «{fila_mensajes[2]}»")
                    if carpeta == "Spam":
                        fila["notas"] += "Instagram la dejó en Solicitudes › Spam. "
                else:
                    fila["recibido"] = "no: no aparece en Mensajes"
                    fila["notas"] += (f"En Mensajes ni en Solicitudes se vio lo enviado por {anterior}"
                                      f"{f' ({visible_anterior})' if visible_anterior else ''}. ")
    except (_ig.Bloqueado, _fb.Bloqueado) as e:
        fila["estado"] = "bloqueado"
        fila["notas"] += f"{e}. "
        tel.log(str(e))
    except EnvioDudoso as e:
        fila["estado"] = "error"
        fila["notas"] += f"{e}. "
        tel.log(str(e))
    except PinFacebook as e:
        fila["estado"] = "bloqueado"  # no se reintenta: hace falta que el usuario cree el PIN
        fila["notas"] += f"{e}. "
        tel.log(str(e))
    except DestinoNoDisponible as e:
        fila["enviado"] = "no (destino no disponible)"
        fila["estado"] = "error"
        fila["notas"] += f"{e}. "
        tel.log(str(e))
    except NoEncontrado as e:
        fila["estado"] = "error"
        fila["notas"] += f"No se pudo seguir: {e}. "
        tel.log(str(e))
    except Detenido:
        raise
    except Exception as e:
        # Cualquier otro fallo (del puente, de adb…) también devuelve la fila: así el reintento sabe si ya se
        # envió y nunca repite un envío.
        fila["estado"] = "error"
        fila["notas"] += f"No se pudo seguir: {type(e).__name__}: {e}. "
        tel.log(f"{type(e).__name__}: {e}")
    finally:
        if dueno and not envio_anotado and fila["cuenta"]:
            anotar_envio(tel, estado, fila["cuenta"], "error")
        try:
            if red == "Instagram":
                _ig.volver_al_inicio(tel)
            else:
                _fb.salir_del_perfil(tel)
        except Exception:
            pass
        try:
            tel.tecla("inicio")
        except Exception:
            pass
        if rotacion is not None:
            _fb.restaurar_rotacion(tel, rotacion)
    if dueno and fila["estado"] == "correcto":
        if not str(fila["enviado"]).startswith("sí"):
            fila["estado"] = "error"
        elif str(fila["recibido"]).startswith(("no", "pendiente")):
            fila["estado"] = "error"
    return [fila]
