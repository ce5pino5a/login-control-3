"""Prueba una cuenta nueva de Instagram en UN teléfono antes de lanzarla en toda la granja.

Recorre los reels de la cuenta con el motor real (scripts\\_ronda_instagram.py) a través del puente
de la ventana de Login Control: abre cada reel, lo ve completo (barra de progreso o, si no tiene,
por tiempo) y lee si ya tiene Me gusta / Repost. NUNCA toca Me gusta, Repost, Seguir ni Compartir
(solo reproducir/pausar). Al terminar deja el teléfono en la pantalla de inicio.

Uso (desde la carpeta del proyecto, con la ventana abierta):
    .\\.venv\\Scripts\\python.exe .preparacion-pruebas\\herramientas\\probar_cuenta_instagram.py <serie> <cuenta> [reels]

Si un reel queda «dudoso», su pantalla y sus elementos se guardan en
.preparacion-pruebas\\cuentas_probadas\\casos_instagram para estudiarla y añadirla a las pruebas.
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
reels = int(sys.argv[3]) if len(sys.argv) > 3 else 4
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
    """En lugar de dar me gusta y repost, solo lee su estado (con el reintento de fotograma del motor)."""
    inicio, like, repost = mod.leer_estados(tel, fila, tipo, True)
    partes = []
    for accion, nombre, boton in (("like", "me gusta", like), ("repost", "repost", repost)):
        if boton is None:
            partes.append(f"{nombre}: no hay botón")
        elif accion in inicio:
            partes.append(f"{nombre} {'ya puesto' if inicio[accion] else 'sin poner'}")
        else:
            partes.append(f"{nombre} DUDOSO (la ronda no lo tocaría; pantalla guardada)")
    texto = ", ".join(partes)
    # Pantalla de cada reel, para poder comprobar a ojo cualquier lectura.
    mod.guardar_caso(tel, f"{cuenta}_reel{fila['reels revisados'] + 1}", mod.leer(tel), mod.capturar(tel))
    registro.append(f"{tipo} {fila['reels revisados'] + 1}: {texto}")
    print(f"   >> {registro[-1]}", flush=True)
    return False  # seguir con el siguiente reel aunque ya tuviera todo


mod.interactuar = interactuar_sin_tocar
p = {**mod.PARAMETROS, "cuentas": [cuenta], "reels_por_cuenta": reels, "ver_reel_completo": True,
     "limite_reel_segundos": 240, "revertir_prueba": False, "pausa_min": 0.3, "pausa_max": 0.6}
fila = {"cuenta": cuenta, "estado": "correcto", "reels revisados": 0, "reels completos": 0, "me gusta": 0,
        "reposts": 0, "revertidos": 0, "feed": "", "notas": ""}
t0 = time.monotonic()
try:
    tel.abrir_app(mod.PAQUETE)
    tel.pausa(3)
    mod.volver_al_inicio(tel)
    mod.ir_a_cuenta(tel, cuenta)
    mod.ronda_reels(tel, p, fila)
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
print(f"\n[{resultado}] @{cuenta} en {serie}: {time.monotonic() - t0:.0f} s · reels revisados "
      f"{fila['reels revisados']} de {reels}, completos por la barra {fila['reels completos']}")
if fila["notas"]:
    print("notas:", fila["notas"])
for linea in registro:
    print("  -", linea)
print("teléfono devuelto a la pantalla de inicio")
