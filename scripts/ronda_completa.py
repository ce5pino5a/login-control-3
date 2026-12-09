"""Ronda completa por etapas (3-12-2026): Instagram → Facebook → Envío de mensaje (Instagram) → (Facebook).

No corre teléfono a teléfono: la ventana la lanza por etapas (core/secuencia.py). Cada etapa es el script de
siempre, con su configuración guardada («Guardar configuración» en ese script) y el perfil de esta ronda. La
siguiente etapa empieza cuando la anterior terminó en todos los teléfonos.

El perfil se busca en perfiles_ronda.json (carpeta del proyecto): un nombre corto con su usuario de Instagram y
su perfil de Facebook. Si no está en la lista, se toma como usuario de Instagram (o como enlace de Facebook si lo
es) y las etapas de la otra red se saltan, anotándolo. Claude lo lanza y lo programa con las herramientas
ronda_completa y programar_ronda (ver LEEME.md).

Varios perfiles (3-12-2026): en «Perfil» se pueden poner varios separados por coma (santiago, neofitafer). Se hacen
uno tras otro: las etapas del primero, luego las del segundo… Con uno solo todo queda como antes; con varios, cada
etapa lleva delante el nombre de su perfil y «Instagram/Facebook (opcional)» no se usan.
"""
import json
import re
from pathlib import Path

from core.motor import NoReintentable

NOMBRE = "Ronda completa (Instagram → Facebook → Envío)"
DESCRIPCION = ("Hace, por etapas y en todos los teléfonos: la ronda de Instagram, la de Facebook y el envío de "
               "mensaje por Instagram y por Facebook, al perfil que elijas. Cada etapa usa la configuración "
               "guardada de su script.")
PARAMETROS = {
    "perfil": "santiago",
    "instagram": "",
    "facebook": "",
    "ronda_instagram": True,
    "ronda_facebook": True,
    "envio_instagram": True,
    "envio_facebook": True,
    "numero_post": 1,
}
AYUDA_PARAMETROS = {
    "perfil": ("Nombre de la lista perfiles_ronda.json (p. ej. santiago) o, si no está en ella, el usuario de "
               "Instagram o el enlace de Facebook. Varios separados por coma (santiago, neofitafer): se hacen uno "
               "tras otro, todas las etapas de cada perfil antes del siguiente."),
    "instagram": "Opcional, solo con un perfil: usuario de Instagram para esta ronda (vacío = el de la lista).",
    "facebook": ("Opcional, solo con un perfil: usuario o enlace de Facebook para esta ronda (vacío = el de la "
                 "lista). Sin Facebook, sus etapas se saltan."),
    "numero_post": "Publicación que se envían por mensaje: 1 = la más reciente del perfil, 2 = la anterior…",
}
# 3-12-2026 (auditoría 13): solo cómo se ven en la pestaña Scripts; las claves y los valores no cambian.
ETIQUETAS = {
    "perfil": "Perfil",
    "instagram": "Instagram (opcional)",
    "facebook": "Facebook (opcional)",
    "ronda_instagram": "Ronda de Instagram",
    "ronda_facebook": "Ronda de Facebook",
    "envio_instagram": "Envío por Instagram",
    "envio_facebook": "Envío por Facebook",
    "numero_post": "Publicación a enviar (nº)",
}
SECCIONES = [
    ("Perfil", ["perfil", "instagram", "facebook"]),
    ("Etapas", ["ronda_instagram", "ronda_facebook", "envio_instagram", "envio_facebook"]),
    ("Envío de mensaje", ["numero_post"]),
]
SECUENCIA = True
ARCHIVO_PERFILES = Path(__file__).resolve().parents[1] / "perfiles_ronda.json"
PAQUETE_INSTAGRAM = "com.instagram.android"
PAQUETE_FACEBOOK = "com.facebook.katana"
MAX_PERFILES = 20  # perfiles por ronda (cada uno son hasta 4 etapas en todos los teléfonos)


def clave(texto):
    """Nombre o usuario en minúsculas, sin @. De un enlace de Instagram se queda con el usuario."""
    texto = str(texto or "").strip()
    m = re.search(r"instagram\.com/([A-Za-z0-9._]+)", texto, re.IGNORECASE)
    if m:
        texto = m.group(1)
    return texto.lstrip("@").strip().lower()


def cargar_perfiles(ruta=None):
    """{nombre: {"instagram": usuario, "facebook": usuario o enlace}} de perfiles_ronda.json."""
    ruta = Path(ruta or ARCHIVO_PERFILES)
    if not ruta.exists():
        return {}
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    perfiles = datos.get("perfiles", datos) if isinstance(datos, dict) else {}
    if not isinstance(perfiles, dict):
        raise ValueError("perfiles_ronda.json no tiene el formato esperado")
    return {clave(k): {"instagram": str((v or {}).get("instagram", "")).strip(),
                       "facebook": str((v or {}).get("facebook", "")).strip()}
            for k, v in perfiles.items() if isinstance(v, dict)}


def guardar_perfil(nombre, instagram="", facebook="", ruta=None):
    """Añade o cambia un perfil de la lista (sin tocar los demás). Devuelve la entrada guardada."""
    ruta = Path(ruta or ARCHIVO_PERFILES)
    nombre = clave(nombre)
    if not re.fullmatch(r"[\w.\-]{1,60}", nombre):
        raise ValueError("el nombre del perfil solo admite letras, números, punto, guion y guion bajo")
    datos = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    if not isinstance(datos, dict):
        datos = {}
    perfiles = datos.setdefault("perfiles", {})
    actual = perfiles.get(nombre, {})
    entrada = {"instagram": clave(instagram) if instagram else actual.get("instagram", ""),
               "facebook": str(facebook).strip() if facebook else actual.get("facebook", "")}
    if not entrada["instagram"] and not entrada["facebook"]:
        raise ValueError("indica al menos el Instagram o el Facebook del perfil")
    perfiles[nombre] = entrada
    tmp = ruta.with_name(ruta.name + ".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(ruta)
    return {nombre: entrada}


def es_facebook(texto):
    return bool(re.search(r"(?:^|[/.])(?:facebook\.com|fb\.com|fb\.me)(?:/|$)", str(texto), re.IGNORECASE))


def lista_perfiles(texto):
    """Los perfiles escritos en «Perfil», en su orden y sin repetir (separados por coma, punto y coma o salto de
    línea). Un solo perfil da una lista de uno."""
    vistos, lista = set(), []
    for trozo in re.split(r"[,;\n]+", str(texto or "")):
        trozo = trozo.strip()
        if trozo and clave(trozo) not in vistos:
            vistos.add(clave(trozo))
            lista.append(trozo)
    return lista


def _resolver_uno(texto, perfiles):
    """(instagram, facebook, de_donde) de un perfil escrito tal cual, sin los campos opcionales."""
    entrada = perfiles.get(clave(texto))
    if entrada is None:  # quizá escribieron el usuario de Instagram de un perfil de la lista
        entrada = next((v for v in perfiles.values() if v["instagram"] and clave(v["instagram"]) == clave(texto)), None)
    if entrada is not None:
        return entrada["instagram"], entrada["facebook"], "lista de perfiles"
    if es_facebook(texto):
        return "", texto, "enlace de Facebook"
    return clave(texto), "", "usuario de Instagram"


def resolver(p, perfiles=None):
    """(instagram, facebook, de_donde) para esta ronda con un solo perfil (los campos opcionales mandan)."""
    perfiles = cargar_perfiles() if perfiles is None else perfiles
    instagram, facebook, origen = _resolver_uno(str(p.get("perfil", "")).strip(), perfiles)
    instagram = clave(p.get("instagram")) or instagram
    facebook = str(p.get("facebook") or "").strip() or facebook
    return instagram, facebook, origen


def resolver_todos(p, perfiles=None):
    """[(perfil, instagram, facebook, de_donde)] en el orden escrito. Con un solo perfil es lo mismo que resolver()."""
    perfiles = cargar_perfiles() if perfiles is None else perfiles
    nombres = lista_perfiles(p.get("perfil", ""))
    if len(nombres) <= 1:
        nombre = nombres[0] if nombres else ""
        return [(nombre, *resolver(dict(p, perfil=nombre), perfiles))]
    return [(nombre, *_resolver_uno(nombre, perfiles)) for nombre in nombres]


def corto(nombre):
    """El perfil para el título de sus etapas: el nombre o usuario, o el enlace de Facebook sin https://www."""
    if es_facebook(nombre):
        return re.sub(r"^(?:https?://)?(?:www\.|m\.)?", "", str(nombre).strip(), flags=re.IGNORECASE)
    return clave(nombre)


def validar(p):
    nombres = lista_perfiles(p.get("perfil", ""))
    if not nombres and not p.get("instagram") and not p.get("facebook"):
        raise ValueError("escribe el perfil de la ronda")
    if len(nombres) > MAX_PERFILES:
        raise ValueError(f"como mucho {MAX_PERFILES} perfiles por ronda")
    if len(nombres) > 1 and (str(p.get("instagram") or "").strip() or str(p.get("facebook") or "").strip()):
        raise ValueError("«Instagram (opcional)» y «Facebook (opcional)» solo valen con un perfil; con varios, "
                         "déjalos vacíos")
    for nombre in ("ronda_instagram", "ronda_facebook", "envio_instagram", "envio_facebook"):
        if not isinstance(p.get(nombre, True), bool):
            raise ValueError(f"{nombre.replace('_', ' ')} debe ser una casilla sí/no")
    if not any(p.get(n, True) for n in ("ronda_instagram", "ronda_facebook", "envio_instagram", "envio_facebook")):
        raise ValueError("marca al menos una etapa")
    numero = p.get("numero_post", 1)
    if isinstance(numero, bool) or not isinstance(numero, int) or not 1 <= numero <= 50:
        raise ValueError("número post debe ser un entero entre 1 y 50")
    vistos = {}
    for nombre, instagram, facebook, _ in resolver_todos(p):
        de = f"«{nombre}»: " if len(nombres) > 1 else ""
        if instagram and not re.fullmatch(r"[a-z0-9._]{1,30}", instagram):
            raise ValueError(f"{de}«{instagram}» no parece un usuario de Instagram")
        if not instagram and not facebook:
            raise ValueError(f"{de}no hay ni Instagram ni Facebook para este perfil")
        if (instagram, facebook) in vistos:
            raise ValueError(f"«{vistos[(instagram, facebook)]}» y «{nombre}» son el mismo perfil; ponlo una sola vez")
        vistos[(instagram, facebook)] = nombre


def _etapas_de_un_perfil(p, instagram, facebook, antes=""):
    sin_ig = "este perfil no tiene Instagram en perfiles_ronda.json"
    sin_fb = "este perfil no tiene Facebook en perfiles_ronda.json"
    lista = []
    if p.get("ronda_instagram", True):
        titulo = f"{antes}Ronda Instagram"
        lista.append({"titulo": titulo, "script": "ronda_instagram.py", "paquete": PAQUETE_INSTAGRAM,
                      "params": {"cuentas": [instagram]}} if instagram else {"titulo": titulo, "omitida": sin_ig})
    if p.get("ronda_facebook", True):
        titulo = f"{antes}Ronda Facebook"
        lista.append({"titulo": titulo, "script": "ronda_facebook.py", "paquete": PAQUETE_FACEBOOK,
                      "params": {"cuentas": [facebook]}} if facebook else {"titulo": titulo, "omitida": sin_fb})
    for red, perfil, paquete, falta in (("Instagram", instagram, PAQUETE_INSTAGRAM, sin_ig),
                                        ("Facebook", facebook, PAQUETE_FACEBOOK, sin_fb)):
        titulo = f"{antes}Envío de mensaje · {red}"
        if p.get(f"envio_{red.lower()}", True):
            lista.append({"titulo": titulo, "script": "envio_de_mensaje.py", "paquete": paquete, "todos_a_la_vez": True,
                          "params": {"red": red, "perfil": perfil, "numero_post": p.get("numero_post", 1)}}
                         if perfil else {"titulo": titulo, "omitida": falta})
    return lista


def etapas(p):
    """Las etapas de cada perfil, uno tras otro. Con varios, cada título lleva delante su perfil («santiago ·
    Ronda Instagram»): el informe de la ronda distingue las etapas por su título."""
    todos = resolver_todos(p)
    varios = len(todos) > 1
    lista = []
    for nombre, instagram, facebook, _ in todos:
        lista.extend(_etapas_de_un_perfil(p, instagram, facebook, f"{corto(nombre)} · " if varios else ""))
    return lista


def ejecutar(tel, p):
    raise NoReintentable("«Ronda completa» se ejecuta por etapas: cierra y vuelve a abrir Login Control para "
                         "que la ventana la reconozca")
