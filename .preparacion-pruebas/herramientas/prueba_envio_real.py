"""Prueba REAL de «Envío de mensaje» en unos pocos teléfonos, a través del puente de la ventana de Login Control.

ENVÍA MENSAJES DE VERDAD entre las cuentas de esos teléfonos: úsala solo cuando el usuario lo haya pedido.
Usa el motor real (core.motor.Ejecucion, modo «a la vez», 1 reintento automático) y el script real
(scripts/envio_de_mensaje.py); solo cambia cómo llegan las órdenes a los teléfonos (el puente, en
coordenadas de captura). El puente no cierra apps: antes de empezar cada teléfono vuelve a la navegación
principal de la app. Las pantallas que guarda el script van a .preparacion-pruebas/envio_de_mensaje/prueba_real.

Uso (con la ventana abierta):
    .\\.venv\\Scripts\\python.exe .preparacion-pruebas\\herramientas\\prueba_envio_real.py --enviar <red> <perfil> <n> <serie> <serie> [...]
"""
import os
import sys
import threading
import time
import types

sys.stdout.reconfigure(encoding="utf-8")
HERR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "puente_ronda.py")
ns = {"__name__": "puente", "__file__": HERR}
with open(HERR, encoding="utf-8") as f:
    exec(compile(f.read().split('if __name__ != "__main__":')[0], HERR, "exec"), ns)

if len(sys.argv) < 7 or sys.argv[1] != "--enviar":
    print(__doc__)
    sys.exit(2)
red, perfil, n, series = sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5:]
RAIZ = ns["RAIZ"]
from core.motor import Ejecucion, Script, Telefono  # noqa: E402


class AdbVarios(ns["AdbPuente"]):
    def shell(self, serial, comando, timeout=30):
        if comando.startswith("am force-stop "):
            return ""  # el puente no cierra apps (se vuelve a la navegación principal antes de empezar)
        if comando.startswith(("pm list packages", "settings ")):
            raise RuntimeError("el puente no tiene shell")
        return super().shell(serial, comando, timeout)

    shell_checked = shell


class CtrlVarios(ns["CtrlPuente"]):
    def __init__(self, series):
        self.adb = AdbVarios(series[0])
        self.series = list(series)

    def ready(self):
        return list(self.series)

    def refresh(self):
        pass


SALIDA = os.path.join(RAIZ, ".preparacion-pruebas", "envio_de_mensaje", "prueba_real")
os.makedirs(SALIDA, exist_ok=True)
ctrl = CtrlVarios(series)
for serie in series:
    ctrl.screenshot(serie)  # fija la escala de las coordenadas de captura
cfg = {"capture_dir": SALIDA, "script_captura_error": False}
script = Script(os.path.join(RAIZ, "scripts", "envio_de_mensaje.py"))
motor = script.modulo._envio
t0 = time.monotonic()


def evento(tipo, dato):
    if tipo == "log":
        print(f"[{time.monotonic() - t0:6.0f} s] {dato}", flush=True)
    elif tipo == "fila":
        print(f"[{time.monotonic() - t0:6.0f} s] FILA {dato}", flush=True)
    elif tipo == "estado":
        print(f"[{time.monotonic() - t0:6.0f} s] estado {dato[0]}: {dato[1]}", flush=True)


# Antes de empezar: cada teléfono abre la app y vuelve a su navegación principal (solo atrás).
falsa = types.SimpleNamespace(stop=threading.Event(), progreso=lambda *a, **k: None, emit=lambda *a, **k: None)
for serie in series:
    tel = Telefono(ctrl, serie, cfg, falsa)
    paquete = motor.PAQUETES[red]
    tel.abrir_app(paquete)
    tel.pausa(4)
    if red == "Instagram":
        motor._ig.volver_al_inicio(tel)
    else:
        motor._fb.salir_del_perfil(tel)
    print(f"{serie}: {paquete} lista", flush=True)

params = {**script.parametros, "red": red, "perfil": perfil, "numero_post": n, "espera_minutos": 10}
run = Ejecucion(ctrl, cfg, script, series, params, paralelo=True, on_event=evento, validar=False, historial=False,
                reintentos=1, pausa_reintentos=5)
run.start()
run.thread.join()
print("\nRESULTADO:", run.resumen)
for fila in run.filas:
    print(" -", {k: v for k, v in fila.items() if k not in ("ciclo",)})
print(f"pantallas guardadas en {SALIDA}")
