"""Catálogo único de las herramientas de Claude (3-12-2026, auditoría 9).

De aquí salen el servidor MCP (`mcp_server.py`; el de `controlbot` solo lo lanza), las herramientas del chat de
Claude dentro de la ventana (`core/assistant.py`) y los permisos del puente (`core/bridge.py`). Los nombres, los
parámetros, los textos y las respuestas son los de siempre: `tests/test_herramientas.py` comprueba que el puente
tiene un `t_<puente>` con los mismos parámetros para cada herramienta.

Sin dependencias ni imports de `core`: también lo carga el Python de `controlbot`.
"""
import json
from dataclasses import dataclass

NOMBRE_VENTANA = "Login Control 3.0"
SIN_VALOR = object()  # parámetro obligatorio

INSTRUCCIONES = (
    f"Maneja teléfonos Android conectados a {NOMBRE_VENTANA}. Empieza con listar_telefonos y "
    "captura_pantalla. Las coordenadas x, y van en píxeles de la captura más reciente de ese "
    "teléfono (no de la pantalla real). Para encontrar botones, usa elementos_pantalla: da el "
    "centro de cada elemento en esas mismas coordenadas. Cuando pasas varias series, la acción "
    "se repite en todas, escalada a cada pantalla; usa la primera como referencia. "
    "Mira una captura después de actuar para comprobar el resultado.")

# Tipos de parámetro: «serie» y «texto» son str, «entero» es int, «series» es list[str] y «series_opcional» es
# list[str] | None (vacía = todos los conectados).
TIPOS = ("texto", "serie", "entero", "series", "series_opcional")

# Permisos (pestaña Claude → Permisos): «control» siempre hace falta; «admin» es el permiso extra de instalar APK,
# enviar archivos y shell; «rutinas» (auditoría 21) el de lanzar, programar o cambiar rutinas de Scripts.
PERMISOS = ("control", "admin", "rutinas")


@dataclass(frozen=True)
class Parametro:
    nombre: str
    tipo: str
    defecto: object = SIN_VALOR

    @property
    def obligatorio(self):
        return self.defecto is SIN_VALOR


@dataclass(frozen=True)
class Herramienta:
    nombre: str  # el que ve Claude
    puente: str  # ClaudeBridge.t_<puente>
    descripcion: str
    parametros: tuple = ()
    # «texto»: lo que no es texto va como JSON con sangría · «directa»: tal cual · «imagen»: captura con su tamaño
    respuesta: str = "texto"
    permiso: str = "control"
    # Auditoría 19: actúa sobre la pantalla; no se hace en un teléfono que maneja una rutina, macro o tarea.
    toca_pantalla: bool = False


def _p(nombre, tipo, defecto=SIN_VALOR):
    return Parametro(nombre, tipo, defecto)


SERIES = _p("series", "series")

HERRAMIENTAS = (
    Herramienta(
        "listar_telefonos", "dispositivos",
        "Lista los teléfonos: serie, modelo, conexión (usb/wifi), estado y si su pantalla se ve en la ventana.\n"
        "Solo los de estado 'device' se pueden manejar; 'unauthorized' = aceptar el aviso en el teléfono."),
    Herramienta(
        "captura_pantalla", "captura",
        "Captura la pantalla de un teléfono. Devuelve la imagen y su tamaño; las coordenadas de\n"
        "tocar/deslizar van en píxeles de esta imagen.",
        (_p("serie", "serie"),), respuesta="imagen"),
    Herramienta(
        "elementos_pantalla", "elementos",
        "Lista los elementos visibles con texto, descripción o que se pueden tocar (uiautomator),\n"
        "con su centro en coordenadas de captura. Más preciso que estimar desde la imagen.",
        (_p("serie", "serie"),)),
    Herramienta(
        "tocar", "tocar",
        'Toca el punto (x, y) en uno o varios teléfonos. Lista vacía o ["todos"] = todos los conectados.',
        (SERIES, _p("x", "entero"), _p("y", "entero")), respuesta="directa", toca_pantalla=True),
    Herramienta(
        "deslizar", "deslizar",
        "Desliza de (x1, y1) a (x2, y2) en ms milisegundos. Para bajar en una lista, desliza hacia arriba.",
        (SERIES, _p("x1", "entero"), _p("y1", "entero"), _p("x2", "entero"), _p("y2", "entero"),
         _p("ms", "entero", 300)), respuesta="directa", toca_pantalla=True),
    Herramienta(
        "pulsacion_larga", "mantener",
        "Mantiene pulsado el punto (x, y) durante ms milisegundos.",
        (SERIES, _p("x", "entero"), _p("y", "entero"), _p("ms", "entero", 800)), respuesta="directa",
        toca_pantalla=True),
    Herramienta(
        "tecla", "tecla",
        "Pulsa una tecla: atras, inicio, recientes, encender, vol_mas, vol_menos, enter, borrar, menu,\n"
        "tab, un código numérico o un nombre KEYCODE_…",
        (SERIES, _p("tecla", "texto")), respuesta="directa", toca_pantalla=True),
    Herramienta(
        "escribir_texto", "escribir",
        "Escribe texto en el campo que tenga el foco (tócalo antes). Con tildes o emojis el teléfono\n"
        "necesita ADBKeyBoard como teclado activo.",
        (SERIES, _p("texto", "texto")), toca_pantalla=True),
    Herramienta(
        "abrir_app", "abrir_app",
        "Abre una app por su nombre de paquete (ej. com.android.settings).",
        (SERIES, _p("paquete", "texto")), toca_pantalla=True),
    Herramienta(
        "listar_apps", "apps",
        "Lista los paquetes instalados en un teléfono; filtro opcional por texto.",
        (_p("serie", "serie"), _p("filtro", "texto", ""))),
    Herramienta(
        "espejar_pantallas", "espejar",
        f"Muestra las pantallas de esos teléfonos en la cuadrícula de la ventana de {NOMBRE_VENTANA}.",
        (SERIES,), respuesta="directa"),
    Herramienta(
        "comando_shell", "shell",
        "Ejecuta `adb shell <comando>` y devuelve la salida. Requiere permiso extra en la ventana.",
        (SERIES, _p("comando", "texto")), permiso="admin"),
    Herramienta(
        "instalar_apk", "instalar_apk",
        "Instala un APK del PC (ruta completa) en los teléfonos. Requiere permiso extra en la ventana.",
        (SERIES, _p("ruta", "texto")), permiso="admin"),
    Herramienta(
        "enviar_archivo", "enviar_archivo",
        "Copia un archivo o carpeta del PC al teléfono. Requiere permiso extra en la ventana.",
        (SERIES, _p("ruta", "texto"), _p("destino", "texto", "/sdcard/Download/")), permiso="admin"),
    # --- Ronda completa por etapas (3-12-2026): pestaña Scripts ---------------------------------------------
    Herramienta(
        "ronda_completa", "ronda_completa",
        "Lanza YA la «Ronda completa» en Login Control: por etapas y en todos los teléfonos conectados (o en\n"
        "`series`), primero la ronda de Instagram, luego la de Facebook, luego el envío de mensaje por Instagram y por\n"
        "último por Facebook. Cada etapa termina en todos los teléfonos antes de la siguiente y usa la configuración\n"
        "guardada de su script. `perfil`: un nombre de perfiles_ronda (ver perfiles_ronda) o un usuario de Instagram /\n"
        "enlace de Facebook; varios separados por coma (\"santiago, neofitafer\") se hacen uno tras otro, todas las\n"
        "etapas de cada perfil antes del siguiente. `instagram`/`facebook` cambian la cuenta de esa red solo para esta\n"
        "ronda y solo con un perfil. `etapas`: vacío =\n"
        "las marcadas en la rutina; o p. ej. \"todas\", \"instagram, facebook\", \"rondas\", \"envio\", \"envio_instagram\".\n"
        "`numero_post`: publicación que se envían (1 = la más reciente; 0 = la de la rutina). Hace me gusta, repost,\n"
        "compartidos y mensajes reales: lánzala solo cuando el usuario lo pida. Sigue su avance con estado_ronda.",
        (_p("perfil", "texto"), _p("instagram", "texto", ""), _p("facebook", "texto", ""), _p("etapas", "texto", ""),
         _p("numero_post", "entero", 0), _p("series", "series_opcional", None)), permiso="rutinas"),
    Herramienta(
        "estado_ronda", "estado_ronda",
        "Cómo va la rutina de la pestaña Scripts (la Ronda completa u otra): etapa en curso, estados de los\n"
        "teléfonos y resultado de cada etapa ya hecha."),
    Herramienta(
        "detener_ronda", "detener_ronda",
        "Detiene la rutina en curso de la pestaña Scripts: cada teléfono termina su acción y no empieza ninguna\n"
        "etapa más."),
    Herramienta(
        "programar_ronda", "programar_ronda",
        "Programa la «Ronda completa» de `perfil` en los Horarios de Scripts de Login Control. `hora`: HH:MM (hora del\n"
        "PC). `dias`: \"todos\", \"L-V\", \"lunes a viernes\", \"L M X\", \"fin de semana\"… Corre a su hora con la ventana abierta,\n"
        "en todos los teléfonos conectados. Mismos `perfil`, `instagram`, `facebook`, `etapas` y `numero_post` que\n"
        "ronda_completa.",
        (_p("perfil", "texto"), _p("hora", "texto"), _p("dias", "texto", "todos"), _p("instagram", "texto", ""),
         _p("facebook", "texto", ""), _p("etapas", "texto", ""), _p("numero_post", "entero", 0),
         _p("nombre", "texto", "")), permiso="rutinas"),
    Herramienta(
        "rondas_programadas", "rondas_programadas",
        "Lista las tareas de los Horarios de Scripts: id, nombre, perfil, hora, días, próxima ejecución y último\n"
        "resultado."),
    Herramienta(
        "borrar_ronda_programada", "borrar_ronda_programada",
        "Borra una tarea de los Horarios de Scripts (el id sale en rondas_programadas).",
        (_p("id", "texto"),), permiso="rutinas"),
    Herramienta(
        "perfiles_ronda", "perfiles_ronda",
        "Perfiles guardados para la Ronda completa: nombre → usuario de Instagram y perfil de Facebook."),
    Herramienta(
        "guardar_perfil_ronda", "guardar_perfil_ronda",
        "Añade o cambia un perfil de la lista de la Ronda completa (nombre corto → Instagram y Facebook). Lo que se\n"
        "deja vacío conserva el valor que ya tenía.",
        (_p("nombre", "texto"), _p("instagram", "texto", ""), _p("facebook", "texto", "")), permiso="rutinas"),
)

POR_NOMBRE = {h.nombre: h for h in HERRAMIENTAS}
POR_PUENTE = {h.puente: h for h in HERRAMIENTAS}


def puentes(permiso=None, toca_pantalla=None):
    """Nombres del puente de las herramientas con ese permiso o que tocan la pantalla."""
    return {h.puente for h in HERRAMIENTAS
            if (permiso is None or h.permiso == permiso) and (toca_pantalla is None or h.toca_pantalla == toca_pantalla)}


def como_texto(resultado):
    """Respuesta «texto»: el texto tal cual; lo demás, como JSON legible (igual que el servidor MCP de siempre)."""
    return resultado if isinstance(resultado, str) else json.dumps(resultado, ensure_ascii=False, indent=1)


def texto_captura(serie, r):
    return f"Captura de {serie}: {r['ancho']}x{r['alto']} px (pantalla real {r['ancho_real']}x{r['alto_real']})."


def argumentos(herramienta, args):
    """Los argumentos que van al puente: todos los parámetros, con su valor por defecto si falta, en el orden del
    catálogo. «series_opcional» vacía o None va como [] (todos los conectados), como en el servidor de siempre."""
    salida = {}
    for p in herramienta.parametros:
        if p.nombre in args:
            valor = args[p.nombre]
        elif p.obligatorio:
            raise ValueError(f"falta el parámetro «{p.nombre}» de {herramienta.nombre}")
        else:
            valor = p.defecto
        if p.tipo == "series_opcional":
            valor = valor or []
        salida[p.nombre] = valor
    return salida


# --- Esquemas para el chat de la ventana (API de mensajes) -----------------------------------------------------

_ESQUEMAS = {
    "texto": {"type": "string"},
    "entero": {"type": "integer"},
    "serie": {"type": "string", "description": "Serie de un teléfono (de listar_telefonos)."},
    "series": {"type": "array", "items": {"type": "string"},
               "description": 'Series de los teléfonos. [] o ["todos"] = todos los conectados.'},
}
_ESQUEMAS["series_opcional"] = _ESQUEMAS["series"]


def esquema_api(herramienta):
    """La herramienta en el formato de la API de mensajes de Anthropic."""
    return {"name": herramienta.nombre, "description": herramienta.descripcion,
            "input_schema": {"type": "object",
                             "properties": {p.nombre: dict(_ESQUEMAS[p.tipo]) for p in herramienta.parametros},
                             "required": [p.nombre for p in herramienta.parametros if p.obligatorio]}}
