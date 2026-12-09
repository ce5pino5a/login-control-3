"""Prueba «Las más recientes (me gusta a cada una)» de Facebook en UN teléfono, sin dar ningún me gusta.

Recorre la pestaña Todo del perfil con el motor real (scripts\\_ronda_facebook.py) a través del puente de la
ventana de Login Control: baja de publicación en publicación igual que la ronda y, en lugar de dar me gusta,
solo lee si cada una ya lo tiene. NUNCA toca Me gusta, Compartir, Comentar ni Seguir (solo desliza, y nunca
empezando sobre una barra de botones). Al terminar sale del perfil y deja el teléfono en la pantalla de inicio.

El puente no puede abrir enlaces (no tiene permiso de shell): antes de empezar, abre a mano el perfil en el
teléfono (por ejemplo tocando su nombre en una publicación). La herramienta lo sube hasta arriba ella sola.

Uso (desde la carpeta del proyecto, con la ventana abierta):
    .\\.venv\\Scripts\\python.exe .preparacion-pruebas\\herramientas\\probar_feed_facebook.py <serie> "<Nombre del perfil>" [publicaciones]

La pantalla de cada publicación se guarda en .preparacion-pruebas\\cuentas_probadas\\casos_facebook.
"""
import os
import re
import sys
import threading
import time
import traceback
import types

sys.stdout.reconfigure(encoding="utf-8")
HERR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "puente_ronda.py")
ns = {"__name__": "puente", "__file__": HERR}
with open(HERR, encoding="utf-8") as f:
    exec(compile(f.read().split('if __name__ != "__main__":')[0], HERR, "exec"), ns)

if len(sys.argv) < 3:
    print(__doc__)
    sys.exit(2)
serie, nombre = sys.argv[1], sys.argv[2].strip()
cantidad = int(sys.argv[3]) if len(sys.argv) > 3 else 10
ctrl = ns["CtrlPuente"](serie)
run = types.SimpleNamespace(stop=threading.Event(), progreso=lambda *a, **k: None,
                            emit=lambda tipo, texto=None, *a, **k: print(f"   · {texto}", flush=True) if tipo == "log" else None)
SALIDA = os.path.join(ns["SALIDA"], "cuentas_probadas")
os.makedirs(SALIDA, exist_ok=True)
tel = ns["Telefono"](ctrl, serie, {"capture_dir": SALIDA}, run)
mod = ns["Script"](os.path.join(ns["RAIZ"], "scripts", "_ronda_facebook.py")).modulo
ctrl.screenshot(serie)  # fija la escala de las coordenadas de captura
slug = re.sub(r"\W+", "_", mod._plano(nombre)).strip("_")[:30]
registro = []


def interactuar_sin_tocar(tel, p, fila, tipo, localizar, propia=""):
    """En lugar de dar me gusta, lee el botón de la publicación elegida (mismas lecturas que la ronda)."""
    estado = mod.estado_inicial(tel, localizar, tipo)  # Dudoso si no se distingue: la ronda lo anota y sigue
    like = localizar()["like"]
    n = len(registro) + 1
    mod.guardar_caso(tel, f"{slug}_feed{n:02d}")
    texto = (f"{n:2d}. Me gusta en {like['limites']} → {'ya tiene me gusta' if estado else 'sin me gusta'} "
             f"(Facebook dice «{like.descripcion[:70]}»)")
    registro.append(texto)
    print(f"   >> {texto}", flush=True)
    return estado


def perfil_a_la_vista(es):
    titulo = any(mod._plano(e.texto or e.descripcion) == mod._plano(nombre) for e in es if e["limites"][3] < 200)
    return (titulo or mod.nombre_perfil(es) == nombre) and mod.buscar_pestana(es, "primera") is not None


def subir_al_principio(intentos=20):
    """Baja la lista (gestos lentos, nunca sobre botones) hasta ver la foto del perfil y sus pestañas."""
    for _ in range(intentos):
        es = mod.leer(tel)
        imagen = mod.capturar(tel)
        pestana = mod.buscar_pestana(es, "primera")
        # Arriba del todo las pestañas aún no van pegadas bajo la barra (con el perfil bajado, sí).
        if pestana is not None and pestana["limites"][1] > imagen.height * .3:
            return
        arriba, abajo = mod.zona_feed(es, imagen.height)
        mod.desplazar_feed(tel, es, imagen, -int((abajo - arriba) * .6))
    raise RuntimeError("no se llegó a la parte de arriba del perfil")


mod.interactuar = interactuar_sin_tocar
p = {**mod.PARAMETROS, "cuentas": ["prueba"], "seleccion_posts": mod.FEED_RECIENTES, "posts_a_ver": cantidad,
     "revertir_prueba": False, "compartir": False, "pausa_min": 0.3, "pausa_max": 0.6}
fila = {"cuenta": nombre, "perfil": nombre, "estado": "correcto", "reels revisados": 0, "reels completos": 0,
        "me gusta": 0, "compartidos": 0, "revertidos": 0, "feed": "", "notas": ""}
t0 = time.monotonic()
resultado = "sin empezar"
try:
    if not perfil_a_la_vista(mod.leer(tel)):
        raise RuntimeError(f"el teléfono no muestra el perfil de {nombre}: ábrelo a mano y vuelve a ejecutar")
    subir_al_principio()
    mod.ronda_feed(tel, p, fila, nombre, "")
    resultado = "OK"
except Exception as e:
    resultado = f"FALLO {type(e).__name__}: {e}"
    traceback.print_exc(limit=4)
finally:
    try:
        mod.salir_del_perfil(tel)
    except Exception as e:
        print(f"no se pudo salir del perfil: {e}")
    tel.tecla("inicio")
print(f"\n[{resultado}] {nombre} en {serie}: {time.monotonic() - t0:.0f} s · {fila['feed']}")
if fila["notas"]:
    print("notas:", fila["notas"])
for linea in registro:
    print("  ", linea)
print("teléfono devuelto a la pantalla de inicio")
