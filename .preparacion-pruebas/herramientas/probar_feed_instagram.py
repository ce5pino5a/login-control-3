"""Prueba «Las más recientes (me gusta a cada una)» en UN teléfono, sin dar ningún me gusta.

Recorre el feed de la cuenta con el motor real (scripts\\_ronda_instagram.py) a través del puente de la
ventana de Login Control: abre la primera publicación, baja de una en una igual que la ronda y, en lugar de
dar me gusta, solo lee si cada publicación ya lo tiene. NUNCA toca Me gusta, Repost, Seguir ni Compartir
(solo desliza el feed). Al terminar deja el teléfono en la pantalla de inicio.

Uso (desde la carpeta del proyecto, con la ventana abierta):
    .\\.venv\\Scripts\\python.exe .preparacion-pruebas\\herramientas\\probar_feed_instagram.py <serie> <cuenta> [publicaciones]

La pantalla de cada publicación se guarda en .preparacion-pruebas\\cuentas_probadas\\casos_instagram.
"""
import os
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
serie, cuenta = sys.argv[1], sys.argv[2].lstrip("@").lower()
cantidad = int(sys.argv[3]) if len(sys.argv) > 3 else 10
ctrl = ns["CtrlPuente"](serie)
run = types.SimpleNamespace(stop=threading.Event(), progreso=lambda *a, **k: None,
                            emit=lambda tipo, texto=None, *a, **k: print(f"   · {texto}", flush=True) if tipo == "log" else None)
SALIDA = os.path.join(ns["SALIDA"], "cuentas_probadas")
os.makedirs(SALIDA, exist_ok=True)
tel = ns["Telefono"](ctrl, serie, {"capture_dir": SALIDA}, run)
mod = ns["Script"](os.path.join(ns["RAIZ"], "scripts", "_ronda_instagram.py")).modulo
ctrl.screenshot(serie)  # fija la escala de las coordenadas de captura
registro = []


def interactuar_sin_tocar(tel, p, fila, tipo):
    """En lugar de dar me gusta, lee el corazón de la publicación elegida (mismas lecturas que la ronda)."""
    objetivo = tel._instagram_feed_objetivo
    es = mod.leer(tel)  # solo los elementos de la publicación elegida, como en la ronda
    like, repost = mod.controles(es, tipo, fila["cuenta"])
    imagen = mod.capturar(tel)
    estado = mod.estado_visual(imagen, like, "like", tipo)
    # 1-12-2026: también el Repost (solo lectura), para el repost en el feed.
    if repost is None:
        rep = "sin botón Repost"
    else:
        try:
            rep = "repost puesto" if mod.estado_visual(imagen, repost, "repost", tipo) else "sin repost"
        except mod.NoEncontrado as e:
            rep = f"repost DUDOSO ({e})"
    n = len(registro) + 1
    mod.guardar_caso(tel, f"{cuenta}_feed{n:02d}", es, imagen)
    texto = (f"{n:2d}. {objetivo['cabecera']} {list(objetivo['media']) or ''} → "
             f"{'ya tiene me gusta' if estado else 'sin me gusta'} (Instagram dice «{like.descripcion}»), {rep}")
    registro.append(texto)
    print(f"   >> {texto}", flush=True)
    return estado


# 4.º argumento «ronda» (1-12-2026): la ronda real del feed en modo REVERSIBLE (me gusta y repost en el feed):
# añade lo que falte, lo confirma y lo retira, comprobándolo. Sin él, solo lectura.
reversible = len(sys.argv) > 4 and sys.argv[4] == "ronda"
if not reversible:
    mod.interactuar = interactuar_sin_tocar
p = {**mod.PARAMETROS, "cuentas": [cuenta], "seleccion_posts": mod.FEED_RECIENTES, "posts_a_ver": cantidad,
     "revertir_prueba": reversible, "hacer_repost": True, "repost_en_feed": True, "pausa_min": 0.3, "pausa_max": 0.6}
fila = {"cuenta": cuenta, "estado": "correcto", "reels revisados": 0, "reels completos": 0, "me gusta": 0,
        "reposts": 0, "revertidos": 0, "feed": "", "notas": ""}
t0 = time.monotonic()
try:
    tel.abrir_app(mod.PAQUETE)
    tel.pausa(3)
    mod.volver_al_inicio(tel)
    mod.ir_a_cuenta(tel, cuenta)
    mod.ronda_feed(tel, p, fila)
    resultado = "OK"
except Exception as e:
    resultado = f"FALLO {type(e).__name__}: {e}"
    traceback.print_exc(limit=4)
finally:
    try:
        mod.volver_al_inicio(tel)
    except Exception as e:
        print(f"no se pudo volver a la navegación principal: {e}")
    tel.tecla("inicio")
print(f"\n[{resultado}] @{cuenta} en {serie}: {time.monotonic() - t0:.0f} s · {fila['feed']}")
if fila["notas"]:
    print("notas:", fila["notas"])
for linea in registro:
    print("  ", linea)
print("teléfono devuelto a la pantalla de inicio")
