"""Pruebas sin teléfono de _ronda_facebook.py.

Usa las pantallas reales guardadas en .preparacion-pruebas/facebook (elementos y capturas del
18-11-2026) y un Facebook simulado que reacciona a toques, Atrás, deslizamientos y am start.
No toca ningún dispositivo.
"""
import json
import os
import py_compile
import re
import sys
import threading
import types

sys.stdout.reconfigure(encoding="utf-8")
RAIZ = r"C:\Users\DATA\Desktop\Login Control 3.0"
sys.path.insert(0, RAIZ)

from PIL import Image, ImageDraw  # noqa: E402
import core.motor as motor  # noqa: E402
from core.motor import Script, Elemento, NoEncontrado, NoReintentable, Telefono  # noqa: E402

SCRIPTS = os.path.join(RAIZ, "scripts")
FIX = os.path.join(RAIZ, ".preparacion-pruebas", "facebook")
for archivo in ("_ronda_facebook.py", "ronda_facebook.py", "ronda_facebook_prueba.py"):
    py_compile.compile(os.path.join(SCRIPTS, archivo), doraise=True)

mod = Script(os.path.join(SCRIPTS, "_ronda_facebook.py")).modulo
normal = Script(os.path.join(SCRIPTS, "ronda_facebook.py"))
reversible = Script(os.path.join(SCRIPTS, "ronda_facebook_prueba.py"))
resultados = []


def caso(nombre, ok, detalle=""):
    resultados.append((nombre, bool(ok), detalle))


def lanza(fn):
    try:
        fn()
    except Exception as e:  # se devuelve para comprobar su tipo
        return e
    return None


class Reloj:
    def __init__(self):
        self.t = 0.0

    def monotonic(self):
        self.t += 0.05
        return self.t

    def sleep(self, s):
        self.t += max(0.0, s)


reloj = Reloj()
falso_time = types.SimpleNamespace(monotonic=reloj.monotonic, sleep=reloj.sleep)
mod.time = falso_time
motor.time = falso_time


def cargar(nombre):
    with open(os.path.join(FIX, nombre + "_RFCN104YL0H.json"), encoding="utf-8") as f:
        es = json.load(f)
    img = Image.open(os.path.join(FIX, nombre + "_RFCN104YL0H.png")).convert("RGB")
    return es, img


def E(es):
    return [Elemento(e) for e in es]


def buscar(es, patron):
    return next(e for e in E(es) if re.search(patron, e.descripcion))


AZUL = (8, 102, 255)


def pintar_like(img, boton, tipo, color=AZUL):
    """Simula el icono con me gusta: relleno azul (u otro color de reacción)."""
    img = img.copy()
    d = ImageDraw.Draw(img)
    x1, y1, x2, y2 = boton["limites"]
    if tipo == "reel":
        cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
        r = int(min(x2 - x1, y2 - y1) * .3)
        d.rectangle((cx - r, cy - r, cx + r, cy + r), fill=color)
    else:
        d.rectangle((x1 + 4, y1 + 20, x1 + 36, y2 - 20), fill=color)
    return img


# --- 1. Parámetros ---------------------------------------------------------------------------------

def norm(valor):
    try:
        return mod.normalizar_cuenta(valor)
    except ValueError as e:
        return f"ValueError: {e}"


casos_cuenta = {
    "https://www.facebook.com/NASAenEspanol": "nasaenespanol",
    "facebook.com/yahir.acuna/": "yahir.acuna",
    "m.facebook.com/Some.Page": "some.page",
    "https://www.facebook.com/profile.php?id=100012345678901": "100012345678901",
    "https://web.facebook.com/people/Ana-Perez/100099988877766/": "100099988877766",
    "@NASAenEspanol": "nasaenespanol",
    "100012345678901": "100012345678901",
    "fb.com/caro.andrea": "caro.andrea",
    "  ": None,
}
for entrada, esperado in casos_cuenta.items():
    caso(f"cuenta {entrada!r} → {esperado!r}", norm(entrada) == esperado, norm(entrada))
for malo in ("https://www.instagram.com/nasa", "https://www.facebook.com/share/abc123",
             "https://www.facebook.com/nasa/posts/123", "https://www.facebook.com/profile.php",
             "Yahir Acuña", "facebook.com/watch", "https://www.facebook.com/reel/123"):
    caso(f"cuenta rechazada: {malo}", str(norm(malo)).startswith("ValueError"), norm(malo))
caso("lista sin repetir", mod.normalizar_cuentas(["NASA.es", "facebook.com/nasa.es", "", "otra.cuenta"]) == ["nasa.es", "otra.cuenta"])
caso("lista vacía rechazada", isinstance(lanza(lambda: mod.normalizar_cuentas([])), ValueError))
caso("url de número", mod.url_de_perfil("100012345678901") == "https://www.facebook.com/profile.php?id=100012345678901")
caso("url de usuario", mod.url_de_perfil("nasa.es") == "https://www.facebook.com/nasa.es")
caso("cuenta propia se limpia", mod.normalizar_cuenta_propia("  Caro   Andrea ") == "Caro Andrea")

BASE = {**mod.PARAMETROS, "cuentas": ["nasaenespanol"], "pausa_min": 0, "pausa_max": 0}


def valida(**cambios):
    try:
        mod.validar({**BASE, **cambios})
        return "ok"
    except ValueError as e:
        return str(e)


caso("parámetros por defecto (con una cuenta) válidos", valida() == "ok", valida())
caso("compartir debe ser casilla", valida(compartir="sí") != "ok")
caso("bloquear vertical debe ser casilla", valida(bloquear_vertical=1) != "ok")
caso("selección de reels inválida", valida(seleccion_reels="otra") != "ok")
caso("posts a ver fuera de rango", valida(posts_a_ver=31) != "ok")
caso("límite de reel fuera de rango", valida(limite_reel_segundos=5) != "ok")
caso("las dos entradas no muestran revertir_prueba",
     "revertir_prueba" not in normal.parametros and "revertir_prueba" not in reversible.parametros)
caso("entradas con el paquete de Facebook", normal.paquete == reversible.paquete == "com.facebook.katana")
caso("nombres de las entradas", normal.nombre == "Ronda Facebook" and reversible.nombre == "Ronda Facebook (prueba reversible)")

# --- 2. Avisos de bloqueo ---------------------------------------------------------------------------

for aviso in ("Se te bloqueó temporalmente", "You're Temporarily Blocked",
              "Parece que hiciste un uso indebido de esta función al ir demasiado rápido",
              "No puedes usar esta función en este momento", "Confirma tu identidad",
              "Inhabilitamos tu cuenta", "We suspended your account"):
    caso(f"aviso detectado: {aviso}", isinstance(lanza(lambda: mod.revisar_bloqueo(E([{"texto": aviso}]))), mod.Bloqueado))
caso("«Inténtalo de nuevo más tarde» de un video no detiene",
     lanza(lambda: mod.revisar_bloqueo(E([{"texto": "No se puede reproducir. Inténtalo de nuevo más tarde."}]))) is None)
caso("un pie largo con la frase no detiene",
     lanza(lambda: mod.revisar_bloqueo(E([{"descripcion": "x" * 400 + " se te bloqueó temporalmente"}]))) is None)

# --- 3. Pantallas reales: perfil, pestañas, cuadrícula ------------------------------------------------

e04, i04 = cargar("04_pagina_nasa")
e05, i05 = cargar("05_pestana_reels")
e30, i30 = cargar("30_pestana_perfil")
e35, i35 = cargar("35_autor_reels")
caso("nombre de la página NASA", mod.nombre_perfil(E(e04)) == "NASA en español", mod.nombre_perfil(E(e04)))
caso("nombre del perfil propio", mod.nombre_perfil(E(e30)) == "Caro Andrea", mod.nombre_perfil(E(e30)))
caso("nombre del perfil de Yahir", mod.nombre_perfil(E(e35)) == "Yahir Acuña", mod.nombre_perfil(E(e35)))
# Fallo del 20-11-2026 en RFCN200JEDE: perfil en modo profesional, con el nombre a la derecha de la foto
# y la categoría debajo. Antes se tomaba «Digital creator» como nombre y el reel no se reconocía.
with open(os.path.join(FIX, "perfil_profesional_santiago_RFCN200JEDE.json"), encoding="utf-8") as f:
    e_santiago = json.load(f)
caso("perfil profesional: el nombre es «Santiago Alcala», no la categoría",
     mod.nombre_perfil(E(e_santiago)) == "Santiago Alcala", mod.nombre_perfil(E(e_santiago)))
with open(os.path.join(FIX, "reel_santiago_sin_me_gusta_RFCN200JEDE.json"), encoding="utf-8") as f:
    e_reel_santiago = json.load(f)
i_reel_santiago = Image.open(os.path.join(FIX, "reel_santiago_sin_me_gusta_RFCN200JEDE.png")).convert("RGB")
c_santiago = mod.controles_reel(E(e_reel_santiago), "Santiago Alcala")
caso("reel real de Santiago Alcala: se reconoce el autor y su Me gusta", c_santiago["like"] is not None)
caso("reel real de Santiago Alcala: sin me gusta", mod.estado_me_gusta(i_reel_santiago, c_santiago["like"], "reel") is False)
caso("(antes) con «Digital creator» como nombre ese reel no se reconocía",
     isinstance(lanza(lambda: mod.controles_reel(E(e_reel_santiago), "Digital creator")), NoEncontrado))
caso("perfil profesional: tiene sus pestañas (Todo, Reels)", mod.buscar_pestana(E(e_santiago), "primera") is not None
     and mod.buscar_pestana(E(e_santiago), "reels") is not None)
caso("pestaña primera activa en 04", mod.buscar_pestana(E(e04), "primera").activo)
caso("pestaña Reels inactiva en 04", not mod.buscar_pestana(E(e04), "reels").activo)
caso("pestaña Reels activa en 05", mod.buscar_pestana(E(e05), "reels").activo)
c05 = mod.celdas_reel(E(e05), i05.height)
c35 = mod.celdas_reel(E(e35), i35.height)
caso("celdas de reels NASA 1-3", sorted(c05) == [1, 2, 3], sorted(c05))
caso("celdas de reels Yahir 1-3 (recortadas pero visibles)", sorted(c35) == [1, 2, 3], sorted(c35))
caso("se toca el botón de la celda, no la imagen", all(c.get("tocable") for c in c05.values()))
caso("en el inicio no hay perfil ni visor", not mod.hay_perfil_o_visor(E(cargar("29b_inicio_arriba")[0])))
caso("en un perfil sí", mod.hay_perfil_o_visor(E(e04)))
caso("en el visor sí", mod.hay_perfil_o_visor(E(cargar("36_visor_perfil_vertical")[0])))
caso("en la hoja de compartir sí", mod.hay_perfil_o_visor(E(cargar("23_hoja_compartir")[0])))

# --- 4. Visor de reels ------------------------------------------------------------------------------

e36, i36 = cargar("36_visor_perfil_vertical")
e13, i13 = cargar("13_visor_vertical")
e33, i33 = cargar("33_pestana_reels")
e10, i10 = cargar("10_visor_reel")
c = mod.controles_reel(E(e36), "Yahir Acuña")
caso("visor Yahir: Me gusta y Compartir", c["like"]["limites"] == [499, 652, 576, 716] and c["compartir"]["limites"] == [499, 849, 576, 947])
caso("visor Yahir: autor con tildes", "yahir acuna" in mod.autores_reel(E(e36)))
caso("visor de otro autor rechazado", isinstance(lanza(lambda: mod.controles_reel(E(e36), "NASA en español")), NoEncontrado))
ident36 = mod.identidad_reel(E(e36))
caso("identidad del reel = pie + comentarios", ident36[0].startswith("En Sincelejo.. somos") and ident36[1] == "176 comentarios", ident36)
ident13 = mod.identidad_reel(E(e13))
caso("visor a medio deslizar: pie del reel con el autor", ident13[0].startswith("Heliosfera"), ident13)
caso("visor NASA a medio deslizar: controles", mod.controles_reel(E(e13), "NASA en español")["like"]["limites"] == [499, 25, 576, 89])
caso("reel de colaboración: los dos autores", {"yahir acuna", "alcaldia de sincelejo"} <= mod.autores_reel(E(e33)))
caso("mismo reel aunque cambien los comentarios", mod.mismo_reel((ident36[0], "177 comentarios"), ident36))
caso("otro pie es otro reel", not mod.mismo_reel(("Otro pie", "176 comentarios"), ident36))
e65, i65 = cargar("65_en_pausa")
caso("reel en pausa: avance 0.675 y duración 26 s", mod.tiempo_reel(E(e65)) == (.675, 26), mod.tiempo_reel(E(e65)))
caso("reel sin barra a la vista → None", mod.tiempo_reel(E(cargar("57_visor_completo")[0])) is None)
caso("SeekBar sin tiempos: duración None", mod.tiempo_reel(E(e36)) == (0.0, None), mod.tiempo_reel(E(e36)))
caso("SeekBar con texto raro → None", mod.tiempo_reel(E([{"clase": "SeekBar", "texto": "abc", "centro": [1, 1], "limites": [0, 0, 2, 2]}])) is None)
caso("tiempos m:ss y h:mm:ss", mod._segundos("0:26") == 26 and mod._segundos("2:40") == 160 and mod._segundos("1:02:03") == 3723)
punto = mod.punto_del_video(E(e65), "Yahir Acuña")
caso("punto para pausar: en el video, lejos de los botones", punto == (201, 336), punto)
caso("punto para pausar con otro autor → error", isinstance(lanza(lambda: mod.punto_del_video(E(e65), "Otra Persona")), NoEncontrado))
tapado = [dict(e) for e in e65] + [{"descripcion": "Seguir", "tocable": True, "clase": "Button", "centro": [201, 336], "limites": [150, 300, 250, 370]}]
caso("punto para pausar tapado por un botón → no se toca", isinstance(lanza(lambda: mod.punto_del_video(E(tapado), "Yahir Acuña")), NoEncontrado))

# --- 5. Estado del Me gusta -------------------------------------------------------------------------
# Manda la descripción de Facebook; el color del icono solo decide si la descripción es desconocida.
# Las pruebas de color usan «visual»: el mismo botón con una descripción que no dice el estado.

def visual(img, like, tipo):
    return mod.estado_me_gusta(img, Elemento({**like, "descripcion": "Like button"}), tipo)


def con_desc(like, descripcion):
    return Elemento({**like, "descripcion": descripcion})


for nombre_fx, es_fx, img_fx in (("36", e36, i36), ("33", e33, i33), ("13", e13, i13)):
    like = next(e for e in E(es_fx) if e.get("tocable") and mod.BOTON_ME_GUSTA.match(e.descripcion))
    x1, y1, x2, y2 = like["limites"]
    fr = mod._fracciones(img_fx, (x1, y1, x2, y2))
    caso(f"reel {nombre_fx}: sin me gusta", mod.estado_me_gusta(img_fx, like, "reel") is False,
         "azul %.3f color %.3f blanco %.3f" % fr)
    caso(f"reel {nombre_fx}: sin me gusta (solo por el color)", visual(img_fx, like, "reel") is False)
    caso(f"reel {nombre_fx}: con me gusta (azul, por el color)", visual(pintar_like(img_fx, like, "reel"), like, "reel") is True)
    rojo_con_contorno = pintar_like(img_fx, like, "reel", (243, 62, 88))
    def resultado_rojo(img=rojo_con_contorno, like=like):
        try:
            return visual(img, like, "reel")
        except NoEncontrado:
            return "ambiguo"
    caso(f"reel {nombre_fx}: centro rojo nunca cuenta como «sin me gusta»", resultado_rojo() in (True, "ambiguo"),
         resultado_rojo())
    corazon = img_fx.copy()
    ImageDraw.Draw(corazon).rectangle(tuple(like["limites"]), fill=(20, 20, 20))
    corazon = pintar_like(corazon, like, "reel", (243, 62, 88))
    caso(f"reel {nombre_fx}: «Me encanta» (rojo sin contorno) = ya reaccionó", visual(corazon, like, "reel") is True)
    caso(f"reel {nombre_fx}: Facebook dice «sin me gusta» pero se ve azul → no se toca",
         isinstance(lanza(lambda: mod.estado_me_gusta(pintar_like(img_fx, like, "reel"), like, "reel")), NoEncontrado))
e22, i22 = cargar("22_post_normal")
e21, i21 = cargar("21_post_botones")
for nombre_fx, es_fx, img_fx, caja in (("22", e22, i22, [19, 701, 126, 772]), ("21", e21, i21, [19, 604, 143, 674])):
    like = next(e for e in E(es_fx) if e["limites"] == caja)
    caso(f"feed {nombre_fx}: sin me gusta", mod.estado_me_gusta(img_fx, like, "feed") is False,
         "azul %.3f color %.3f blanco %.3f" % mod._fracciones(img_fx, caja))
    caso(f"feed {nombre_fx}: con me gusta (azul, por el color)", visual(pintar_like(img_fx, like, "feed"), like, "feed") is True)
    caso(f"feed {nombre_fx}: con «Me encanta» (rojo, por el color)",
         visual(pintar_like(img_fx, like, "feed", (243, 62, 88)), like, "feed") is True)
like_tapado = next(e for e in E(e22) if e["limites"] == [19, 165, 143, 236])
caso("feed: botón bajo la barra fija es ambiguo por el color",
     isinstance(lanza(lambda: visual(i22, like_tapado, "feed")), NoEncontrado))
caso("feed: ese botón no cuenta como publicación completa (no se tocaría)",
     not any(p["completa"] and p["like"] is not None and p["like"]["limites"] == like_tapado["limites"]
             for p in mod.posts_en_pantalla(E(e22), i22.height, "NASA en español")))

# Fallo del 20-11-2026 (RFCN1040HHA, RFCN104YL0H, RFCN205DNJE, RFCN206RN4B): reel sin me gusta (contorno
# blanco, «Like button. Double tap and hold to react.») sobre un video muy colorido → «estado visual
# ambiguo (azul 0.000, color 0.837, blanco 0.081)» y la cuenta quedaba en error.
like36 = next(e for e in E(e36) if e.get("tocable") and mod.BOTON_ME_GUSTA.match(e.descripcion))
colorido = i36.copy()
d = ImageDraw.Draw(colorido)
lx1, ly1, lx2, ly2 = like36["limites"]
for i, x in enumerate(range(lx1, lx2, 4)):  # franjas de colores vivos, como la ropa y los libros del video
    d.rectangle((x, ly1, x + 3, ly2), fill=((230, 120, 40), (200, 40, 60), (60, 170, 80), (240, 200, 30))[i % 4])
cx, cy = like36.centro
d.ellipse((cx - 16, cy - 16, cx + 16, cy + 16), outline=(255, 255, 255), width=3)  # contorno blanco del icono
fr = mod._fracciones(colorido, like36["limites"])
caso("(antes) ese reel colorido daba «estado visual ambiguo»",
     isinstance(lanza(lambda: visual(colorido, like36, "reel")), NoEncontrado), "azul %.3f color %.3f blanco %.3f" % fr)
SIN_EN = "Like button. Double tap and hold to react."
SIN_ES = 'Botón "Me gusta". Toca dos veces y mantén presionado para reaccionar.'
CON_EN = "Like button, pressed. Double tap and hold to change reaction"
CON_ES = 'Botón "Me gusta", presionado. Toca dos veces y mantén presionado para cambiar la reacción.'
caso("reel colorido sin me gusta (inglés) → sin me gusta", mod.estado_me_gusta(colorido, con_desc(like36, SIN_EN), "reel") is False)
caso("reel colorido sin me gusta (español) → sin me gusta", mod.estado_me_gusta(colorido, con_desc(like36, SIN_ES), "reel") is False)
caso("«Like button, pressed…» → ya tiene me gusta", mod.estado_me_gusta(i36, con_desc(like36, CON_EN), "reel") is True)
caso('«Botón "Me gusta", presionado…» → ya tiene me gusta', mod.estado_me_gusta(i36, con_desc(like36, CON_ES), "reel") is True)
caso("«mantén presionado» del texto sin reacción no se confunde con «presionado»",
     not mod.ME_GUSTA_CON_REACCION.search(SIN_ES) and mod.ME_GUSTA_SIN_REACCION.match(SIN_ES))
caso("me gusta de un comentario: descripción no reconocida → decide el color",
     mod.ME_GUSTA_SIN_REACCION.match("Like button. Double tap and hold to react to the comment.") is None)
seleccionado = Elemento({**like_tapado, "seleccionado": True})
caso("botón marcado como seleccionado = me gusta", mod.estado_me_gusta(i22, seleccionado, "feed") is True)

# --- 6. Publicaciones del perfil -------------------------------------------------------------------

p22 = mod.posts_en_pantalla(E(e22), i22.height, "NASA en español")
caso("22: una publicación con cabecera visible", len(p22) == 1, len(p22))
foto = p22[0]
caso("22: foto propia, sin fijar, completa, no video",
     foto["propia"] and not foto["fijada"] and foto["completa"] and not foto["video"], foto)
caso("22: compartir en la misma barra", foto["compartir"] is not None and foto["compartir"]["limites"] == [241, 701, 385, 772])
caso("22: clave con el pie y las fotos", foto["clave"] is not None)
p21 = mod.posts_en_pantalla(E(e21), i21.height, "NASA en español")
caso("21: la barra sin cabecera encima no se asigna", len(p21) == 1 and p21[0]["fijada"] and p21[0]["video"] and not p21[0]["completa"], p21)
e20, i20 = cargar("20_todo_bajado")
p20 = mod.posts_en_pantalla(E(e20), i20.height, "NASA en español")
caso("20: publicación fijada", len(p20) == 1 and p20[0]["fijada"], p20)
caso("22: con otro nombre no es propia", not mod.posts_en_pantalla(E(e22), i22.height, "Otra Página")[0]["propia"])
p22b = mod.posts_en_pantalla(E(e22), i22.height, "NASA en español")
caso("misma clave en otra lectura", p22b[0]["clave"] == foto["clave"])
movido = [dict(e, limites=[e["limites"][0], e["limites"][1] - 30, e["limites"][2], e["limites"][3] - 30],
               centro=[e["centro"][0], e["centro"][1] - 30]) for e in e22]
caso("misma clave tras desplazar 30 px", mod.posts_en_pantalla(E(movido), i22.height, "NASA en español")[0]["clave"] == foto["clave"])
class Grabadora:
    def __init__(self):
        self.ordenes = []

    def _shell(self, comando):
        self.ordenes.append(comando)

    def pausa(self, *a, **k):
        pass


fijas = ("TabWidget",)
tapada = []
for e in e22:
    e = dict(e)
    if e.get("clase") not in fijas and e["descripcion"] not in ("Atrás",) and e["limites"][1] > 200:
        e["limites"] = [e["limites"][0], e["limites"][1] - 69, e["limites"][2], e["limites"][3] - 69]
        e["centro"] = [e["centro"][0], e["centro"][1] - 69]
    tapada.append(e)
g = Grabadora()
caso("cabecera tapada por la inercia: no se lista", not mod.posts_en_pantalla(E(tapada), i22.height, "NASA en español"))
caso("cabecera tapada: se baja la lista lo justo", mod.destapar_cabecera(g, E(tapada), i22) and g.ordenes == ["input swipe 288 576 288 660 900"],
     g.ordenes)
g = Grabadora()
caso("sin cabecera tapada no se desliza", not mod.destapar_cabecera(g, E(e22), i22) and g.ordenes == [])
g = Grabadora()
cabecera_baja = Elemento({"descripcion": "Más opciones para la publicación de NASA en español", "limites": [509, 800, 576, 867],
                          "centro": [542, 833]})
mod.alinear_cabecera(g, cabecera_baja, i22, E(e22))
caso("alineación lenta y con margen bajo las pestañas (deja la cabecera en ~y=254)",
     g.ordenes == ["input swipe 288 1024 288 478 1706"], g.ordenes)
g = Grabadora()
caso("cabecera ya arriba: no se alinea", not mod.alinear_cabecera(g, foto["cabecera"], i22, E(e22)) and g.ordenes == [])
asa = [{"texto": "", "descripcion": "Edge panels", "id": "trigger_layout_container", "clase": "RelativeLayout",
        "tocable": False, "centro": [565, 500], "limites": [554, 413, 576, 587]},
       {"texto": "", "descripcion": "Edge panels", "id": "trigger_layout", "clase": "FrameLayout",
        "tocable": False, "centro": [572, 500], "limites": [568, 413, 576, 587]}]
caso("el asa «Edge panels» de Samsung no cambia la huella",
     mod.posts_en_pantalla(E(e22 + asa), i22.height, "NASA en español")[0]["clave"] == foto["clave"])
caso("huella corta (autor y texto) igual con o sin la barra", foto["pie"] is not None
     and mod.posts_en_pantalla(E([e for e in e22 if e["limites"][1] < 700]), i22.height, "NASA en español")[0]["pie"] == foto["pie"])

# --- 7. Facebook simulado ------------------------------------------------------------------------------

e38, i38 = cargar("38_hoja_compartir_reel")
e23, i23 = cargar("23_hoja_compartir")
e29, i29 = cargar("29b_inicio_arriba")
e_menu, i_menu = cargar("es22_menu")


def revelar_barra(es, dy=38):
    """El inicio con la barra de arriba a la vista (como tras deslizar hacia abajo)."""
    out = []
    for e in es:
        e = dict(e)
        if e["limites"][3] <= 75:
            e["limites"] = [e["limites"][0], e["limites"][1] + dy, e["limites"][2], e["limites"][3] + dy]
            e["centro"] = [e["centro"][0], e["centro"][1] + dy]
        out.append(e)
    return out
LIKE_REEL = buscar(e13, r'^Botón "Me gusta"')
LIKE_POST = next(e for e in E(e22) if e["limites"] == [19, 701, 126, 772])


def con_seleccion(es, cual):
    """Copia de la pantalla con la pestaña indicada activa."""
    out = []
    for e in es:
        e = dict(e)
        if e.get("clase") == "TabWidget":
            nombre = e["descripcion"].split(",")[0]
            e.pop("seleccionado", None)
            if nombre == cual:
                e["seleccionado"] = True
        out.append(e)
    return out


PELIGROS = []  # deslizamientos que empezaron sobre una barra de botones (abrirían el selector de reacciones)


class FakeAdb:
    def __init__(self, fb):
        self.fb = fb

    def shell(self, serie, comando, timeout=30):
        return self.fb.orden(comando)

    shell_checked = shell

    def text_commands(self, serie, texto):
        return [f"input text {texto}"]

    def screen_size(self, serie):
        return (576, 1280)


class FakeCtrl:
    def __init__(self, fb):
        self.fb, self.adb = fb, FakeAdb(fb)

    def elements(self, serie):
        self.fb.lecturas += 1
        return [dict(e) for e in self.fb.elementos()]

    def screenshot(self, serie):
        return self.fb.imagen(), 1.0

    def label(self, serie):
        return serie

    def ready(self):
        return ["SIM"]


class FakeFB:
    """Facebook simulado con las pantallas guardadas de NASA en español."""

    def __init__(self, like_reel=False, like_post=False):
        self.pantalla = "cerrado"
        self.like = {"reel": like_reel, "feed": like_post}
        self.timeline = 0          # 0: perfil arriba, 1: 20, 2: 21, 3: 22
        self.ordenes, self.toques, self.compartidos = [], [], []
        self.rotacion = {"accelerometer_rotation": "1", "user_rotation": "0"}
        self.lecturas = 0
        self.ctrl = FakeCtrl(self)
        self.hoja_desde = None
        self.aviso = None
        self.revelado = False

    # pantallas
    def elementos(self):
        p = self.pantalla
        if p == "inicio":
            es = revelar_barra(e29) if self.revelado else e29
        elif p == "menu":
            es = e_menu
        elif p == "propio":
            es = e30
        elif p == "perfil":
            es = [e04, cargar("20_todo_bajado")[0], e21, e22][self.timeline]
        elif p == "reels":
            es = e05
        elif p == "visor":
            es = e13
        elif p == "hoja":
            es = e38 if self.hoja_desde == "visor" else e23
        else:
            es = []
        # Como el Facebook real (20-11-2026): con me gusta, el botón dice «…, presionado…».
        puesto = ((p == "visor" and self.like["reel"] and LIKE_REEL)
                  or (p == "perfil" and self.timeline == 3 and self.like["feed"] and LIKE_POST))
        if puesto:
            es = [dict(e, descripcion='Botón "Me gusta", presionado. Toca dos veces y mantén presionado para '
                                      'cambiar la reacción.') if e["limites"] == puesto["limites"] else e for e in es]
        if self.aviso:
            es = list(es) + [{"texto": self.aviso, "descripcion": "", "clase": "TextView", "centro": [288, 600], "limites": [40, 560, 536, 640]}]
        return es

    def imagen(self):
        p = self.pantalla
        if p == "visor":
            return pintar_like(i13, LIKE_REEL, "reel") if self.like["reel"] else i13
        if p == "perfil" and self.timeline == 3:
            return pintar_like(i22, LIKE_POST, "feed") if self.like["feed"] else i22
        if p == "hoja":
            return i38
        return {"inicio": i29, "menu": i_menu, "propio": i30, "reels": i05}.get(p, i04)

    # órdenes de adb
    def orden(self, comando):
        self.ordenes.append(comando)
        m = re.fullmatch(r"settings get system (\w+)", comando)
        if m:
            return self.rotacion.get(m.group(1), "null")
        m = re.fullmatch(r"settings put system (\w+) (\d)", comando)
        if m:
            self.rotacion[m.group(1)] = m.group(2)
            return ""
        if comando.startswith("am force-stop"):
            self.pantalla = "cerrado"
        elif comando.startswith("monkey "):
            self.pantalla, self.revelado = "inicio", False
        elif comando.startswith("am start "):
            self.pantalla, self.timeline = "perfil", 0
        elif comando == "input keyevent 4":
            self.pantalla = {"hoja": self.hoja_desde, "visor": "reels", "reels": "inicio", "perfil": "inicio",
                             "propio": "inicio", "menu": "inicio"}.get(self.pantalla, self.pantalla)
        elif comando.startswith("input swipe "):
            x1, y1, x2, y2 = map(int, comando.split()[2:6])
            for e in map(Elemento, self.elementos()):
                if ((mod.BOTON_ME_GUSTA.match(e.descripcion) or mod.COMPARTIR_POST.match(e.descripcion)
                     or mod.BOTON_DE_BARRA.match(e.descripcion.strip())) and e["limites"][1] <= y1 <= e["limites"][3]):
                    PELIGROS.append((self.pantalla, comando, e.descripcion[:30]))
            if self.pantalla == "perfil" and y2 < y1:
                self.timeline = min(3, self.timeline + 1)
            if self.pantalla == "inicio" and y2 > y1:
                self.revelado = True
        else:
            m = re.fullmatch(r"input tap (\d+) (\d+)", comando)
            if m:
                self.toque(int(m.group(1)), int(m.group(2)))
        return ""

    def toque(self, x, y):
        self.toques.append((self.pantalla, x, y))
        es = [Elemento(e) for e in self.elementos()]
        dentro = [e for e in es if e.get("tocable") and mod._dentro(e, x, y)]
        desc = " | ".join(e.descripcion for e in dentro)
        p = self.pantalla
        if p == "inicio" and any(e.descripcion == "Menú" for e in dentro):
            self.pantalla = "menu"
        elif p == "inicio" and "Perfil, pestaña" in desc:
            self.pantalla = "propio"
        elif p == "perfil" and "Reels, 3 de 4" in desc:
            self.pantalla = "reels"
        elif p == "reels" and "Todo, 1 de 4" in desc:
            self.pantalla, self.timeline = "perfil", 0
        elif p == "reels" and "Reel number 1" in desc:
            self.pantalla = "visor"
        elif p == "visor" and 'Botón "Me gusta"' in desc:
            self.like["reel"] = not self.like["reel"]
        elif p == "visor" and any(e.descripcion.startswith("Compartir,") for e in dentro):
            self.pantalla, self.hoja_desde = "hoja", "visor"
        elif p == "perfil" and self.timeline == 3 and 'Botón "Me gusta"' in desc:
            self.like["feed"] = not self.like["feed"]
        elif p == "perfil" and self.timeline == 3 and 'Botón "Compartir"' in desc:
            self.pantalla, self.hoja_desde = "hoja", "perfil"
        elif p == "hoja" and "Compartir ahora" in desc:
            self.compartidos.append(self.hoja_desde)
            self.pantalla = self.hoja_desde
        elif p == "hoja" and "Enviar a" in desc:
            raise AssertionError("se tocó un envío por Messenger")


def telefono(fb):
    run = types.SimpleNamespace(stop=threading.Event(), emit=lambda *a, **k: None, progreso=lambda *a, **k: None)
    tel = Telefono(fb.ctrl, "SIM", {"capture_dir": os.path.join(os.environ.get("TEMP", "."), "capturas_sim")}, run)
    tel.logs = []
    original = tel.log
    tel.log = lambda texto: (tel.logs.append(str(texto)), original(texto))
    return tel


def correr(fb, **cambios):
    tel = telefono(fb)
    p = {**BASE, "cuenta_propia": "Caro Andrea", **cambios}
    filas = mod.ejecutar(tel, p)
    return tel, filas


# Las rondas simuladas 7a-7n usan las pantallas guardadas del 18-11-2026, con una sola publicación en el perfil:
# su feed se recorre con primera_publicacion(), la función de antes (me gusta y compartir en una publicación, lo
# mismo que hace «Recorrer» con la elegida). «Las más recientes» se prueba en la sección 10, con un feed que se
# desplaza de verdad.
_feed_recientes = mod.feed_recientes
mod.feed_recientes = lambda tel, p, fila, nombre, propia: mod.primera_publicacion(tel, p, fila, nombre, propia)

# 7a. Ronda normal: reel y primera publicación, con compartir.
fb = FakeFB()
tel, filas = correr(fb, revertir_prueba=False)
f = filas[0]
caso("normal: fila correcta", f["estado"] == "correcto" and f["perfil"] == "NASA en español", f)
caso("normal: 2 me gusta y 2 compartidos", f["me gusta"] == 2 and f["compartidos"] == 2 and fb.compartidos == ["visor", "perfil"], (f, fb.compartidos))
caso("normal: los me gusta quedan puestos", fb.like == {"reel": True, "feed": True}, fb.like)
caso("normal: feed hecho", f["feed"] == "hecho", f["feed"])
caso("normal: abre el perfil por su enlace",
     any(o == "am start -a android.intent.action.VIEW -d https://www.facebook.com/nasaenespanol com.facebook.katana" for o in fb.ordenes),
     [o for o in fb.ordenes if o.startswith("am start")])
caso("normal: rotación fijada y restaurada",
     "settings put system user_rotation 0" in fb.ordenes and fb.ordenes[-2:] == ["settings put system user_rotation 0",
                                                                                 "settings put system accelerometer_rotation 1"]
     and fb.rotacion == {"accelerometer_rotation": "1", "user_rotation": "0"}, fb.ordenes[-3:])
caso("normal: se comprobó la cuenta propia", any("Sesión de Facebook confirmada: Caro Andrea" in l for l in tel.logs))
caso("normal: termina fuera del perfil", fb.pantalla == "inicio", fb.pantalla)
caso("normal: ningún toque en Enviar a / Seguir",
     not any(re.search(r"Enviar a|Seguir", d) for d in (" ".join(e.descripcion for e in E(cargar("38_hoja_compartir_reel")[0])
                                                                 if e.get("tocable") and mod._dentro(e, x, y)) for p_, x, y in fb.toques if p_ == "hoja")))

# 7b. Ronda reversible: retira los me gusta y no publica.
fb = FakeFB()
tel, filas = correr(fb, revertir_prueba=True)
f = filas[0]
caso("reversible: fila correcta", f["estado"] == "correcto", f)
caso("reversible: 2 me gusta probados y 2 revertidos", f["me gusta"] == 2 and f["revertidos"] == 2, f)
caso("reversible: no publica nada", fb.compartidos == [] and f["compartidos"] == 0, fb.compartidos)
caso("reversible: abrió y cerró la hoja dos veces", f["notas"].count("hoja de compartir comprobada sin publicar") == 2, f["notas"])
caso("reversible: deja los me gusta como estaban", fb.like == {"reel": False, "feed": False}, fb.like)
caso("reversible: feed probado y revertido", f["feed"] == "probado y revertido", f["feed"])

# 7c. Ya tenía me gusta: no toca nada, tampoco comparte.
fb = FakeFB(like_reel=True, like_post=True)
tel, filas = correr(fb, revertir_prueba=False)
f = filas[0]
caso("ya estaba: sin toques de me gusta ni compartir", f["me gusta"] == 0 and fb.compartidos == [] and fb.like == {"reel": True, "feed": True}, f)
caso("ya estaba: nota del reel", "ya tenía tu me gusta" in f["notas"] and f["feed"] == "ya estaba", f)

# 7d. Sin compartir.
fb = FakeFB()
tel, filas = correr(fb, revertir_prueba=False, compartir=False)
caso("sin compartir: solo me gusta", filas[0]["me gusta"] == 2 and fb.compartidos == [] and not any(p_ == "hoja" for p_, *_ in fb.toques), filas[0])

# 7e. Otra sesión abierta: no hace nada.
fb = FakeFB()
e = lanza(lambda: correr(fb, cuenta_propia="Otra Persona"))
caso("otra sesión: NoReintentable sin interacciones", isinstance(e, NoReintentable) and fb.like == {"reel": False, "feed": False}, e)
caso("otra sesión: rotación restaurada igualmente", fb.rotacion == {"accelerometer_rotation": "1", "user_rotation": "0"}, fb.rotacion)

# 7f. Me gusta que no se confirma: bloqueado, sin repetir el toque.
fb = FakeFB()
fb.toque_original = fb.toque


def toque_sin_efecto(x, y, fb=fb):
    if fb.pantalla == "visor" and mod._dentro(LIKE_REEL, x, y):
        fb.toques.append(("visor", x, y))
        return
    fb.toque_original(x, y)


fb.toque = toque_sin_efecto
tel, filas = correr(fb, revertir_prueba=False)
toques_like = [t for t in fb.toques if t[0] == "visor" and mod._dentro(LIKE_REEL, t[1], t[2])]
caso("sin confirmación: bloqueado", filas[0]["estado"] == "bloqueado", filas[0])
caso("sin confirmación: un solo toque", len(toques_like) == 1, toques_like)
caso("sin confirmación: no compartió", fb.compartidos == [])

# 7g. Aviso de bloqueo tras el toque.
fb = FakeFB()
fb.toque_original = fb.toque


def toque_con_aviso(x, y, fb=fb):
    fb.toque_original(x, y)
    if fb.pantalla == "visor" and mod._dentro(LIKE_REEL, x, y):
        fb.aviso = "Se te bloqueó temporalmente"


fb.toque = toque_con_aviso
tel, filas = correr(fb, revertir_prueba=False)
caso("aviso tras el toque: bloqueado", filas[0]["estado"] == "bloqueado" and fb.compartidos == [], filas[0])
caso("aviso tras el toque: no sale del perfil", fb.pantalla == "visor", fb.pantalla)

# 7h. Hoja de compartir con otra cuenta.
fb = FakeFB()
tel, filas = correr(fb, revertir_prueba=False, cuenta_propia="")  # sin comprobar al inicio
caso("sin cuenta propia: comparte", fb.compartidos == ["visor", "perfil"])
mod_hoja = mod.abrir_hoja_compartir
fb = FakeFB()
fb.pantalla = "visor"
tel = telefono(fb)
e = lanza(lambda: mod.compartir_ahora(tel, buscar(e13, r"^Compartir,"), "Otra Persona"))
caso("hoja con otra cuenta: bloqueado, sin publicar y hoja cerrada",
     isinstance(e, mod.Bloqueado) and fb.compartidos == [] and fb.pantalla == "visor", (e, fb.pantalla))

# 7i. «Compartir ahora» encima de un Enviar a: no se toca.
solapado = [dict(e) for e in e38]
for e_ in solapado:
    if e_["descripcion"].startswith("Enviar a Andres"):
        e_["limites"] = [300, 730, 540, 800]
fb = FakeFB()
fb.pantalla = "visor"
fb.elementos_original = fb.elementos
fb.elementos = lambda fb=fb: solapado if fb.pantalla == "hoja" else fb.elementos_original()
tel = telefono(fb)
e = lanza(lambda: mod.compartir_ahora(tel, buscar(e13, r"^Compartir,"), ""))
caso("Compartir ahora solapado con Enviar a: no se toca", isinstance(e, NoEncontrado) and fb.compartidos == [], e)

# 7j. Reel en horizontal sin bloqueo de rotación.
fb = FakeFB()
fb.imagen_original = fb.imagen
fb.imagen = lambda fb=fb: i10 if fb.pantalla == "visor" else fb.imagen_original()
tel, filas = correr(fb, revertir_prueba=False, bloquear_vertical=False, incluir_feed=False)
caso("reel horizontal: error claro", filas[0]["estado"] == "error" and "horizontal" in filas[0]["notas"], filas[0]["notas"])
caso("sin bloquear vertical: no toca la rotación", not any(o.startswith("settings") for o in fb.ordenes))

# 7k. Detener en mitad: la rotación vuelve.
fb = FakeFB()
tel = telefono(fb)
fb.toque_original = fb.toque


def toque_y_detener(x, y, fb=fb, tel=tel):
    fb.toque_original(x, y)
    if fb.pantalla == "visor":
        tel._run.stop.set()


fb.toque = toque_y_detener
e = lanza(lambda: mod.ejecutar(tel, {**BASE, "revertir_prueba": False}))
caso("detener: excepción Detenido", isinstance(e, motor.Detenido), e)
caso("detener: rotación restaurada", fb.ordenes[-2:] == ["settings put system user_rotation 0",
                                                         "settings put system accelerometer_rotation 1"], fb.ordenes[-3:])

# 7l. Perfil no disponible.
fb = FakeFB()
fb.elementos_original = fb.elementos
fb.elementos = lambda fb=fb: ([{"texto": "Este contenido no está disponible en este momento", "descripcion": "",
                                "clase": "TextView", "centro": [288, 600], "limites": [40, 560, 536, 640]}]
                               if fb.pantalla == "perfil" else fb.elementos_original())
tel, filas = correr(fb, revertir_prueba=False, cuentas=["perfil.borrado", "otro.perfil"])
caso("perfil no disponible: error y sigue con la siguiente", [x["estado"] for x in filas] == ["error", "error"]
     and "no está disponible" in filas[0]["notas"], [x["notas"] for x in filas])

# 7m. Atrás no sale del perfil anterior: no se abre otro encima.
fb = FakeFB()
fb.pantalla = "perfil"
fb.orden_original = fb.orden
fb.orden = lambda comando, fb=fb: "" if comando == "input keyevent 4" else fb.orden_original(comando)
fb.ctrl.adb.fb = fb
tel = telefono(fb)
e = lanza(lambda: mod.abrir_perfil(tel, "otra.cuenta"))
caso("perfil anterior atascado: no abre otro encima", isinstance(e, NoEncontrado) and "perfil anterior" in str(e)
     and not any(o.startswith("am start") for o in fb.ordenes), e)

# 7o. El enlace deja Facebook en su inicio (RFCN206SPWB, 20-11-2026): se envía una vez más.
def facebook_tozudo(veces_que_ignora):
    fb = FakeFB()
    fb.pantalla = "inicio"
    fb.orden_original = fb.orden
    fb.envios = 0

    def orden(comando, fb=fb):
        if comando.startswith("am start "):
            fb.envios += 1
            if fb.envios <= veces_que_ignora:
                fb.ordenes.append(comando)
                return ""  # Facebook se queda en el inicio
        return fb.orden_original(comando)
    fb.orden = orden
    fb.ctrl.adb.fb = fb
    return fb


caso("en el inicio de Facebook se reconoce el inicio", mod.en_inicio(E(e29)))
caso("en un perfil no cuenta como inicio", not mod.en_inicio(E(e04)))
fb = facebook_tozudo(1)
try:
    nombre = mod.abrir_perfil(telefono(fb), "nasaenespanol")
except Exception as ex:  # se informa abajo
    nombre = ex
caso("enlace ignorado una vez: se reenvía y abre el perfil", nombre == "NASA en español" and fb.envios == 2, (nombre, fb.envios))
fb = facebook_tozudo(99)
e = lanza(lambda: mod.abrir_perfil(telefono(fb), "nasaenespanol"))
caso("enlace siempre ignorado: error tras un solo reenvío", isinstance(e, NoEncontrado) and fb.envios == 2, (e, fb.envios))

# 7n. Ningún deslizamiento empezó sobre una barra de botones en todas las rondas simuladas.
caso("ningún deslizamiento empieza sobre Me gusta, Compartir o Comentar", PELIGROS == [], PELIGROS[:3])
con_like_abajo = [dict(e) for e in e22] + [{"descripcion": 'Botón "Me gusta". Toca dos veces', "tocable": True,
                                            "clase": "Button", "centro": [81, 1030], "limites": [19, 1000, 143, 1060]}]
caso("inicio de deslizamiento: evita la franja de un Me gusta", mod.inicio_de_deslizamiento(E(con_like_abajo), i22, (.8, .75)) == (288, 960),
     mod.inicio_de_deslizamiento(E(con_like_abajo), i22, (.8, .75)))
todo_botones = [{"descripcion": 'Botón "Me gusta"', "tocable": True, "clase": "Button", "centro": [288, 640],
                 "limites": [0, 0, 576, 1280]}]
caso("sin sitio libre: no se desliza", isinstance(lanza(lambda: mod.inicio_de_deslizamiento(E(todo_botones), i22, (.8, .5))), NoEncontrado))
mod.feed_recientes = _feed_recientes

# --- 8. Ver reel completo ------------------------------------------------------------------------------


CONTROLES_PAUSA = ("Reproducir", "Retroceder 5 segundos", "Avanzar 5 segundos")
PIE_65 = next(e["descripcion"] for e in e65 if e["descripcion"].startswith("En Sincelejo.. somos") and e.get("clase") == "ViewGroup")
MARCO_65 = next(Elemento(e) for e in e65 if e["descripcion"] == "Toca para mostrar los controles de video")
REPRODUCIR_65 = next(Elemento(e) for e in e65 if e["descripcion"] == "Reproducir")


class FakePlayer:
    """Reproductor simulado: avanza con el reloj, se pausa al tocar el video y muestra la barra en pausa."""

    def __init__(self, duracion=26, inicio=.1, avanza=False, atasco=False):
        self.duracion, self.avanza, self.atasco = duracion, avanza, atasco
        self.pos, self.t_ref, self.jugando = inicio, reloj.t, True
        self.otro = False
        self.ordenes, self.toques, self.lecturas = [], [], 0
        self.ctrl = FakeCtrl(self)

    def avance(self):
        if not self.jugando or self.atasco:
            return self.pos
        p = self.pos + (reloj.t - self.t_ref) / self.duracion
        if p >= 1 and self.avanza and not self.otro:
            self.otro, self.pos, self.t_ref = True, 0.0, reloj.t
            return 0.0
        return p % 1

    def elementos(self):
        p = self.avance()
        es = []
        for e in e65:
            e = dict(e)
            if not self.jugando:
                pass
            elif e.get("clase") in ("SeekBar", "TextView") and e["limites"][1] > 1000 or e["descripcion"] in CONTROLES_PAUSA:
                continue
            if e.get("clase") == "SeekBar":
                e["texto"] = f"{p * 1000:.1f}"
            if e.get("clase") == "TextView" and e["texto"] == "0:17":
                s = int(p * self.duracion)
                e["texto"] = f"{s // 60}:{s % 60:02d}"
            if e.get("clase") == "TextView" and e["texto"] == "0:26":
                e["texto"] = f"{self.duracion // 60}:{self.duracion % 60:02d}"
            if self.otro and e["descripcion"] == PIE_65:
                e["descripcion"] = "Otro reel del autor"
            es.append(e)
        return es

    def imagen(self):
        return i65

    def orden(self, comando):
        self.ordenes.append(comando)
        m = re.fullmatch(r"input tap (\d+) (\d+)", comando)
        if m:
            x, y = int(m.group(1)), int(m.group(2))
            self.toques.append((x, y, self.jugando))
            if self.jugando and mod._dentro(MARCO_65, x, y):
                self.pos, self.jugando = self.avance(), False
            elif not self.jugando and mod._dentro(REPRODUCIR_65, x, y):
                self.t_ref, self.jugando = reloj.t, True
        elif comando.startswith("input swipe ") and self.otro:
            y1, y2 = int(comando.split()[3]), int(comando.split()[5])
            if y2 > y1:
                self.otro, self.pos, self.t_ref, self.jugando = False, 0.0, reloj.t, True
        return ""


def ver(limite=600, **kw):
    fp = FakePlayer(**kw)
    tel = telefono(fp)
    fila = {"reels completos": 0}
    e = lanza(lambda: mod.ver_completo(tel, {"limite_reel_segundos": limite}, fila, "Yahir Acuña",
                                       mod.identidad_reel(E(e65))))
    return e, fila, fp, reloj.t


t0 = reloj.t
e, fila, fp, t1 = ver(duracion=26, inicio=.0)
caso("completo desde el principio: una vuelta y queda en pausa", e is None and fila["reels completos"] == 1 and not fp.jugando, e)
caso("completo desde el principio: dura una vuelta (~26 s)", 26 <= t1 - t0 <= 40, round(t1 - t0, 1))
t0 = reloj.t
e, fila, fp, t1 = ver(duracion=26, inicio=.3)
caso("empezado: hasta el final y una vuelta más", e is None and fila["reels completos"] == 1 and 44 <= t1 - t0 <= 60, (e, round(t1 - t0, 1)))
caso("solo se tocan el video y Reproducir", all(mod._dentro(MARCO_65, x, y) for x, y, _ in fp.toques), fp.toques)
e, fila, fp, _ = ver(duracion=3, inicio=.0)
caso("reel de 3 s", e is None and fila["reels completos"] == 1, e)
e, fila, fp, _ = ver(duracion=160, inicio=.01)
caso("reel de 2:40", e is None and fila["reels completos"] == 1, e)
e, fila, fp, _ = ver(duracion=26, inicio=.0, avanza=True)
caso("pasó solo al siguiente al terminar → vuelve, confirma y pausa", e is None and not fp.otro and not fp.jugando
     and any(o.startswith("input swipe") for o in fp.ordenes), e)
e, fila, fp, _ = ver(duracion=26, inicio=.0, atasco=True)
caso("reel que no avanza → error sin conexión", isinstance(e, NoEncontrado) and "no avanza" in str(e), e)
e, fila, fp, _ = ver(duracion=700, inicio=.0, limite=600)
caso("reel más largo que el límite → error antes de esperar", isinstance(e, NoEncontrado) and "límite" in str(e) and len(fp.toques) == 1, e)

# --- 9. Facebook en inglés (RFCN801VW9A) y botones de Android --------------------------------------------


def cargar_en(nombre):
    with open(os.path.join(FIX, nombre + "_RFCN801VW9A.json"), encoding="utf-8") as f:
        es = json.load(f)
    return es, Image.open(os.path.join(FIX, nombre + "_RFCN801VW9A.png")).convert("RGB")


en09, ien09 = cargar_en("en09_perfil_nasa")
caso("EN perfil: nombre", mod.nombre_perfil(E(en09)) == "NASA en español", mod.nombre_perfil(E(en09)))
caso("EN perfil: pestaña All activa", mod.buscar_pestana(E(en09), "primera").descripcion == "All, 1 of 4")
caso("EN perfil: pestaña Reels", mod.buscar_pestana(E(en09), "reels").descripcion == "Reels, 3 of 4")
en08, _ = cargar_en("en08_resultados")
caso("EN resultados de búsqueda: no son un perfil", mod.buscar_pestana(E(en08), "primera") is None
     and not mod.hay_perfil_o_visor(E(en08)))
es_busqueda = cargar("52_tras_reciente")[0]
caso("ES resultados de búsqueda: no son un perfil", mod.buscar_pestana(E(es_busqueda), "primera") is None)
en10, ien10 = cargar_en("en10_reels")
caso("EN celdas de reels 1-3", sorted(mod.celdas_reel(E(en10), ien10.height)) == [1, 2, 3])
en11, ien11 = cargar_en("en11_visor")
c_en = mod.controles_reel(E(en11), "NASA en español")
caso("EN visor: Like y Share", c_en["like"].descripcion.startswith("Like button") and c_en["compartir"].descripcion == "Share, 16 shares")
caso("EN visor: autor por «View X's reels»", "nasa en espanol" in mod.autores_reel(E(en11)))
caso("EN visor: identidad", mod.identidad_reel(E(en11))[0].startswith("Heliosfera") and mod.identidad_reel(E(en11))[1] == "2 comments",
     mod.identidad_reel(E(en11)))
caso("EN visor: punto para pausar", mod.punto_del_video(E(en11), "NASA en español") == (201, 354), mod.punto_del_video(E(en11), "NASA en español"))
caso("EN visor: es visor", mod.hay_perfil_o_visor(E(en11)))
caso("EN visor: Me gusta sin poner", mod.estado_me_gusta(ien11, c_en["like"], "reel") is False)
en12, _ = cargar_en("en12_pausa")
caso("EN pausa: barra 0.287 y 58 s", mod.tiempo_reel(E(en12)) == (.287, 58), mod.tiempo_reel(E(en12)))
caso("EN pausa: botón Play", any(e.get("tocable") and mod.REPRODUCIR.match(e.descripcion) for e in E(en12)))
en14, _ = cargar_en("en14_hoja_compartir")
ahora_en = [e for e in E(en14) if e.get("tocable") and mod.COMPARTIR_AHORA.match(e.descripcion)]
caso("EN hoja: un único Share now, fuera de los Send to", len(ahora_en) == 1 and not any(
    mod.ENVIAR_A.match(e.descripcion) and mod._dentro(e, *ahora_en[0].centro) for e in E(en14)))
caso("EN hoja: muestra la cuenta", any(mod._plano(e.texto) == mod._plano("Ana Mileth Contreras") for e in E(en14)))
caso("EN hoja: cuenta como hoja abierta", mod.hay_perfil_o_visor(E(en14)))
en18, ien18 = cargar_en("en18_posts")
p_en = mod.posts_en_pantalla(E(en18), ien18.height, "NASA en español")
caso("EN publicaciones: «More options for X’s post»; la fijada (reel) entera y la siguiente sin barra a la vista",
     len(p_en) == 2 and p_en[0]["propia"] and p_en[0]["fijada"] and p_en[0]["video"] and p_en[0]["completa"]
     and p_en[0]["compartir"] is not None and p_en[1]["propia"] and not p_en[1]["fijada"] and not p_en[1]["completa"], p_en)
otros_contadores = []
for e in en18:
    e = dict(e)
    if e["descripcion"].endswith("469,599 views"):
        e["descripcion"] = "3.6K reactions, 97 comments, 340 shares, 470,112 views"
    if e["descripcion"] in ("3.5K reactions", "96 comments", "336 shares"):
        e["descripcion"] = {"3.5K reactions": "3.6K reactions", "96 comments": "97 comments", "336 shares": "340 shares"}[e["descripcion"]]
    otros_contadores.append(e)
caso("EN: la huella no cambia cuando suben los contadores",
     mod.posts_en_pantalla(E(otros_contadores), ien18.height, "NASA en español")[0]["clave"] == p_en[0]["clave"])
caso("contadores reconocidos", all(mod.CONTADOR.match(t) for t in (
    "6.1K reactions, 281 comments, 889 shares, 568,768 views", "281 comments", "889 shares", "568K views",
    "2,899 reacciones", "176 comentarios", "Compartir, 121 veces compartido".split(", ")[1], "5.3 thousand plays")))
caso("un pie con la palabra comments no es contador", not mod.CONTADOR.match("Leave your comments below"))
en04, _ = cargar_en("en04_perfil_propio")
cuenta_en = next((mod.CUENTA_MENU.match(e.descripcion).group("nombre") for e in E(en04) if mod.CUENTA_MENU.match(e.descripcion)), None)
caso("EN menú: nombre de la cuenta", cuenta_en == "Ana Mileth Contreras", cuenta_en)
cuenta_es = next((mod.CUENTA_MENU.match(e.descripcion).group("nombre") for e in E(e_menu) if mod.CUENTA_MENU.match(e.descripcion)), None)
caso("ES menú: nombre de la cuenta", cuenta_es == "Caro Andrea", cuenta_es)
en03, ien03 = cargar_en("en03_perfil_propio")
caso("EN inicio reconocido (Home, tab 1 of 6 / Menu)", any(mod.INICIO_APP.match(e.descripcion) or mod.MENU_APP.match(e.descripcion) for e in E(en03)))
caso("botones de Android desde y=1203", mod.fondo_util(E(en03), ien03.height) == 1203)
tab_perfil_en = next(e for e in E(en03) if e.descripcion == "Profile, tab 6 of 6")
caso("pestaña Profile bajo los botones de Android: se toca su franja visible",
     mod.centro_visible(tab_perfil_en, E(en03), ien03.height) == (528, 1196), mod.centro_visible(tab_perfil_en, E(en03), ien03.height))
bajo = [dict(e) for e in en10] + [{"descripcion": "Reel number 4, 1 thousand plays", "tocable": True, "clase": "Button",
                                   "centro": [96, 1215], "limites": [0, 1150, 192, 1280]},
                                  {"descripcion": "Reel number 5, 1 thousand plays", "tocable": True, "clase": "Button",
                                   "centro": [288, 1140], "limites": [192, 1000, 384, 1280]}]
bajo += [e for e in en03 if e.get("id") in mod.SISTEMA_NAVEGACION]
c_bajo = mod.celdas_reel(E(bajo), 1280)
# Pantalla fija (crear_fixture_barra.py): la publicación con su fila de botones bajo la barra
# flotante real «Follow / Call now», en la posición medida el 18-11-2026.
with open(os.path.join(FIX, "en40_barra_flotante_RFCN801VW9A.json"), encoding="utf-8") as f:
    barra = json.load(f)
ibarra = Image.new("RGB", (576, 1280), "white")
es_barra = E(barra)
p_barra = mod.posts_en_pantalla(es_barra, ibarra.height, "NASA en español")
caso("barra flotante «Follow / Call now» encima de los botones: la publicación no cuenta como entera",
     len(p_barra) == 1 and p_barra[0]["like"] is not None and not p_barra[0]["completa"], p_barra)
caso("el Me gusta tapado por «Follow» se detecta", mod.tapado(p_barra[0]["like"], es_barra))
sin_barra = [e for e in barra if e.get("descripcion") not in ("Follow", "Call now")]
p_sin = mod.posts_en_pantalla(E(sin_barra), ibarra.height, "NASA en español")
caso("sin la barra flotante, la misma publicación sí está entera", p_sin and p_sin[0]["completa"], p_sin)
caso("el video de fondo del reel no tapa sus botones", not mod.tapado(c_en["like"], E(en11)))
caso("celda casi oculta por los botones de Android: no se abre", 4 not in c_bajo)
caso("celda en parte bajo los botones: se toca su parte visible", c_bajo[5].centro == (288, 1101), c_bajo.get(5))

# --- 10. Feed «Las más recientes (me gusta a cada una)» y mejoras traídas de Instagram, 24-11-2026 ---------
# Con «Primera publicación» solo se miraba la primera publicación y, si era un reel o un video, quedaba «saltado
# (reel o video)» aunque posts_a_ver valiera 5. Pantallas reales: pestaña Todo del perfil de Ana Mileth Contreras
# en RFCN809KCBJ (24-11-2026, solo leyendo y deslizando).
FEEDFB = os.path.join(RAIZ, ".preparacion-pruebas", "facebook_feed")
ANA = "Ana Mileth Contreras"


def cargar_ana(paso):
    with open(os.path.join(FEEDFB, f"ana_{paso:02d}_RFCN809KCBJ.json"), encoding="utf-8") as f:
        es = json.load(f)
    return E(es), Image.open(os.path.join(FEEDFB, f"ana_{paso:02d}_RFCN809KCBJ.png")).convert("RGB")


RECORRER = "Recorrer y elegir al azar"
caso("«Las más recientes» es la opción por defecto y «Primera publicación» ya no sale en la lista",
     normal.parametros["seleccion_posts"] == mod.FEED_RECIENTES
     and normal.opciones["seleccion_posts"] == reversible.opciones["seleccion_posts"] == (mod.FEED_RECIENTES, RECORRER))
caso("una configuración guardada con «Primera publicación» sigue siendo válida",
     valida(seleccion_posts="Primera publicación") == "ok" and valida(seleccion_posts=mod.FEED_RECIENTES, posts_a_ver=20) == "ok")
caso("una opción inventada sigue sin valer", valida(seleccion_posts="Todas") != "ok")

es_a, img_a = cargar_ana(5)
pa = mod.publicaciones_feed(es_a, img_a.height, ANA)
caso("Ana 05: una publicación con la cabecera entera (la de abajo, cortada, no cuenta)",
     len(pa) == 1 and pa[0]["propia"] and pa[0]["completa"] and pa[0]["like"]["limites"] == [19, 1047, 70, 1118]
     and any(t.startswith("# oct") for t in pa[0]["firma"]) and pa[0]["media"] == "Imagen del enlace compartido", pa)
recortado = [Elemento(dict(e, limites=[e["limites"][0], e["limites"][1], e["limites"][2], e["limites"][1] + 47]))
             if e["limites"][1] == 1047 and e["limites"][3] == 1118 else e for e in es_a]
caso("Me gusta recortado por abajo (73x47, visto en vivo el 24-11-2026) → la publicación no está completa",
     not mod.publicaciones_feed(recortado, img_a.height, ANA)[0]["completa"])
caso("Ana 05: el Me gusta del timeline («…reaccionar al comentario.») sin me gusta, leído por el color",
     mod.estado_me_gusta(img_a, pa[0]["like"], "feed") is False)
es_b, img_b = cargar_ana(6)
pb = mod.publicaciones_feed(es_b, img_b.height, ANA)
caso("Ana 06: la publicación siguiente (mismo enlace de Spotify, otro día) es otra",
     len(pb) == 1 and not mod.misma_publicacion(pa[0], pb[0]) and pb[0]["media"] == pa[0]["media"], pb)
FOTO_ANA, NOMBRE_ANA = "foto del perfil de ana mileth contreras", "ana mileth contreras"
caso("la cabecera se reconoce aunque avance la hora («5 h» → «6 h») o le falte abajo la fecha",
     mod.misma_publicacion({"firma": (FOTO_ANA, NOMBRE_ANA, "# h"), "media": None},
                           {"firma": (FOTO_ANA, NOMBRE_ANA, "# h"), "media": "Reel"})
     and mod.misma_publicacion({"firma": (FOTO_ANA, NOMBRE_ANA), "media": None},
                               {"firma": (FOTO_ANA, NOMBRE_ANA, "# oct•compartido con"), "media": "Reel"})
     and not mod.misma_publicacion({"firma": (FOTO_ANA, NOMBRE_ANA, "# h"), "media": "Reel"},
                                   {"firma": (FOTO_ANA, NOMBRE_ANA, "# h"), "media": "Foto"})
     and not mod.misma_publicacion({"firma": (FOTO_ANA, NOMBRE_ANA, "# oct"), "media": None},
                                   {"firma": (FOTO_ANA, NOMBRE_ANA, "# sept"), "media": None}))
caso("la cabecera cortada (70x24) no cuenta como entera; la normal (70x66) sí",
     mod.publicaciones_feed(es_a, img_a.height, ANA)[0]["cabecera_entera"]
     and not any(q["cabecera_entera"] for q in mod.posts_en_pantalla(es_a, img_a.height, ANA)[1:]))
es_c, img_c = cargar_ana(8)
pc = mod.publicaciones_feed(es_c, img_c.height, ANA)
caso("Ana 08: lo que escribe otra persona en su perfil («Tony Mercado Martinez ▶ Ana») no es suyo",
     len(pc) == 1 and not pc[0]["propia"] and pc[0]["autor"] == "Tony Mercado Martinez", pc)
es_d, img_d = cargar_ana(4)
pd = mod.publicaciones_feed(es_d, img_d.height, ANA)
caso("Ana 04: reel compartido con la cabecera abajo y su Me gusta aún sin ver → no está completa",
     len(pd) == 1 and pd[0]["propia"] and not pd[0]["completa"], pd)
sobre = {n: mod._sobre_boton(es_a, x, y, 576, 1280) for n, (x, y) in
         {"me gusta": (44, 1082), "comentar": (116, 1082), "nombre": (200, 317), "imagen": (288, 700)}.items()}
caso("deslizar: nunca empieza sobre Me gusta, Comentar ni el nombre; sí sobre la imagen",
     sobre == {"me gusta": True, "comentar": True, "nombre": True, "imagen": False}, sobre)


class FakeFeedFB:
    """Pestaña Todo de un perfil que se desplaza de verdad: datos del perfil arriba y luego publicaciones con su
    cabecera, su foto/reel/texto y su barra de botones, recortadas como uiautomator (bajo la barra de arriba y en
    y=1148). Las pestañas se quedan pegadas bajo la barra. Solo admite tocar Me gusta y deslizar."""

    SIN = 'Botón "Me gusta". Toca dos veces y mantén presionado para reaccionar al comentario.'
    CON = 'Botón "Me gusta", presionado. Toca dos veces y mantén presionado para cambiar la reacción.'

    def __init__(self, posts, inercia=0.0, slop=0):
        self.posts, self.inercia, self.slop = posts, inercia, slop
        self.offset, self.lecturas, self.efecto = 0, 0, True
        self.ordenes, self.tocados, self.mal = [], [], []
        self.ctrl = FakeCtrl(self)
        y = 1200
        for i, q in enumerate(posts):
            q.setdefault("autor", ANA)
            q.setdefault("liked", False)
            q.setdefault("alto", 600)
            q.setdefault("tipo", ("foto", "reel", "texto")[i % 3])
            q.setdefault("nombre", f"p{i + 1}")
            q.setdefault("fecha", f"{i + 1} d")
            q["y"] = y
            y += 102 + q["alto"] + 70 + 12
        self.maximo = max(0, y + 40 - 1148)

    def partes(self, q):
        y, a = q["y"] - self.offset, q["autor"]
        b = y + 102 + q["alto"]
        fecha = f"{q['fecha']}•Compartido con: Amigos de Ana Mileth"
        media = q.get("igual") or {"foto": f"Puede ser una imagen de {q['nombre']}", "reel": "Reel",
                                   "texto": f"Texto de {q['nombre']}"}[q["tipo"]]
        out = [("ViewGroup", "", "", (0, y, 576, y + 102), True),
               ("ImageView", f"Foto del perfil de {a}", "", (19, y + 19, 83, y + 83), True),
               ("ViewGroup", a, a, (96, y + 19, 496, y + 49), False),
               ("Button", "", a, (96, y + 19, 340, y + 49), True),
               ("ViewGroup", fecha, fecha, (96, y + 56, 176, y + 78), False),
               ("Button", f"Más opciones para la publicación de {a}", "", (509, y, 576, y + 66), True)]
        if q.get("fijada"):
            out.append(("ImageView", "Publicación fijada", "", (180, y + 56, 200, y + 78), False))
        out.append(("Button" if q["tipo"] == "reel" else "ViewGroup", media, "", (0, y + 102, 576, b), True))
        if q["tipo"] == "reel":
            out.append(("Button", "Reactivar sonido", "", (486, y + 106, 557, y + 177), True))
        out += [("ViewGroup", "", "", (19, b, 557, b + 70), True),
                ("Button", self.CON if q["liked"] else self.SIN, "", (19, b, 70, b + 70), True),
                ("Button", "Comentar", "", (70, b, 141, b + 70), True),
                ("Button", 'Botón "Compartir". Toca dos veces para compartir la publicación.' if a == ANA else "Enviar",
                 "", (141, b, 211, b + 70), True)]
        return out

    @staticmethod
    def elemento(clase, desc, texto, rect, tocable):
        x1, y1, x2, y2 = rect
        y1, y2 = max(y1, 115), min(y2, 1148)
        if y2 <= y1:
            return None
        return {"texto": texto, "descripcion": desc, "id": "", "clase": clase, "tocable": tocable,
                "limites": [x1, y1, x2, y2], "centro": [(x1 + x2) // 2, (y1 + y2) // 2]}

    def rect_like(self, q):
        e = self.elemento(*self.partes(q)[-3])
        return e and e["limites"]

    def elementos(self):
        o = self.offset
        fijos = [("Button", "Foto del perfil", "", (150, 167 - o, 426, 442 - o), False),
                 ("Button", "", ANA, (101, 455 - o, 466, 499 - o), True),
                 ("ViewGroup", "Datos personales", "Datos personales", (19, 923 - o, 233, 956 - o), False),
                 ("Button", "Ubicación,   Sincelejo", "", (0, 969 - o, 576, 1039 - o), True),
                 ("Button", "Ciudad de origen,   Sincelejo", "", (0, 1039 - o, 576, 1109 - o), True)]
        es = [e for e in (self.elemento(*x) for x in fijos) if e]
        for q in self.posts:
            es += [e for e in (self.elemento(*x) for x in self.partes(q)) if e]
        yt = max(122, 827 - o)  # pestañas: se quedan pegadas bajo la barra de arriba
        for i, (nombre, x1, x2) in enumerate((("Todo", 19, 111), ("Fotos", 124, 224), ("Reels", 237, 334))):
            es.append({"texto": "", "descripcion": f"{nombre}, {i + 1} de 3", "id": "", "clase": "TabWidget",
                       "tocable": True, "limites": [x1, yt, x2, yt + 57], "centro": [(x1 + x2) // 2, yt + 28],
                       **({"seleccionado": True} if i == 0 else {})})
        es += [{"texto": "", "descripcion": "Atrás", "id": "(name removed)", "clase": "ImageView", "tocable": True,
                "limites": [0, 45, 77, 115], "centro": [38, 80]},
               {"texto": ANA, "descripcion": ANA, "id": "", "clase": "ViewGroup", "tocable": False,
                "limites": [86, 70, 343, 90], "centro": [214, 80]}]
        return es

    def imagen(self):
        img = Image.new("RGB", (576, 1280), "white")
        d = ImageDraw.Draw(img)
        yb = 115 + (-self.offset) % (1148 - 115 - 60)  # franja oscura que sube con la lista
        d.rectangle((0, yb, 576, yb + 60), fill=(30, 30, 30))
        for q in self.posts:
            r = self.rect_like(q)
            if r and q.get("dudoso"):  # un poco de color dentro del icono: ni gris ni azul
                cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
                d.rectangle((cx - 3, cy - 5, cx + 3, cy + 4), fill=(230, 120, 40))
        return img

    def orden(self, comando):
        self.ordenes.append(comando)
        m = re.fullmatch(r"input tap (\d+) (\d+)", comando)
        if m:
            x, y = int(m.group(1)), int(m.group(2))
            for q in self.posts:
                r = self.rect_like(q)
                if r and r[0] <= x <= r[2] and r[1] <= y <= r[3]:
                    self.tocados.append(q["nombre"])
                    if self.efecto:
                        q["liked"] = not q["liked"]
                    return ""
            self.mal.append(("toque fuera de un Me gusta", x, y))
            return ""
        m = re.fullmatch(r"input swipe (\d+) (\d+) (\d+) (\d+) (\d+)", comando)
        if not m:
            self.mal.append(("orden no prevista", comando))
            return ""
        x1, y1, x2, y2, ms = (int(v) for v in m.groups())
        for e in map(Elemento, self.elementos()):
            d = e.descripcion
            if ((mod.BOTON_ME_GUSTA.match(d) or mod.COMPARTIR_POST.match(d) or mod.BOTON_DE_BARRA.match(d) or d == "Enviar")
                    and e["limites"][1] <= y1 <= e["limites"][3]):
                self.mal.append(("deslizamiento en la franja de una barra de botones", d[:20], y1))
            if (e.get("clase") in ("Button", "ImageView") and e["limites"][2] - e["limites"][0] < 576 * .6
                    and mod._dentro(e, x1, y1)):
                self.mal.append(("deslizamiento que empieza sobre un botón", d[:20] or e.texto, x1, y1))
        if abs(y1 - y2) < 1280 * mod.DESLIZAR_MINIMO:
            self.mal.append(("gesto tan corto que parece un toque", y1, y2))
        inercia = self.inercia() if callable(self.inercia) else self.inercia
        recorrido = max(0, abs(y1 - y2) - self.slop) * (1 + inercia)
        self.offset = int(max(0, min(self.maximo, self.offset + (recorrido if y1 > y2 else -recorrido))))
        return ""


def correr_feed(posts, n, inercia=0.0, revertir=False, slop=0, seleccion=None, efecto=True):
    fb = FakeFeedFB(posts, inercia, slop)
    fb.efecto = efecto
    tel = telefono(fb)
    fila = {"cuenta": "ana", "perfil": ANA, "estado": "correcto", "reels revisados": 0, "reels completos": 0,
            "me gusta": 0, "compartidos": 0, "revertidos": 0, "feed": "", "notas": ""}
    p = {**BASE, "revertir_prueba": revertir, "posts_a_ver": n, "seleccion_posts": seleccion or mod.FEED_RECIENTES}
    e = lanza(lambda: mod.ronda_feed(tel, p, fila, ANA, ""))
    return fb, fila, e


def mezcla(k=8):
    return [{"alto": (600, 900, 260)[i % 3]} for i in range(k)]


fb, f, e = correr_feed(mezcla(8), 5)
caso("feed: me gusta a las 5 más recientes (foto, reel y texto), en orden y una vez cada una",
     e is None and fb.tocados == ["p1", "p2", "p3", "p4", "p5"] and f["me gusta"] == 5 and not fb.mal
     and f["feed"].startswith("5 de 5 revisadas: 5 me gusta nuevos") and f.get("feed completo"),
     f"{e!r} {fb.tocados} {fb.mal} {f}")
caso("feed: solo me gusta, nunca la hoja de compartir", f["compartidos"] == 0)
fb, f, e = correr_feed(mezcla(8), 4, seleccion="Primera publicación")
caso("configuración antigua «Primera publicación» con posts a ver 4: me gusta a las 4 más recientes (el reel incluido)",
     e is None and fb.tocados == ["p1", "p2", "p3", "p4"] and "saltado" not in f["feed"], f"{e!r} {fb.tocados} {f}")
posts = mezcla(8)
posts[1]["liked"] = posts[3]["liked"] = True
fb, f, e = correr_feed(posts, 6)
caso("feed: las que ya tenían me gusta no se tocan y se sigue hasta completar las pedidas",
     e is None and fb.tocados == ["p1", "p3", "p5", "p6"] and "4 me gusta nuevos, 2 ya lo tenían" in f["feed"],
     f"{e!r} {fb.tocados} {f}")
fb, f, e = correr_feed(mezcla(6), 20)
caso("feed: piden 20 y el perfil tiene 6 → las 6 y se anota",
     e is None and fb.tocados == [f"p{i}" for i in range(1, 7)] and f["feed"].startswith("6 de 20 revisadas")
     and "solo mostró 6" in f["notas"], f"{e!r} {fb.tocados} {f}")
fb, f, e = correr_feed(mezcla(12), 10, inercia=.25)
caso("feed: con la lista corriendo un 25 % de más (gesto rápido) no se salta ni repite ninguna",
     e is None and fb.tocados == [f"p{i}" for i in range(1, 11)] and not fb.mal, f"{e!r} {fb.tocados} {fb.mal}")
import random as azar  # noqa: E402
azar.seed(24112026)
for vuelta in range(5):
    fb, f, e = correr_feed(mezcla(32), 30, inercia=lambda: azar.uniform(-.1, .25), slop=12)
    if not (e is None and fb.tocados == [f"p{i}" for i in range(1, 31)] and not fb.mal):
        break
caso("feed: 30 publicaciones con la lista corriendo al azar (-10 % a +25 %) y gestos que se comen 12 px",
     e is None and fb.tocados == [f"p{i}" for i in range(1, 31)] and not fb.mal
     and f["feed"].startswith("30 de 30 revisadas"), f"vuelta {vuelta}: {e!r} {fb.tocados} {fb.mal}")
fb, f, e = correr_feed([{"tipo": "foto", "fecha": "1 oct", "igual": "Imagen del enlace compartido", "alto": 577}
                        for _ in range(6)], 6, inercia=.1)
caso("feed: seis publicaciones iguales (mismo día, mismo enlace compartido) → las seis, en orden",
     e is None and fb.tocados == [f"p{i}" for i in range(1, 7)], f"{e!r} {fb.tocados} {fb.mal}")
posts = mezcla(6)
posts[2]["alto"] = 1150  # más alta que la pantalla: con la cabecera arriba no cabe su Me gusta
fb, f, e = correr_feed(posts, 5, inercia=.1, slop=12)
caso("feed: publicación más alta que la pantalla → se sube hasta su Me gusta y recibe su me gusta",
     e is None and fb.tocados == ["p1", "p2", "p3", "p4", "p5"] and not f["notas"] and not fb.mal,
     f"{e!r} {fb.tocados} {fb.mal} {f}")
posts = mezcla(6)
posts[2]["alto"] = 4000
fb, f, e = correr_feed(posts, 5)
caso("feed: publicación enorme cuyo Me gusta no aparece → no se toca, se anota y se sigue",
     e is None and fb.tocados == ["p1", "p2", "p4", "p5"] and "no cabe entero" in f["notas"]
     and f["feed"].startswith("5 de 5 revisadas") and "1 sin tocar" in f["feed"], f"{e!r} {fb.tocados} {f}")
posts = mezcla(9)
posts[2]["autor"] = "Tony Mercado Martinez"
for q in posts[4:7]:
    q["autor"] = "Jhan Carlos Peña"  # felicitaciones de cumpleaños en su perfil
fb, f, e = correr_feed(posts, 5)
caso("feed: lo que escriben otras personas en el perfil ni se toca ni se cuenta",
     e is None and fb.tocados == ["p1", "p2", "p4", "p8", "p9"], f"{e!r} {fb.tocados} {f}")
posts = mezcla(6)
posts[0]["fijada"] = True
fb, f, e = correr_feed(posts, 3)
caso("feed: la publicación fijada (la primera) no cuenta entre las más recientes",
     e is None and fb.tocados == ["p2", "p3", "p4"], f"{e!r} {fb.tocados}")
deslizados = [o for o in fb.ordenes if o.startswith("input swipe")]
caso("feed: ningún gesto es tan corto que Android lo pueda tomar por un toque",
     deslizados and all(abs(int(o.split()[3]) - int(o.split()[5])) >= 1280 * mod.DESLIZAR_MINIMO for o in deslizados))
posts = mezcla(6)
posts[1]["dudoso"] = True
fb, f, e = correr_feed(posts, 4)
caso("feed: Me gusta dudoso → esa no se toca, se anota y se sigue",
     e is None and fb.tocados == ["p1", "p3", "p4"] and "ambiguo" in f["notas"] and "1 sin tocar" in f["feed"],
     f"{e!r} {fb.tocados} {f}")
posts = mezcla(8)
for q in posts[1:4]:
    q["dudoso"] = True
fb, f, e = correr_feed(posts, 8)
caso("feed: tres dudosas seguidas → se deja el feed de esa cuenta con error",
     isinstance(e, NoEncontrado) and "tres publicaciones seguidas" in str(e) and fb.tocados == ["p1"],
     f"{e!r} {fb.tocados}")
fb, f, e = correr_feed(mezcla(5), 3, revertir=True)
caso("feed reversible: cada me gusta de prueba se retira y se comprueba",
     e is None and fb.tocados == ["p1", "p1", "p2", "p2", "p3", "p3"] and f["revertidos"] == 3
     and not any(q["liked"] for q in fb.posts) and "de prueba (revertidos)" in f["feed"], f"{e!r} {fb.tocados} {f}")
fb, f, e = correr_feed(mezcla(5), 5, efecto=False)
caso("feed: un me gusta que no se confirma para el teléfono (bloqueado), sin seguir tocando",
     isinstance(e, mod.Bloqueado) and fb.tocados == ["p1"], f"{e!r} {fb.tocados}")
fb, f, e = correr_feed([], 5)
caso("feed: perfil sin publicaciones → error claro, sin tocar nada",
     isinstance(e, NoEncontrado) and "ninguna publicación" in str(e) and not fb.tocados, f"{e!r}")
fb, f, e = correr_feed(mezcla(4), 2, seleccion=RECORRER)
caso("«Recorrer» sigue siendo su propio modo (no recorre «las más recientes»)", "revisadas" not in f["feed"], f)

# Perfil sin reels (Ana Mileth Contreras, 24-11-2026): antes «el reel 1 del perfil no está visible» y sin feed.
sin = [dict(e) for e in e05 if not mod.CELDA_REEL.match(e["descripcion"].strip())]
sin.append({"texto": "Todavía no hay reels", "descripcion": "Todavía no hay reels", "id": "", "clase": "ViewGroup",
            "tocable": False, "limites": [141, 1127, 435, 1148], "centro": [288, 1138]})
caso("pestaña Reels vacía: «Todavía no hay reels» / «No reels yet»", mod.sin_reels(E(sin))
     and mod.sin_reels(E([{"texto": "No reels yet", "limites": [0, 0, 1, 1], "centro": [0, 0]}]))
     and not mod.sin_reels(E(e05)))
ruta_sin = os.path.join(FIX, "sin_reels_ana_RFCN809KCBJ.json")
if os.path.exists(ruta_sin):
    with open(ruta_sin, encoding="utf-8") as fsin:
        caso("pantalla real sin reels (RFCN809KCBJ)", mod.sin_reels(E(json.load(fsin))))
fb = FakeFB()
fb.elementos_original = fb.elementos
fb.elementos = lambda fb=fb: sin if fb.pantalla == "reels" else fb.elementos_original()
_feed_recientes = mod.feed_recientes
mod.feed_recientes = lambda tel, p, fila, nombre, propia: mod.primera_publicacion(tel, p, fila, nombre, propia)
tel, filas = correr(fb, revertir_prueba=False)
mod.feed_recientes = _feed_recientes
caso("perfil sin reels: la cuenta sigue correcta, se anota y se hacen sus publicaciones",
     filas[0]["estado"] == "correcto" and "no tiene reels" in filas[0]["notas"] and filas[0]["reels revisados"] == 0
     and filas[0]["feed"] == "hecho" and fb.like == {"reel": False, "feed": True}, filas[0])

# Reel con el Me gusta dudoso (como en Instagram, 23-11-2026): no se toca, se anota y la cuenta sigue.
fb = FakeFB()
_estado = mod.estado_me_gusta


def estado_dudoso_en_reel(imagen, boton, tipo):
    if tipo == "reel":
        raise NoEncontrado("estado visual ambiguo del botón Me gusta (azul 0.000, color 0.300, blanco 0.081); no se tocará")
    return _estado(imagen, boton, tipo)


mod.estado_me_gusta = estado_dudoso_en_reel
try:
    tel, filas = correr(fb, revertir_prueba=False, incluir_feed=False)
finally:
    mod.estado_me_gusta = _estado
caso("reel dudoso: no se toca, se anota y la cuenta queda correcta",
     filas[0]["estado"] == "correcto" and filas[0]["reels revisados"] == 1 and filas[0]["me gusta"] == 0
     and fb.like["reel"] is False and "no se distinguió" in filas[0]["notas"] and not fb.compartidos, filas[0])
caso("reel dudoso: se guardó su pantalla para revisarla",
     any("pantalla guardada para revisar" in l and "estado_dudoso_reel" in l for l in tel.logs))


# Los reels fallan → el feed se hace igual; el reintento solo repite los reels (RFCN20J7MQL en Instagram).
def ejecutar_con(reels_fallan, **extra):
    fb = FakeFB()
    tel = telefono(fb)
    pasos = []
    antes = (mod.esperar_inicio, mod.abrir_perfil, mod.ronda_reels, mod.ronda_feed, mod.salir_del_perfil)

    def reels(tel, p, fila, nombre, propia):
        pasos.append("reels")
        if reels_fallan:
            raise NoEncontrado("el reel 1 del perfil no está visible; no se abrirán celdas no identificadas")

    def feed(tel, p, fila, nombre, propia):
        pasos.append("feed")
        fila["feed"], fila["feed completo"] = "5 de 5 revisadas: 5 me gusta nuevos, 0 ya lo tenían", True

    mod.esperar_inicio = lambda tel: None
    mod.abrir_perfil = lambda tel, cuenta: pasos.append("perfil") or ANA
    mod.ronda_reels, mod.ronda_feed, mod.salir_del_perfil = reels, feed, lambda tel: True
    try:
        filas = mod.ejecutar(tel, {**BASE, "revertir_prueba": False, "bloquear_vertical": False, **extra})
    finally:
        mod.esperar_inicio, mod.abrir_perfil, mod.ronda_reels, mod.ronda_feed, mod.salir_del_perfil = antes
    return filas, pasos


filas, pasos = ejecutar_con(True)
caso("los reels fallan: se vuelve a abrir el perfil y se hace el feed; la cuenta queda en error por los reels",
     pasos == ["perfil", "reels", "perfil", "feed"] and filas[0]["estado"] == "error"
     and filas[0]["feed"].startswith("5 de 5") and "reel 1" in filas[0]["notas"], (pasos, filas[0]))
p2 = mod.parametros_reintento({**BASE, "cuentas": ["nasaenespanol"]}, filas)
caso("reintento: repite la cuenta, pero marca su feed como hecho", p2 and p2["cuentas"] == ["nasaenespanol"]
     and p2["feed_hecho"] == ["nasaenespanol"], p2)
filas, pasos = ejecutar_con(True, feed_hecho=["nasaenespanol"])
caso("reintento con el feed hecho: solo los reels", pasos == ["perfil", "reels"] and filas[0]["estado"] == "error", (pasos, filas[0]))
filas, pasos = ejecutar_con(False, feed_hecho=["nasaenespanol"])
caso("reintento con el feed hecho y reels bien: no repite el feed",
     pasos == ["perfil", "reels"] and filas[0]["estado"] == "correcto" and filas[0]["feed"] == "ya hecho en el intento anterior",
     (pasos, filas[0]))
filas, pasos = ejecutar_con(True, incluir_feed=False)
caso("sin feed: los reels fallan y la cuenta queda en error, como antes", pasos == ["perfil", "reels"]
     and filas[0]["estado"] == "error", (pasos, filas[0]))
caso("reintento de una ronda que salió bien: nada que repetir",
     mod.parametros_reintento(BASE, [{"cuenta": "nasaenespanol", "estado": "correcto"}]) is None)

# El enlace tarda en abrir el perfil (24-11-2026: 21-29 s con 39 teléfonos a la vez; antes se esperaban 25 s).
fb = FakeFB()
fb.pantalla = "inicio"
fb.orden_original = fb.orden
fb.listo = None


def orden_lenta(comando, fb=fb):
    if comando.startswith("am start "):
        fb.ordenes.append(comando)
        fb.pantalla, fb.listo = "cargando", reloj.t + 40
        return ""
    return fb.orden_original(comando)


fb.orden = orden_lenta
fb.elementos_original = fb.elementos
fb.elementos = lambda fb=fb: ([] if fb.pantalla == "cargando" and reloj.t < fb.listo else
                              (fb.__setattr__("pantalla", "perfil") or fb.elementos_original())
                              if fb.pantalla == "cargando" else fb.elementos_original())
fb.ctrl.adb.fb = fb
t0 = reloj.t
try:
    nombre = mod.abrir_perfil(telefono(fb), "nasaenespanol")
except Exception as ex:  # se informa abajo
    nombre = ex
caso("el perfil tarda 40 s en abrirse: se espera y se abre", nombre == "NASA en español" and reloj.t - t0 > 25,
     (nombre, round(reloj.t - t0)))

# --- 11. Avisos de Android al abrir el enlace, 24-11-2026 -------------------------------------------------
# Ronda de las 17:37: el enlace profile.php?id=… abría «Open with» (dos «Facebook», «Just once / Always») en los
# 28 teléfonos y la ronda daba «no abrió un perfil… en 60 s». El usuario pidió Facebook + «Siempre» en ese aviso
# y, ante cualquier otro aviso parecido, que no se dé error de inmediato.
with open(os.path.join(FIX, "abrir_con_RFCN104YL0H.json"), encoding="utf-8") as f:
    e_abrir = json.load(f)
caso("aviso real «Open with» reconocido, con su texto",
     mod.es_abrir_con(E(e_abrir)) and mod.texto_aviso(E(e_abrir)).startswith("Open with"), mod.texto_aviso(E(e_abrir)))
sin_aviso = [n for n in ("04_pagina_nasa", "29b_inicio_arriba", "22_post_normal", "13_visor_vertical", "23_hoja_compartir")
             if mod.texto_aviso(E(cargar(n)[0])) is not None]
caso("las pantallas de Facebook (perfil, inicio, publicación, visor, hoja) no son avisos de Android", not sin_aviso, sin_aviso)
caso("el aviso de la papelera de Facebook sí cuenta como aviso (se esperaría al usuario), sin la barra de estado",
     "papelera" in (mod.texto_aviso(E(json.load(open(os.path.join(FIX, "confirmar_papelera_RFCN104YL0H.json"),
                                                      encoding="utf-8")))) or "")
     and "Battery" not in (mod.texto_aviso(E(json.load(open(os.path.join(FIX, "confirmar_resto_RFCN205DNJE.json"),
                                                             encoding="utf-8")))) or "Battery"))
ITEM2 = next(Elemento(e) for e in e_abrir if e["limites"] == [637, 1793, 937, 2124])
SIEMPRE = next(Elemento(e) for e in e_abrir if e.get("id") == "button_always")
UNA_VEZ = next(Elemento(e) for e in e_abrir if e.get("id") == "button_once")
ANR = [{"texto": "Facebook isn't responding", "descripcion": "", "id": "alertTitle", "clase": "TextView", "tocable": False,
        "limites": [80, 1000, 1000, 1080], "centro": [540, 1040]},
       {"texto": "Close app", "descripcion": "", "id": "aerr_close", "clase": "Button", "tocable": True,
        "limites": [80, 1100, 1000, 1180], "centro": [540, 1140]},
       {"texto": "Wait", "descripcion": "", "id": "aerr_wait", "clase": "Button", "tocable": True,
        "limites": [80, 1180, 1000, 1260], "centro": [540, 1220]}]


def facebook_con_aviso(pantalla_aviso, hasta=None):
    """Tras el am start sale `pantalla_aviso`; con «Open with» se sigue al tocar la 2.ª Facebook y «Always».
    Con otro aviso, desaparece solo en `hasta` segundos (alguien lo resolvió a mano) o nunca."""
    fb = FakeFB()
    fb.pantalla = "inicio"
    fb.orden_original, fb.elementos_original = fb.orden, fb.elementos
    fb.marcada, fb.toques_aviso, fb.quitar, fb.despues = 0, [], None, "perfil"

    def orden(comando, fb=fb):
        if comando.startswith("am start "):
            fb.ordenes.append(comando)
            fb.pantalla, fb.timeline = "aviso", 0
            fb.quitar = None if hasta is None else reloj.t + hasta
            return ""
        m = re.fullmatch(r"input tap (\d+) (\d+)", comando)
        if m and fb.pantalla == "aviso":
            x, y = int(m.group(1)), int(m.group(2))
            fb.ordenes.append(comando)
            fb.toques_aviso.append((x, y))
            if mod._dentro(ITEM2, x, y):
                fb.marcada = 2
            elif mod._dentro(SIEMPRE, x, y) and fb.marcada == 2:
                fb.pantalla = "perfil"
            return ""
        return fb.orden_original(comando)

    def elementos(fb=fb):
        if fb.pantalla == "aviso":
            if fb.quitar is not None and reloj.t >= fb.quitar:
                fb.pantalla = fb.despues
            else:
                return pantalla_aviso
        return fb.elementos_original()

    fb.orden, fb.elementos = orden, elementos
    fb.ctrl.adb.fb = fb
    return fb


def intento(fn):
    try:
        return fn()
    except Exception as ex:  # se informa en el caso
        return ex


fb = facebook_con_aviso(e_abrir)
tel = telefono(fb)
nombre = intento(lambda: mod.abrir_perfil(tel, "61593221297857"))
caso("«Open with»: se marca la segunda Facebook, se pulsa «Always» y se abre el perfil",
     nombre == "NASA en español" and fb.marcada == 2 and len(fb.toques_aviso) == 2
     and mod._dentro(SIEMPRE, *fb.toques_aviso[1]), (nombre, fb.toques_aviso))
caso("«Open with»: nunca se toca «Just once»", not any(mod._dentro(UNA_VEZ, x, y) for x, y in fb.toques_aviso))
caso("«Open with»: queda en el Registro", any("«Siempre»" in l for l in tel.logs), tel.logs[-3:])
otra_app = [dict(e, texto="Chrome") if e.get("texto") == "Facebook" and e["limites"][0] < 400 else e for e in e_abrir]
fb = facebook_con_aviso(otra_app)
nombre = intento(lambda: mod.abrir_perfil(telefono(fb), "61593221297857"))
caso("«Open with» con Chrome y Facebook: se elige Facebook", nombre == "NASA en español" and fb.marcada == 2, nombre)
solo_navegadores = [dict(e, texto="Chrome") if e.get("texto") == "Facebook" else e for e in e_abrir]
fb = facebook_con_aviso(solo_navegadores)
t0 = reloj.t
e = lanza(lambda: mod.abrir_perfil(telefono(fb), "61593221297857"))
caso("«Open with» sin Facebook: no se toca, se espera al usuario y luego error con el texto del aviso",
     isinstance(e, NoEncontrado) and "sin resolver" in str(e) and "Chrome" in str(e) and not fb.toques_aviso
     and reloj.t - t0 >= mod.SEGUNDOS_AVISO, (e, fb.toques_aviso, round(reloj.t - t0)))
fb = facebook_con_aviso(ANR, hasta=40)
tel = telefono(fb)
nombre = intento(lambda: mod.abrir_perfil(tel, "61593221297857"))
caso("aviso desconocido («Facebook isn't responding»): no se toca, se avisa y la ronda sigue cuando alguien lo resuelve",
     nombre == "NASA en español" and not fb.toques_aviso and any("Android muestra un aviso" in l for l in tel.logs)
     and any("ya no está" in l for l in tel.logs), (nombre, fb.toques_aviso, tel.logs[-3:]))
caso("aviso desconocido: su pantalla se guardó para revisarla", any("aviso_android" in l for l in tel.logs))
fb = facebook_con_aviso(ANR)
e = lanza(lambda: mod.abrir_perfil(telefono(fb), "61593221297857"))
caso("aviso que nadie resuelve: error con su texto tras esperar, sin tocar nada",
     isinstance(e, NoEncontrado) and "Facebook isn't responding" in str(e) and not fb.toques_aviso, e)
fb = facebook_con_aviso(ANR, hasta=20)
fb.despues = "inicio"
fb.pantalla, fb.quitar = "aviso", reloj.t + 20
tel = telefono(fb)
e = lanza(lambda: mod.esperar_inicio(tel))
caso("aviso al abrir Facebook: se espera a que lo resuelvan y sigue", e is None and not fb.toques_aviso, e)

# --- 12. 4-12-2026: correcciones de la ronda completa (errores ronda completa.csv) ----------------------

# Punto 3: Facebook nuevo (RFCN206SPWB, RFCN303S02H, RFCN80JBZVE).
nuevo30 = [dict(e, clase="ViewGroup") if e.get("clase") == "Button" and (e.get("texto") or "").strip() else e for e in e30]
caso("Facebook nuevo: el nombre como texto (ViewGroup) bajo la foto se lee igual",
     mod.nombre_perfil(E(nuevo30)) == "Caro Andrea", mod.nombre_perfil(E(nuevo30)))
boton_nombre = next(e for e in e30 if e.get("clase") == "Button" and (e.get("texto") or "").strip() == "Caro Andrea")
x1, y1, x2, y2 = boton_nombre["limites"]
intruso = {"texto": "Texto de prueba", "descripcion": "", "clase": "ViewGroup", "limites": [x1 - 1, y1, x2, y2],
           "centro": [(x1 + x2) // 2, (y1 + y2) // 2]}
caso("versión anterior: si hay botón con el nombre, un texto suelto no lo cambia",
     mod.nombre_perfil(E(e30 + [intruso])) == "Caro Andrea", mod.nombre_perfil(E(e30 + [intruso])))
IR = {"texto": "", "descripcion": "Go to profile", "clase": "Button", "tocable": True, "limites": [10, 90, 70, 150],
      "centro": [40, 120]}
caso("«Go to profile» arriba: se reconoce; abajo o repetido, no",
     mod.boton_ir_al_perfil(E([IR]), 1280) is not None
     and mod.boton_ir_al_perfil(E([dict(IR, limites=[10, 600, 70, 660], centro=[40, 630])]), 1280) is None
     and mod.boton_ir_al_perfil(E([IR, dict(IR)]), 1280) is None)
EDITAR = {"texto": "", "descripcion": "Edit profile", "clase": "Button", "tocable": True, "limites": [20, 700, 280, 760],
          "centro": [150, 730]}


def facebook_nuevo(perfil=None):
    """Inicio nuevo: sin Menú arriba, con la foto propia «Go to profile»; al tocarla, el perfil propio."""
    fb = FakeFB()
    fb.pantalla = "inicio_nuevo"
    fb.elementos_original, fb.orden_original = fb.elementos, fb.orden
    fb.toques_nuevo = []

    def elementos(fb=fb):
        if fb.pantalla == "inicio_nuevo":
            return [IR, {"texto": "", "descripcion": "¿Qué estás pensando?", "clase": "Button", "tocable": True,
                         "limites": [90, 90, 500, 150], "centro": [295, 120]}]
        if fb.pantalla == "propio_nuevo":
            return perfil if perfil is not None else nuevo30 + [EDITAR]
        return fb.elementos_original()

    def orden(comando, fb=fb):
        m = re.fullmatch(r"input tap (\d+) (\d+)", comando)
        if m and fb.pantalla == "inicio_nuevo":
            fb.ordenes.append(comando)
            fb.toques_nuevo.append((int(m.group(1)), int(m.group(2))))
            if mod._dentro(Elemento(IR), int(m.group(1)), int(m.group(2))):
                fb.pantalla = "propio_nuevo"
            return ""
        if comando == "input keyevent 4" and fb.pantalla == "propio_nuevo":
            fb.ordenes.append(comando)
            fb.pantalla = "inicio_nuevo"
            return ""
        return fb.orden_original(comando)

    fb.elementos, fb.orden = elementos, orden
    fb.ctrl.adb.fb = fb
    return fb


fb = facebook_nuevo()
tel = telefono(fb)
nombre = intento(lambda: mod.leer_cuenta_activa(tel))
caso("Facebook nuevo: la cuenta se lee en el perfil propio («Go to profile» → «Edit profile») y vuelve al inicio",
     nombre == "Caro Andrea" and fb.pantalla == "inicio_nuevo" and len(fb.toques_nuevo) == 1, (nombre, fb.toques_nuevo))
fb = facebook_nuevo()
tel = telefono(fb)
e = lanza(lambda: mod.verificar_cuenta_activa(tel, "Caro Andrea"))
caso("Facebook nuevo: verificar la cuenta propia funciona sin botón Menú",
     e is None and any("confirmada" in l for l in tel.logs), (e, tel.logs[-2:]))
fb = facebook_nuevo()
tel = telefono(fb)
e = lanza(lambda: mod.verificar_cuenta_activa(tel, "Otra Persona"))
caso("Facebook nuevo: otra cuenta abierta → NoReintentable con el nombre leído",
     isinstance(e, NoReintentable) and "Caro Andrea" in str(e), e)
ajeno = [e for e in nuevo30 if not mod.EDITAR_PERFIL.match(((e.get("descripcion") or e.get("texto")) or "").strip())]
fb = facebook_nuevo(perfil=ajeno)  # perfil sin «Edit profile»/«Editar perfil»: no es el propio
tel = telefono(fb)
nombre = intento(lambda: mod.leer_cuenta_activa(tel))
caso("Facebook nuevo: si el perfil que abre no es el propio, no se lee ningún nombre (y vuelve atrás)",
     nombre is None and fb.pantalla == "inicio_nuevo", nombre)
fb = FakeFB()
fb.pantalla = "vacio"
tel = telefono(fb)
e = lanza(lambda: mod.verificar_cuenta_activa(tel, "Caro Andrea"))
caso("sin Menú ni «Go to profile»: el mensaje de siempre (NoReintentable)",
     isinstance(e, NoReintentable) and "botón Menú" in str(e), e)

# Punto 4: Facebook sin sesión, también con el perfil recordado.
for textos in (["Continuar", "Usar otro perfil", "Crear cuenta nueva"], ["Continue", "Use another profile"],
               ["Join Facebook", "Log in"]):
    fb = FakeFB()
    fb.pantalla = "sin_sesion"
    pantalla_sin_sesion = [{"texto": x, "descripcion": "", "clase": "Button", "tocable": True,
                            "limites": [40, 600 + 80 * i, 536, 660 + 80 * i], "centro": [288, 630 + 80 * i]}
                           for i, x in enumerate(textos)]
    fb.elementos = lambda: pantalla_sin_sesion
    tel = telefono(fb)
    t0 = reloj.t
    e = lanza(lambda: mod.esperar_inicio(tel))
    caso(f"sin sesión ({textos[1]}): NoReintentable al momento y sin tocar nada",
         isinstance(e, NoReintentable) and "sesión" in str(e) and not fb.toques and reloj.t - t0 < 3,
         (e, fb.toques, round(reloj.t - t0, 1)))

# Punto 6: la lectura de la cuenta se reintenta hasta 3 veces.
leer_real, inicio_real = mod.leer_cuenta_activa, mod.esperar_inicio
respuestas, llamadas = [], []


def leer_falso(tel):
    llamadas.append(1)
    r = respuestas.pop(0)
    if isinstance(r, Exception):
        raise r
    return r


mod.leer_cuenta_activa, mod.esperar_inicio = leer_falso, lambda tel: None
try:
    respuestas[:], llamadas[:] = [mod.SinMenu("sin menú"), None, "Caro Andrea"], []
    tel = telefono(FakeFB())
    nombre = mod.cuenta_para_ronda(tel)
    caso("cuenta_para_ronda: falla dos veces y a la tercera la lee", nombre == "Caro Andrea" and len(llamadas) == 3
         and any("lectura 1/3" in l for l in tel.logs), (nombre, len(llamadas), tel.logs[-3:]))
    respuestas[:], llamadas[:] = [None, None, None, "no debería llegar"], []
    nombre = mod.cuenta_para_ronda(telefono(FakeFB()))
    caso("cuenta_para_ronda: tres lecturas sin nombre → None (la ronda sigue)", nombre is None and len(llamadas) == 3,
         (nombre, len(llamadas)))
finally:
    mod.leer_cuenta_activa, mod.esperar_inicio = leer_real, inicio_real

# Punto 8b: una cuenta abierta en dos teléfonos hace la ronda una sola vez.
for propia in ("Caro Andrea", ""):
    fb = FakeFB()
    tel = telefono(fb)
    run = tel._run
    run.serials, run.estado, run.errores, run.ciclo, run.activa = ["OTRO", "SIM"], {"OTRO": "corriendo"}, {}, 0, True
    caso("8b: el primer teléfono que lee la cuenta se la queda",
         mod.otro_telefono_con_la_cuenta(types.SimpleNamespace(_run=run, serie="OTRO"), mod._plano("Caro Andrea")) is None)
    filas = intento(lambda: mod.ejecutar(tel, {**BASE, "cuenta_propia": propia}))
    caso(f"8b ({'con' if propia else 'sin'} cuenta propia): la cuenta ya la hace otro teléfono → fila correcta "
         "con la nota, sin abrir perfiles ni compartir, y la rotación queda como estaba",
         isinstance(filas, list) and len(filas) == 1 and filas[0]["estado"] == "correcto"
         and "también está en OTRO" in filas[0]["notas"] and filas[0]["compartidos"] == 0 and not fb.compartidos
         and not any(o.startswith("am start ") for o in fb.ordenes)
         and fb.rotacion == {"accelerometer_rotation": "1", "user_rotation": "0"}, filas)
fb = FakeFB()
tel = telefono(fb)
caso("8b: con un solo teléfono (sin lista de series) no se mira si la cuenta está repetida",
     not mod.varios_telefonos(tel))

# Punto 7a: hoja de compartir nueva (RFCN20B8LFE, 4-12-2026), sin «Compartir ahora».
with open(os.path.join(RAIZ, ".preparacion-pruebas", "envio_de_mensaje", "fb_hoja_nueva_RFCN20B8LFE.json"),
          encoding="utf-8") as f:
    e_hoja_nueva = json.load(f)


def facebook_hoja_nueva():
    fb = FakeFB()
    fb.pantalla = "visor"
    fb.elementos_original = fb.elementos
    fb.elementos = lambda fb=fb: e_hoja_nueva if fb.pantalla == "hoja" else fb.elementos_original()
    return fb


boton_compartir_visor = buscar(e13, r"^Compartir,")
caso("hoja nueva: se reconoce; la de antes y el visor, no",
     mod.hoja_nueva(E(e_hoja_nueva)) and not mod.hoja_nueva(E(e38)) and not mod.hoja_nueva(E(e13)))
fb = facebook_hoja_nueva()
tel = telefono(fb)
t0 = reloj.t
e = lanza(lambda: mod.abrir_hoja_compartir(tel, boton_compartir_visor, ""))
caso("ronda con la hoja nueva: error claro en seguida, sin tocar nada de la hoja, y se cierra con Atrás",
     isinstance(e, NoEncontrado) and "hoja de compartir nueva" in str(e) and fb.pantalla == "visor"
     and not fb.compartidos and not [t for t in fb.toques if t[0] == "hoja"] and reloj.t - t0 < 3,
     (e, fb.pantalla, fb.toques, round(reloj.t - t0, 1)))
fb = facebook_hoja_nueva()
tel = telefono(fb)
r = intento(lambda: mod.abrir_hoja_compartir(tel, boton_compartir_visor, "", nueva_vale=True))
caso("envío con la hoja nueva: se acepta (None) y la hoja queda abierta para su Messenger",
     r is None and fb.pantalla == "hoja" and not [t for t in fb.toques if t[0] == "hoja"], (r, fb.pantalla))
caso("la hoja nueva cuenta como abierta y Atrás la cierra",
     mod.hoja_abierta(tel) and lanza(lambda: mod.salir_de_la_hoja(tel)) is None and fb.pantalla == "visor")
caso("salir del perfil también reconoce la hoja nueva", mod.hay_perfil_o_visor(E(e_hoja_nueva)))

# --- Resumen --------------------------------------------------------------------------------------------

fallos = [r for r in resultados if not r[1]]
for nombre, ok, detalle in resultados:
    if not ok or "--v" in sys.argv:
        print(("OK   " if ok else "FALLO") + f" {nombre}" + (f"  → {detalle}" if detalle and not ok else ""))
print(f"\n{len(resultados) - len(fallos)}/{len(resultados)} casos correctos")
for nombre, ok, detalle in resultados:
    if ok and detalle and ("sin me gusta" in nombre):
        print(f"   {nombre}: {detalle}")
sys.exit(1 if fallos else 0)
