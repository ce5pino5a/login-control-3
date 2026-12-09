"""Pruebas sin teléfonos de «Envío de mensaje» (scripts/_envio_de_mensaje.py).

Usa las pantallas guardadas el 26-11-2026 en .preparacion-pruebas/envio_de_mensaje (solo navegación) y otras de
las rondas. Prueba la lectura de cada pantalla, el círculo, la espera entre teléfonos (con hilos) y los reintentos.

Uso: .\\.venv\\Scripts\\python.exe .preparacion-pruebas\\herramientas\\probar_envio_de_mensaje.py
"""
import copy
import json
import os
import py_compile
import sys
import threading
import time
import types

sys.stdout.reconfigure(encoding="utf-8")
RAIZ = r"C:\Users\DATA\Desktop\Login Control 3.0"
sys.path.insert(0, RAIZ)

from PIL import Image  # noqa: E402
from core.motor import Elemento, NoReintentable, Script  # noqa: E402

PRUEBAS = os.path.join(RAIZ, ".preparacion-pruebas")
PANTALLAS = os.path.join(PRUEBAS, "envio_de_mensaje")
for archivo in ("_envio_de_mensaje.py", "envio_de_mensaje.py"):
    py_compile.compile(os.path.join(RAIZ, "scripts", archivo), doraise=True)
mod = Script(os.path.join(RAIZ, "scripts", "_envio_de_mensaje.py")).modulo
entrada = Script(os.path.join(RAIZ, "scripts", "envio_de_mensaje.py"))

resultados = []


def caso(nombre, ok, detalle=""):
    resultados.append((nombre, bool(ok)))
    print(f"{'OK ' if ok else 'FALLO'} {nombre}" + (f" — {detalle}" if detalle and not ok else ""))


def cargar(nombre, carpeta=PANTALLAS):
    ruta = os.path.join(carpeta, nombre)
    with open(ruta + ".json", encoding="utf-8") as f:
        es = [Elemento(e) for e in json.load(f)]
    alto = Image.open(ruta + ".png").height if os.path.exists(ruta + ".png") else 1280
    return es, alto


# --- Instagram: pantallas ---
es, alto = cargar("ig_bandeja_RFCN809KCBJ")
caso("bandeja: lee la cuenta abierta", mod.cuenta_en_bandeja_ig(es, alto) == "anahibarreto226",
     mod.cuenta_en_bandeja_ig(es, alto))
caso("bandeja: sin aviso que cerrar", mod.promo_ig(es) is None)
caso("bandeja: sin publicaciones recibidas", mod.recibidas_ig(es, "neofitafer") == [])

for nombre in ("ig_aviso_instants_RFCN809KCBJ", "ig_aviso_solicitudes_RFCN809KCBJ"):
    es, alto = cargar(nombre)
    promo = mod.promo_ig(es)
    caso(f"{nombre}: «Not now» encontrado", promo is not None and promo.get("tocable"), promo)
    caso(f"{nombre}: no se lee una cuenta en el aviso", mod.cuenta_en_bandeja_ig(es, alto) is None)

es, alto = cargar("ig_compartir_busqueda_RFCN809KCBJ")
encontrada = mod.fila_destinatario_ig(es, "isadiaz786")
caso("hoja: fila de @isadiaz786", encontrada and encontrada[0]["limites"] == [0, 227, 576, 327], encontrada)
caso("hoja: la casilla queda a la derecha de la fila (≈ 511, 277; dibujada en 497-527)",
     encontrada and abs(encontrada[1][0] - 511) <= 6 and encontrada[1][1] == 277, encontrada and encontrada[1])
caso("hoja: el nombre de la fila es el que se verá marcado", encontrada and encontrada[2] == "Isabel Hernandez Diaz",
     encontrada and encontrada[2])
caso("hoja: @isamejia786 es otra fila", (mod.fila_destinatario_ig(es, "isamejia786") or [{}])[0].get("limites") == [0, 327, 576, 428])
caso("hoja: un usuario parecido no vale", mod.fila_destinatario_ig(es, "isadiaz") is None)
caso("hoja: sin marcar no hay botón Enviar", mod.boton_enviar_ig(es, alto) is None)
caso("hoja: abierta y sin envío confirmado", mod.hoja_ig_abierta(es) and not mod.envio_confirmado_ig(es))
# Dos filas con el mismo usuario (no debería pasar): no se elige ninguna.
doble = es + [Elemento({**e, "limites": [e["limites"][0], e["limites"][1] + 300, e["limites"][2], e["limites"][3] + 300]})
              for e in es if e.id == "row_user_secondary_name" and e.texto == "isadiaz786"]
caso("hoja: usuario repetido → no se elige", mod.fila_destinatario_ig(doble, "isadiaz786") is None)

# Simulación de la hoja tras marcar: aparece un botón Send abajo.
marcada = es + [Elemento({"texto": "Send", "descripcion": "", "id": "", "clase": "Button", "tocable": True,
                          "centro": [288, 1150], "limites": [26, 1120, 550, 1180]})]
boton = mod.boton_enviar_ig(marcada, alto)
caso("hoja marcada (simulada): un botón Send", boton is not None and boton.texto == "Send")
cerrada = [e for e in es if e.id not in ("search_edit_text", "direct_private_share_recipients_recycler_view")]
caso("hoja cerrada (simulada) → envío confirmado", mod.envio_confirmado_ig(cerrada))
con_enviado = es + [Elemento({"texto": "Sent", "descripcion": "", "id": "", "clase": "TextView", "tocable": False,
                              "centro": [500, 277], "limites": [470, 260, 550, 295]})]
caso("hoja con «Sent» (simulada) → envío confirmado", mod.envio_confirmado_ig(con_enviado))

es, alto = cargar("ig_compartir_reel_RFCN809KCBJ")
caso("hoja recién abierta: buscador y sin destinatario", mod.hoja_ig_abierta(es) and mod.fila_destinatario_ig(es, "isadiaz786") is None)

caso("hoja recién abierta: nadie marcado", mod.seleccionados_ig(es) == [])

# Primera prueba real (26-11-2026): la hoja justo antes de Enviar en los dos teléfonos.
for serie, nombre in (("RFCN809KCBJ", "Isabel Hernandez Diaz"), ("RFCN1040HHA", "Anahi Barreto")):
    es, alto = cargar(f"ig_hoja_marcada_{serie}")
    caso(f"hoja marcada real ({serie}): solo «{nombre}» marcado", mod.seleccionados_ig(es) == [nombre],
         mod.seleccionados_ig(es))
    boton = mod.boton_enviar_ig(es, alto)
    caso(f"hoja marcada real ({serie}): botón Send", boton is not None and boton.id == "direct_send_button_multi_select",
         boton)
    caso(f"hoja marcada real ({serie}): sigue abierta (aún no enviado)", not mod.envio_confirmado_ig(es))

# Mensajes después de enviar (prueba real): lo recibido es una fila «…, unread, Sent a reel by neofitafer ·, 6m».
es, alto = cargar("ig_bandeja_recibido_RFCN1040HHA")
filas = mod.recibidas_ig(es, "neofitafer")
caso("Mensajes (RFCN1040HHA): una fila recibida de neofitafer", [(n, m) for n, m, _ in filas] == [("Anahi Barreto", 6)],
     filas)
caso("Mensajes (RFCN1040HHA): reciente si la anterior envió hace 5 min", mod.recibida_reciente(es, "neofitafer", 5 + 2))
caso("Mensajes (RFCN1040HHA): no cuenta si la anterior envió hace 2 min", mod.recibida_reciente(es, "neofitafer", 2 + 2) is None)
caso("Mensajes (RFCN1040HHA): lo enviado («Sent 4m ago») no cuenta como recibido",
     not any("Sent 4m ago" in d for _, _, d in filas))
caso("Mensajes (RFCN1040HHA): una de hace 11 semanas no es reciente",
     mod.recibidas_ig(es, "warrieta.gomez")[0][1] == 11 * 10080 and mod.recibida_reciente(es, "warrieta.gomez", 60) is None)
caso("Mensajes (RFCN1040HHA): un autor parecido no vale", mod.recibidas_ig(es, "neofita") == [])
caso("Mensajes (RFCN1040HHA): botón Solicitudes", mod.boton_solicitudes(es) is not None)
caso("Mensajes (RFCN1040HHA): lee la cuenta", mod.cuenta_en_bandeja_ig(es, alto) == "isadiaz786")
es, alto = cargar("ig_bandeja_recibido_RFCN809KCBJ")
caso("Mensajes (RFCN809KCBJ): recibida de Isabel Hernandez Diaz",
     (mod.recibida_reciente(es, "neofitafer", 8) or ())[:2] == ("Isabel Hernandez Diaz", 6))
es, alto = cargar("ig_bandeja_RFCN809KCBJ")
caso("Mensajes antes de enviar: «S A R A Y ✨️, Sent» no es una recibida", mod.recibidas_ig(es, "warrieta.gomez") == [])
caso("Mensajes antes de enviar: «S A R A Y ✨️, Sent» no es «sin leer»", mod.sin_leer_de(es, "S A R A Y ✨️") == [])

# Prueba con 3 teléfonos (26-11-2026). Dos mensajes sin leer de Isabel: la fila ya no dice «by neofitafer».
es, alto = cargar("ig_bandeja_dos_nuevos_RFCN809KCBJ")
caso("2 mensajes nuevos: sin el nombre no se reconoce", mod.recibida_reciente(es, "neofitafer", 8) is None)
fila = mod.recibida_reciente(es, "neofitafer", 8, "Isabel Hernandez Diaz")
caso("2 mensajes nuevos: con el nombre visible de la anterior, sí", fila is not None and fila[:2] == ("Isabel Hernandez Diaz", 4), fila)
caso("2 mensajes nuevos: no si el envío de la anterior fue hace 1 min", mod.recibida_reciente(es, "neofitafer", 3, "Isabel Hernandez Diaz") is None)
caso("2 mensajes nuevos: lo enviado a Caro Andrea no cuenta", mod.sin_leer_de(es, "Caro Andrea") == [])
caso("2 mensajes nuevos: otro nombre no vale", mod.recibida_reciente(es, "neofitafer", 8, "Isabel Hernandez") is None)
# Lo que envió anahibarreto226 a carolinaandrea033 quedó en Solicitudes: el botón lleva el número.
es, alto = cargar("ig_bandeja_solicitud_RFCN104YL0H")
caso("Mensajes con «Requests (1)»: botón Solicitudes", (mod.boton_solicitudes(es) or {}).get("texto") == "Requests (1)")
caso("Mensajes con «Requests (1)»: en la lista principal no está", mod.recibida_reciente(es, "neofitafer", 8, "Anahi Barreto") is None)
es, alto = cargar("ig_solicitudes_recibido_RFCN104YL0H")
fila = mod.recibida_reciente(es, "neofitafer", 8, "Anahi Barreto")
caso("Solicitudes: la de Anahi Barreto, de hace 5 min", fila is not None and fila[:2] == ("Anahi Barreto", 5), fila)
viejos = mod.sin_leer_de(es, "manfredy Gómez")
caso("Solicitudes: «Hola» de hace 3 días se lee pero no es reciente",
     [m for _, m, _ in viejos] == [4320] and mod.recibida_reciente(es, "otro.perfil", 8, "manfredy Gómez") is None, viejos)
caso("Solicitudes: sin aviso que cerrar (nunca «Delete all»)", mod.promo_ig(es) is None)
# Granja entera (26-11-2026, 16:11): pantallas reales guardadas por el script (coordenadas 1080x2400).
es, alto = cargar("ig_solicitudes_sent_to_you_RFCN2094N0R")
fila = mod.recibida_reciente(es, "loginproject", 3, "Anahi Barreto")
caso("Solicitudes «Sent a reel to you»: con el nombre de la anterior, sí", fila is not None and fila[:2] == ("Anahi Barreto", 1), fila)
caso("Solicitudes «Sent a reel to you»: sin el nombre no se sabe", mod.recibida_reciente(es, "loginproject", 3) is None)
caso("Solicitudes: fila Spam localizada", mod.fila_spam(es) is not None)
es, alto = cargar("ig_solicitudes_sent_you_RFCN20D8X0P")
fila = mod.recibida_reciente(es, "loginproject", 3, "Mafe Barrios Ortega")
caso("Solicitudes «Sent you a reel»: con el nombre, sí", fila is not None and fila[:2] == ("Mafe Barrios Ortega", 1), fila)
es, alto = cargar("ig_spam_RFCN20CJ3WJ")
fila = mod.recibida_reciente(es, "loginproject", 25, "Lucia Caballero Rios")
caso("Spam «New message» de hace 22 min: con el nombre, sí", fila is not None and fila[:2] == ("Lucia Caballero Rios", 22), fila)
caso("Spam: no si la anterior envió hace 5 min", mod.recibida_reciente(es, "loginproject", 7, "Lucia Caballero Rios") is None)
caso("Spam: nada que cerrar («Delete all» nunca)", mod.promo_ig(es) is None)
es, alto = cargar("ig_aviso_scam_RFCN303S02H")
promo = mod.promo_ig(es)
caso("aviso «scam protection»: se cierra con Close (no «Review settings»)",
     promo is not None and promo.id == "primary_button" and promo.texto == "Close", promo)
es, alto = cargar("ig_busqueda_sin_destino_RFCN1040HHA")
caso("búsqueda sin @ivannacastillo14: no se elige otra", mod.fila_destinatario_ig(es, "ivannacastillo14") is None)
caso("búsqueda sin @ivannacastillo14: se ve qué ofreció Instagram",
     mod.usuarios_en_resultados(es) == ["ivannacastillom", "ivanna.castillo.14811"], mod.usuarios_en_resultados(es))
es, alto = cargar("ig_explorar_no_mensajes_RFCN20FDJ3H")
caso("Explorar no es Mensajes", not mod.en_mensajes_ig(es))
es, alto = cargar("ig_bandeja_recibido_RFCN809KCBJ")
caso("Mensajes abierto (pestaña marcada)", mod.en_mensajes_ig(es))
es, alto = cargar("ig_bandeja_RFCN20CJ3WJ_granja_RFCN20CJ3WJ")
caso("Mensajes de mafebarriosortega: lo de Lucia no está (estaba en Spam)",
     mod.recibida_reciente(es, "loginproject", 25, "Lucia Caballero Rios") is None)
p = {**mod.PARAMETROS}
caso("reintento: destino no disponible y ya recibido → no se repite",
     mod.parametros_reintento(p,[{"estado": "error", "enviado": "no (destino no disponible)", "recibido": "sí"}]) is None)
r = mod.parametros_reintento(p, [{"estado": "error", "enviado": "no (destino no disponible)", "recibido": "pendiente"}])
caso("reintento: destino no disponible y falta recibir → solo se comprueba", r is not None and r["_no_enviar"], r)

es, alto = cargar("ig_perfil_propio_RFCN104YL0H")
caso("perfil propio: nombre visible «Caro Andrea»", mod.nombre_visible_ig(es) == "Caro Andrea", mod.nombre_visible_ig(es))
es, alto = cargar("ig_bandeja_recibido_RFCN1040HHA")
caso("Mensajes sin nombre visible: no se lee como perfil", mod.nombre_visible_ig(es) is None)
for texto, minutos in (("6m", 6), ("11w", 110880), ("now", 0), ("2 h", 120), ("ahora", 0), ("3 d", 4320),
                       ("6 min", 6), ("Sent 4m ago", None), ("unread", None)):
    caso(f"hora relativa «{texto}» → {minutos}", mod.minutos_de(texto) == minutos, mod.minutos_de(texto))

# --- Facebook: pantallas ---
es, alto = cargar("fb_hoja_compartir_RFCN104YL0H")
caso("FB hoja: botón Messenger único", (mod.boton_messenger(es) or {}).get("limites") == [131, 1022, 262, 1190])
caso("FB hoja: no es el selector todavía", not mod.selector_fb_abierto(es) and mod.campo_buscar_fb(es) is None)

es, alto = cargar("fb_messenger_elegir_RFCN104YL0H")
caso("FB selector: abierto con buscador", mod.selector_fb_abierto(es) and mod.campo_buscar_fb(es) is not None)
filas = mod.filas_fb(es, alto)
nombres = [f["nombre"] for f in filas]
caso("FB selector: personas leídas por su nombre", nombres[:3] == ["Julio Serpa", "Rachid Rachid", "Wilfrido Banquet"], nombres)
caso("FB selector: ninguna marcada", not any(f["marcada"] for f in filas))
caso("FB selector: nombre con tilde se reconoce sin tildes",
     any(mod._plano(f["nombre"]) == mod._plano("Andres Alfonso Moreno Chamorro") for f in filas))
caso("FB selector: Enviar no se puede tocar sin marcar", mod.boton_enviar_fb(es, alto) is None)
caso("FB selector: no pide PIN", not mod.pide_pin(es))
# Tras marcar a Julio Serpa (simulado): su fila cambia y Enviar se puede tocar.
marcado = []
for e in es:
    e = Elemento(copy.deepcopy(dict(e)))
    if e.descripcion.startswith("Casilla desmarcada para Julio Serpa"):
        e["descripcion"] = "Casilla marcada para Julio Serpa, toca dos veces para desactivar"
    if e.descripcion.startswith("Envía el contenido"):
        e["tocable"] = True
    marcado.append(e)
filas = mod.filas_fb(marcado, alto)
caso("FB selector marcado (simulado): solo Julio Serpa marcado",
     [f["nombre"] for f in filas if f["marcada"]] == ["Julio Serpa"])
enviar = mod.boton_enviar_fb(marcado, alto)
caso("FB selector marcado (simulado): botón Enviar", enviar is not None and enviar["limites"] == [26, 1120, 550, 1178], enviar)

# 4-12-2026 (punto 7a): hoja de compartir nueva de RFCN20B8LFE (inglés), sin «Share now». Pantallas de solo navegación.
es, alto = cargar("fb_hoja_nueva_RFCN20B8LFE")
caso("FB hoja nueva: se reconoce (Share to + Search people…)", mod._fb.hoja_nueva(es))
caso("FB hoja nueva: botón Messenger único", (mod.boton_messenger(es) or {}).get("limites") == [134, 1011, 269, 1179],
     mod.boton_messenger(es))
caso("FB hoja nueva: no es el selector todavía", not mod.selector_fb_abierto(es) and mod.campo_buscar_fb(es) is None)
caso("FB hoja de antes: no se toma por la nueva", not mod._fb.hoja_nueva(cargar("fb_hoja_compartir_RFCN104YL0H")[0]))
es, alto = cargar("fb_selector_desde_hoja_nueva_RFCN20B8LFE")
caso("FB selector desde la hoja nueva: el mismo «Send to» con buscador",
     mod.selector_fb_abierto(es) and mod.campo_buscar_fb(es) is not None)
filas = mod.filas_fb(es, alto)
nombres = [f["nombre"] for f in filas]
caso("FB selector desde la hoja nueva: personas por su nombre, ninguna marcada",
     nombres[2:5] == ["Isa Martinez", "Laurentino Calambas", "Amaury Arrieta"] and not any(f["marcada"] for f in filas),
     nombres)
fila = mod.elegir_fila_fb(es, filas, "Isa Martinez")
caso("FB selector desde la hoja nueva: se elige la fila del destinatario y su foto está a la izquierda",
     fila is not None and fila["nombre"] == "Isa Martinez" and mod.foto_de_fila(es, fila) is not None, fila)
caso("FB selector desde la hoja nueva: Enviar no se puede tocar sin marcar", mod.boton_enviar_fb(es, alto) is None)
es, alto = cargar("fb_editor_feed_RFCN20B8LFE")
caso("FB editor «New post» (Feed): no es ni la hoja ni el selector",
     not mod._fb.hoja_nueva(es) and not mod.selector_fb_abierto(es) and mod.boton_messenger(es) is None)

for serie in ("RFCN809KCBJ", "RFCN801VW9A", "RFCN104YL0H"):
    es, alto = cargar(f"fb_aviso_pin_{serie}")
    caso(f"FB PIN ({serie}): se reconoce", mod.pide_pin(es))
es, alto = cargar("fb_inicio_RFCN809KCBJ")
caso("FB inicio: no pide PIN", not mod.pide_pin(es))

# --- Círculo ---
cuentas = {"RFCN1040HHA": "isadiaz786", "4249364d33443498": "isadiaz786", "RFCN809KCBJ": "anahibarreto226",
           "RFCN20D8X0P": "margaritaaguas5"}
circulo = mod.formar_circulo(cuentas, "Instagram")
caso("círculo: orden alfabético y una vez por cuenta",
     circulo == [("anahibarreto226", "RFCN809KCBJ"), ("isadiaz786", "4249364d33443498"),
                 ("margaritaaguas5", "RFCN20D8X0P")], circulo)
caso("círculo: vecinos", mod.vecinos(circulo, "isadiaz786", "Instagram")[1:] ==
     (("margaritaaguas5", "RFCN20D8X0P"), ("anahibarreto226", "RFCN809KCBJ")))
caso("círculo: la última envía a la primera", mod.vecinos(circulo, "margaritaaguas5", "Instagram")[1][0] == "anahibarreto226")
caso("círculo: cuenta que no está", mod.vecinos(circulo, "otra", "Instagram") is None)
fb = mod.formar_circulo({"A": "Caro Andrea", "B": "caro andréa", "C": "Ana Mileth"}, "Facebook")
caso("círculo FB: nombres iguales sin tildes ni mayúsculas son la misma cuenta", len(fb) == 2 and fb[1] == ("Caro Andrea", "A"), fb)

# --- Reintentos ---
p = {**mod.PARAMETROS}
caso("reintento: sin filas se repite todo", mod.parametros_reintento(p, []) == p)
caso("reintento: correcto no se repite", mod.parametros_reintento(p, [{"estado": "correcto"}]) is None)
caso("reintento: bloqueado no se repite", mod.parametros_reintento(p, [{"estado": "bloqueado"}]) is None)
caso("reintento: fuera del círculo no se repite",
     mod.parametros_reintento(p, [{"estado": "error", "envía a": mod.FUERA}]) is None)
r = mod.parametros_reintento(p, [{"estado": "error", "enviado": "no", "recibido": "pendiente"}])
caso("reintento: sin enviar → se envía", r is not None and not r["_no_enviar"], r)
r = mod.parametros_reintento(p, [{"estado": "error", "enviado": "sí", "recibido": "no: no se vio en el chat"}])
caso("reintento: enviado y sin recibir → solo se comprueba", r is not None and r["_no_enviar"], r)
r = mod.parametros_reintento(p, [{"estado": "error", "enviado": "dudoso", "recibido": "pendiente"}])
caso("reintento: dudoso nunca se reenvía", r is not None and r["_no_enviar"], r)
caso("reintento: dudoso y nada que comprobar → no se repite",
     mod.parametros_reintento(p, [{"estado": "error", "enviado": "dudoso", "recibido": "sin revisar"}]) is None)
caso("reintento: entrada igual", entrada.modulo.parametros_reintento(p, []) == p)

# --- Validación ---
def falla(valores):
    try:
        mod.validar({**mod.PARAMETROS, **valores})
    except ValueError:
        return True
    return False


caso("validar: valores por defecto", not falla({}))
caso("validar: Facebook con enlace", not falla({"red": "Facebook", "perfil": "https://www.facebook.com/loginproject"}))
caso("validar: red desconocida", falla({"red": "TikTok"}))
caso("validar: perfil vacío", falla({"perfil": ""}))
caso("validar: post 0", falla({"numero_post": 0}))
caso("validar: post 31", falla({"numero_post": 31}))
caso("validar: espera 0", falla({"espera_minutos": 0}))
caso("validar: enlace de Instagram como perfil", not falla({"perfil": "https://www.instagram.com/loginproject/"}))


# --- Espera entre teléfonos (hilos, sin teléfonos) ---
class Detenido(Exception):
    pass


def nueva_ejecucion(series):
    return types.SimpleNamespace(paralelo=True, serials=list(series), _params_actuales={s: {} for s in series},
                                 estado={s: "corriendo" for s in series}, errores={}, intentos={s: 1 for s in series},
                                 ciclo=1, stop=threading.Event(), activa=True)


class TelFalso:
    def __init__(self, serie, run):
        self.serie, self._run, self.registro = serie, run, []

    def revisar(self):
        if self._run.stop.is_set():
            raise Detenido()

    def progreso(self, texto):
        pass

    def log(self, texto):
        self.registro.append(texto)


run = nueva_ejecucion(["S1", "S2", "S3", "S4"])
estado = mod.estado_ronda(run)
estado["red"] = "Instagram"
salidas = {}


def registrar(serie, cuenta, retraso):
    time.sleep(retraso)
    salidas[serie] = mod.esperar_circulo(TelFalso(serie, run), estado, cuenta, "Instagram", 10)


hilos = [threading.Thread(target=registrar, args=a) for a in
         (("S1", "cuenta_c", 0), ("S2", "cuenta_a", .3), ("S3", "cuenta_b", .6))]
for h in hilos:
    h.start()
time.sleep(1)
run.errores["S4"] = "no está instalada"  # S4 falla antes de leer su cuenta: no se le espera
run.estado["S4"] = "error: no está instalada"
inicio = time.monotonic()
for h in hilos:
    h.join(15)
caso("espera: los tres llegan al mismo círculo sin S4",
     len(salidas) == 3 and all(v == salidas["S1"] for v in salidas.values())
     and [c for c, _ in salidas["S1"]] == ["cuenta_a", "cuenta_b", "cuenta_c"], salidas)
caso("espera: no se esperó al límite", time.monotonic() - inicio < 5)
caso("espera: el mismo registro sirve a la ejecución", mod.estado_ronda(run) is estado)

run2 = nueva_ejecucion(["T1", "T2"])
estado2 = mod.estado_ronda(run2)
inicio = time.monotonic()
circulo2 = mod.esperar_circulo(TelFalso("T1", run2), estado2, "sola", "Instagram", 2)
caso("espera: con tiempo agotado se forma con quien llegó", circulo2 == [("sola", "T1")] and estado2["sin_llegar"] == ["T2"]
     and 1.5 <= time.monotonic() - inicio < 5, (circulo2, estado2["sin_llegar"]))
caso("espera: otra ejecución tiene su propio registro", estado2 is not estado)

# Llegada: la cuenta anterior envía al rato.
run3 = nueva_ejecucion(["U1", "U2"])
estado3 = mod.estado_ronda(run3)
estado3["red"] = "Instagram"
tel_u1, tel_u2 = TelFalso("U1", run3), TelFalso("U2", run3)
threading.Timer(.5, lambda: mod.anotar_envio(tel_u2, estado3, "cuenta_u2", "enviado")).start()
caso("llegada: espera hasta que la anterior envía", mod.esperar_envio_de(tel_u1, estado3, "cuenta_u2", "U2", 5) == "enviado")
mod.anotar_envio(tel_u1, estado3, "cuenta_u1", "error")
run3.estado["U1"] = "error: no se pudo seguir"
caso("llegada: la anterior falló y no reintenta → error", mod.esperar_envio_de(tel_u2, estado3, "cuenta_u1", "U1", 5) == "error")
# Reintento: U1 vuelve a correr (intento 2) y esta vez envía.
run3.estado["U1"] = "esperando reintento"


def reintento_u1():
    time.sleep(.5)
    run3.intentos["U1"] = 2
    run3.estado["U1"] = "corriendo"
    time.sleep(.5)
    mod.anotar_envio(tel_u1, estado3, "cuenta_u1", "enviado")


threading.Thread(target=reintento_u1).start()
caso("llegada: espera al reintento de la anterior", mod.esperar_envio_de(tel_u2, estado3, "cuenta_u1", "U1", 5) == "enviado")
run4 = nueva_ejecucion(["V1", "V2"])
estado4 = mod.estado_ronda(run4)
inicio = time.monotonic()
caso("llegada: sin noticias, se rinde al límite",
     mod.esperar_envio_de(TelFalso("V1", run4), estado4, "cuenta_v2", "V2", 1) == "tiempo" and time.monotonic() - inicio < 4)

# Cuándo salió cada envío: un reintento que no reenvía conserva la hora del envío de verdad.
run5 = nueva_ejecucion(["W1"])
estado5 = mod.estado_ronda(run5)
estado5["red"] = "Instagram"
tel_w1 = TelFalso("W1", run5)
mod.anotar_envio(tel_w1, estado5, "cuenta_w1", "enviado")
salio = mod.momento_envio(estado5, "cuenta_w1")
time.sleep(.3)
run5.intentos["W1"] = 2
mod.anotar_envio(tel_w1, estado5, "cuenta_w1", "enviado")
caso("hora del envío: el reintento conserva la del envío real", mod.momento_envio(estado5, "cuenta_w1") == salio)
caso("hora del envío: de otra cuenta no se sabe", mod.momento_envio(estado5, "otra") is None)

# Reintento: el teléfono sigue en `errores` del intento anterior mientras vuelve a correr (segunda prueba real).
run6 = nueva_ejecucion(["Z1"])
run6.errores["Z1"] = "no se pudo capturar la pantalla"
for texto, esperado in (("esperando reintento", False), ("corriendo", False), ("error: no se pudo", True),
                        ("detenido", True)):
    run6.estado["Z1"] = texto
    caso(f"terminó: «{texto}» con error anterior → {esperado}", mod.termino(run6, "Z1") is esperado)
run7 = nueva_ejecucion(["R1", "R2"])
run7.errores["R2"] = "falló antes de leer su cuenta"
estado7 = mod.estado_ronda(run7)
salidas7 = {}


def reintento_r(serie, cuenta, retraso):
    time.sleep(retraso)
    salidas7[serie] = mod.esperar_circulo(TelFalso(serie, run7), estado7, cuenta, "Instagram", 10)


hilos = [threading.Thread(target=reintento_r, args=a) for a in (("R1", "cuenta_r1", 0), ("R2", "cuenta_r2", 1.2))]
for h in hilos:
    h.start()
for h in hilos:
    h.join(15)
caso("reintento: espera al teléfono que vuelve a correr aunque falló antes",
     salidas7.get("R1") == [("cuenta_r1", "R1"), ("cuenta_r2", "R2")] == salidas7.get("R2"), salidas7)

# --- Modo de ejecución ---
tel_uno = TelFalso("X1", types.SimpleNamespace(paralelo=False, stop=threading.Event()))
try:
    mod.ejecutar(tel_uno, dict(mod.PARAMETROS))
    caso("uno a la vez: se rechaza", False, "no lanzó")
except NoReintentable as e:
    caso("uno a la vez: se rechaza con un motivo claro", "a la vez" in str(e), str(e))

# --- 4-12-2026 (puntos 5a y 5b): nombres repetidos en el selector «Enviar a» de Facebook ---
from PIL import ImageDraw  # noqa: E402


def pintar_foto(dibujo, caja, semilla):
    """Foto de perfil simulada: cuadros de colores que dependen de la semilla (0 = gris liso, aún sin cargar)."""
    x1, y1, x2, y2 = caja
    if semilla == 0:
        dibujo.rectangle(caja, fill=(200, 200, 200))
        return
    paso = (x2 - x1) / 6
    for i in range(6):
        for j in range(6):
            color = ((semilla * 37 + i * 41 + j * 13) * 7 % 256, (semilla * 91 + i * 7 + j * 53) * 5 % 256,
                     (semilla * 11 + i * 29 + j * 71) * 3 % 256)
            dibujo.rectangle((round(x1 + i * paso), round(y1 + j * paso), round(x1 + (i + 1) * paso) - 1,
                              round(y1 + (j + 1) * paso) - 1), fill=color)


def selector_simulado(personas):
    """Selector «Enviar a» con filas (nombre, semilla de la foto), como el de RFCN104YL0H."""
    imagen = Image.new("RGB", (576, 1280), "white")
    dibujo = ImageDraw.Draw(imagen)
    es = []
    for i, (nombre, semilla) in enumerate(personas):
        y = 300 + i * 100
        caja = [20, y + 12, 92, y + 84]
        es += [Elemento({"texto": "", "descripcion": f"Casilla desmarcada para {nombre}, toca dos veces para marcar",
                         "id": "", "clase": "View", "tocable": True, "limites": [0, y, 576, y + 96], "centro": [288, y + 48]}),
               Elemento({"texto": nombre, "descripcion": "", "id": "", "clase": "TextView", "tocable": False,
                         "limites": [120, y + 30, 400, y + 66], "centro": [260, y + 48]}),
               Elemento({"texto": "", "descripcion": "", "id": "", "clase": "ImageView", "tocable": False,
                         "limites": caja, "centro": [56, y + 48]})]
        pintar_foto(dibujo, caja, semilla)
    return es, imagen


def foto_propia(semilla):
    """Huella de la foto propia como se ve en el inicio (otro tamaño: 64 px en vez de 72)."""
    imagen = Image.new("RGB", (576, 1280), "white")
    pintar_foto(ImageDraw.Draw(imagen), [19, 128, 83, 192], semilla)
    return mod.huella_foto(imagen, (19, 128, 83, 192))


def elegida(personas, nombre, semilla=None):
    es, imagen = selector_simulado(personas)
    filas = mod.filas_fb(es, 1280)
    foto = foto_propia(semilla) if semilla is not None else None
    # 7-12-2026: la captura se pasa siempre, como hace esperar_fila_fb (para juntar a la misma persona repetida)
    fila = mod.elegir_fila_fb(es, filas, nombre, imagen, foto)
    return None if fila is None else filas.index(fila)


caso("fotos simuladas: la misma foto a otro tamaño queda cerca y las distintas lejos",
     mod.distancia_fotos(foto_propia(3), foto_propia(3)) == 0
     and mod.huella_foto(selector_simulado([("A", 3)])[1], (20, 312, 92, 384)) is not None
     and mod.distancia_fotos(foto_propia(3), mod.huella_foto(selector_simulado([("A", 3)])[1], (20, 312, 92, 384)))
     <= mod.FOTO_IGUAL
     and all(mod.distancia_fotos(foto_propia(3), mod.huella_foto(selector_simulado([("A", s)])[1], (20, 312, 92, 384)))
             >= mod.FOTO_DISTINTA for s in (1, 2, 4, 5)))
caso("foto aún sin cargar (gris liso): no da huella", foto_propia(0) is None)
caso("una sola fila con el nombre (sin tildes): se elige, como antes", elegida([("Julio Serpa", 1), ("Maria Gomez", 2)],
                                                                            "María Gómez") == 1)
caso("5a: sin foto, varias «Maria Gomez» y una sola escrita igual («María Gómez») → esa",
     elegida([("Maria Gomez", 1), ("María Gómez", 2), ("Maria Gomez", 4)], "María Gómez") == 1)
caso("5a: sin foto y dos escritas exactamente igual → ninguna",
     elegida([("Maria Gomez", 1), ("Maria Gomez", 2)], "Maria Gomez") is None)
caso("5b: cuatro «Maria Gomez»: se elige la de la misma foto",
     elegida([("Maria Gomez", 1), ("Maria Gomez", 2), ("Maria Gomez", 3), ("Maria Gomez", 4)], "Maria Gomez", 3) == 2)
caso("5b: ninguna foto coincide → ninguna",
     elegida([("Maria Gomez", 1), ("Maria Gomez", 2), ("Maria Gomez", 4)], "Maria Gomez", 3) is None)
# 7-12-2026: dos filas SEGUIDAS con el mismo nombre y la misma foto son la misma persona repetida por Facebook
# (los 23 teléfonos de las 10:38); antes se esperaba «ninguna». Separadas, sigue sin elegirse a ciegas.
caso("7-12: la misma persona en dos filas seguidas → la primera",
     elegida([("Maria Gomez", 3), ("Maria Gomez", 3), ("Maria Gomez", 1)], "Maria Gomez", 3) == 0)
caso("7-12: la misma persona repetida y sin foto propia → la primera",
     elegida([("Maria Gomez", 3), ("Maria Gomez", 3)], "Maria Gomez") == 0)
caso("5b: dos filas con la misma foto pero no seguidas → ninguna (no se elige a ciegas)",
     elegida([("Maria Gomez", 3), ("Maria Gomez", 1), ("Maria Gomez", 3)], "Maria Gomez", 3) is None)
caso("5b: una foto sin cargar entre las repetidas → ninguna (podría ser la buena)",
     elegida([("Maria Gomez", 3), ("Maria Gomez", 0)], "Maria Gomez", 3) is None)
caso("5b: una sola fila con el nombre pero otra foto → ninguna",
     elegida([("Valeria Gomez", 1), ("Julio Serpa", 3)], "Valeria Gomez", 3) is None)
caso("5b: una sola fila con el nombre y su foto sin cargar → esa, como antes",
     elegida([("Valeria Gomez", 0), ("Julio Serpa", 3)], "Valeria Gomez", 3) == 0)

# --- 7-12-2026: selectores reales de la ejecución de las 10:38 (la persona sale dos veces seguidas) ---


def selector_real(nombre):
    es, _ = cargar(nombre)
    imagen = Image.open(os.path.join(PANTALLAS, nombre + ".png"))
    return es, imagen, mod.filas_fb(es, imagen.height)


es, imagen, filas = selector_real("fb_selector_repetida_RFCN20B8LFE")
fila = mod.elegir_fila_fb(es, filas, "Salome Pastrana Valle", imagen)
caso("real RFCN20B8LFE: «Salome Pastrana Valle» ×2 → la de arriba",
     fila is not None and fila["fila"]["limites"] == [0, 572, 1080, 740], fila and fila["fila"]["limites"])
caso("real RFCN20B8LFE: sin captura no se puede juntar → ninguna, como antes",
     mod.elegir_fila_fb(es, filas, "Salome Pastrana Valle") is None)
marcadas = copy.deepcopy([dict(e) for e in es])
for e in marcadas:
    e["descripcion"] = e["descripcion"].replace("Unchecked checkbox", "Checked checkbox")
marcadas = [Elemento(e) for e in marcadas]
caso("real RFCN20B8LFE: si Facebook marca las dos filas repetidas, cuentan como una marcada",
     len([f for f in mod.sin_repetidas_fb(marcadas, mod.filas_fb(marcadas, imagen.height), imagen) if f["marcada"]]) == 1)

es, imagen, filas = selector_real("fb_selector_repetida_RFCN809KCBJ")
fila = mod.elegir_fila_fb(es, filas, "Andry Rodriguez Gomez", imagen)
caso("real RFCN809KCBJ: «Andry Rodríguez Gómez» ×2 entre otras parecidas → la de arriba",
     fila is not None and fila["fila"]["limites"] == [0, 572, 1080, 740], fila and fila["fila"]["limites"])

es, imagen, filas = selector_real("fb_selector_siluetas_RFCN505YCYR")
sin_rep = mod.sin_repetidas_fb(es, filas, imagen)
caso("real RFCN505YCYR: solo se junta la repetida con foto; las siluetas grises (personas distintas) no",
     len(filas) == 7 and len(sin_rep) == 6, (len(filas), len(sin_rep)))
siluetas = [mod.foto_generica(mod.huella_foto(imagen, mod.foto_de_fila(es, f))) for f in filas]
caso("real RFCN505YCYR: la silueta gris se reconoce y las fotos de verdad no",
     siluetas == [False, False, True, False, True, True, False], siluetas)
caso("real RFCN505YCYR: sin foto propia, varias «Isabel Hernandez Diaz» distintas → ninguna",
     mod.elegir_fila_fb(es, filas, "Isabel Hernandez Diaz", imagen) is None)
foto_isabel = mod.huella_foto(imagen, mod.foto_de_fila(es, filas[0]))
fila = mod.elegir_fila_fb(es, filas, "Isabel Hernandez Diaz", imagen, foto_isabel)
caso("real RFCN505YCYR: con su foto → la de arriba (antes, ninguna: salía dos veces)",
     fila is not None and fila["fila"]["limites"] == filas[0]["fila"]["limites"], fila and fila["fila"]["limites"])

# --- 7-12-2026: el reintento dice cómo acabó de verdad el envío anterior ---
r = mod.parametros_reintento(p, [{"estado": "error", "enviado": "no (destino no disponible)", "recibido": "pendiente"}])
caso("reintento: pasa «no (destino no disponible)», no un simple «ya enviado»",
     r is not None and r["_no_enviar"] == "no (destino no disponible)", r)


class TelEjecutar(TelFalso):
    def cerrar_app(self, paquete):
        pass

    def abrir_app(self, paquete):
        pass

    def tecla(self, tecla):
        pass


def reintento_con(previo):
    """ejecutar() de un reintento que no envía (Instagram, sin revisar llegada); devuelve (fila, envío anotado)."""
    run_r = nueva_ejecucion(["Q1", "Q2"])
    run_r.por_tanda = 0
    est = mod.estado_ronda(run_r)
    est["red"] = "Instagram"
    est["anillo"] = [("cuenta_q1", "Q1"), ("cuenta_q2", "Q2")]
    guardados = {n: getattr(mod, n) for n in ("app_instalada", "leer_cuenta_ig")}
    guardados_ig = {n: getattr(mod._ig, n) for n in ("esperar_inicio", "volver_al_inicio")}
    mod.app_instalada = lambda tel, paquete: True
    mod.leer_cuenta_ig = lambda tel: ("cuenta_q1", "Cuenta Q1")
    mod._ig.esperar_inicio = lambda tel: None
    mod._ig.volver_al_inicio = lambda tel: None
    try:
        filas_r = mod.ejecutar(TelEjecutar("Q1", run_r), {**mod.PARAMETROS, "revisar_recibido": False, "_no_enviar": previo})
    finally:
        for n, v in guardados.items():
            setattr(mod, n, v)
        for n, v in guardados_ig.items():
            setattr(mod._ig, n, v)
    return filas_r[0], est["envios"].get(mod.clave_cuenta("Instagram", "cuenta_q1"), {}).get("estado")


fila, anotado = reintento_con("no (destino no disponible)")
caso("reintento real: destino no disponible sigue «no (destino…)», error, y quien recibe sabe que no salió",
     fila["enviado"] == "no (destino no disponible)" and fila["estado"] == "error" and anotado == "error",
     (fila["enviado"], fila["estado"], anotado))
fila, anotado = reintento_con("dudoso")
caso("reintento real: dudoso sigue dudoso",
     fila["enviado"].startswith("dudoso") and anotado == "dudoso", (fila["enviado"], anotado))
fila, anotado = reintento_con("sí")
caso("reintento real: enviado → «sí (intento anterior)», correcto",
     fila["enviado"] == "sí (intento anterior)" and fila["estado"] == "correcto" and anotado == "enviado",
     (fila["enviado"], fila["estado"], anotado))
fila, anotado = reintento_con(True)  # valor de antes del 7-12-2026
caso("reintento real: el valor antiguo (True) se lee como enviado", fila["enviado"] == "sí (intento anterior)"
     and anotado == "enviado", (fila["enviado"], anotado))

# --- 7-12-2026: Instagram sin sesión, bienvenida en indonesio (S9 1234567 y 3241343443443498) ---
for texto in ("Gabung Instagram", "Saya sudah punya profil", "Join Instagram"):
    caso(f"sin sesión: «{texto}»", mod._ig.SIN_SESION.match(texto) is not None)
caso("sin sesión: «Mulai» sola no basta (es demasiado común)", mod._ig.SIN_SESION.match("Mulai") is None)

fallos = [n for n, ok in resultados if not ok]
print(f"\n{len(resultados) - len(fallos)}/{len(resultados)} casos correctos")
sys.exit(1 if fallos else 0)
