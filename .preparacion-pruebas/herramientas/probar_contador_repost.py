"""Prueba REVERSIBLE del contador de reposts en UN teléfono (1-12-2026).

Abre el reel N de la cuenta (por defecto el 3), lo pausa, lee el contador «Reposted N times»/«Reposteado N veces»
y el estado visual del botón; toca Repost UNA vez, sigue el contador unos segundos; vuelve a tocar para quitarlo
y sigue el contador otra vez. Si aparece cualquier aviso o diálogo, se para sin tocar nada más.
Al terminar deja el teléfono en la pantalla de inicio.

Uso (desde la carpeta del proyecto, con la ventana abierta):
    .\\.venv\\Scripts\\python.exe .preparacion-pruebas\\herramientas\\probar_contador_repost.py <serie> <cuenta> [reel]
"""
import os
import re
import sys
import threading
import time
import types

sys.stdout.reconfigure(encoding="utf-8")
HERR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "puente_ronda.py")
ns = {"__name__": "puente", "__file__": HERR}
with open(HERR, encoding="utf-8") as f:
    exec(compile(f.read().split('if __name__ != "__main__":')[0], HERR, "exec"), ns)

serie, cuenta = sys.argv[1], sys.argv[2].lstrip("@").lower()
numero = int(sys.argv[3]) if len(sys.argv) > 3 else 3
# modo: «contador» (por defecto, lo de arriba), «leer» (solo lee me gusta/repost, no toca nada) o «ronda»
# (el interactuar real del script con revertir_prueba=True: añade lo que falte, lo confirma y lo retira).
modo = sys.argv[4] if len(sys.argv) > 4 else "contador"
ctrl = ns["CtrlPuente"](serie)
run = types.SimpleNamespace(stop=threading.Event(), progreso=lambda *a, **k: None,
                            emit=lambda tipo, texto=None, *a, **k: print(f"   · {texto}", flush=True) if tipo == "log" else None)
SALIDA = os.path.join(ns["SALIDA"], "cuentas_probadas")
tel = ns["Telefono"](ctrl, serie, {"capture_dir": SALIDA}, run)
mod = ns["Script"](os.path.join(ns["RAIZ"], "scripts", "_ronda_instagram.py")).modulo
ctrl.screenshot(serie)


def foto(etiqueta):
    es = mod.leer(tel)
    img = mod.capturar(tel)
    like, repost = mod.controles(es, "reel", cuenta)
    cont = next((e.descripcion for e in es if e.id == "repost_count"), None)
    extra = [f"{e.id}:{(e.texto or e.descripcion)[:60]!r}" for e in es
             if e.id.startswith("igds_") or "dialog" in e.id or "toast" in e.id or "snackbar" in e.id]
    try:
        visual = mod.estado_visual(img, repost, "repost", "reel")
    except mod.NoEncontrado as e:
        visual = f"dudoso ({e})"
    print(f"[{time.strftime('%H:%M:%S')}] {etiqueta}: contador={cont!r} visual={visual} avisos={extra}", flush=True)
    mod.guardar_caso(tel, f"contador_{etiqueta}", es, img)
    return es, img, repost, cont, extra


resultado = "sin terminar"
try:
    tel.abrir_app(mod.PAQUETE)
    tel.pausa(3)
    mod.volver_al_inicio(tel)
    mod.ir_a_cuenta(tel, cuenta)
    mod.abrir_pestana(tel, "Reels")
    tel.esperar(id="action_bar_title", texto=cuenta, exacto=True)
    cards = mod.cuadricula(tel, "reel", cuenta, numero)
    perfil = mod.capturar(tel)
    tel.tocar(cards[numero - 1])
    imagen = mod.esperar_cambio(tel, perfil)
    tel.tocar((imagen.width * 0.35, imagen.height * 0.32))  # pausa, igual que la ronda
    tel.esperar(id="clips_author_username", texto=re.compile(r"^" + re.escape(cuenta) + r"\s*$"))
    tel.esperar(segundos=5, id="clips_pause_button", desc=mod.REPRODUCIR, exacto=True)
    tel.pausa(1)
    es, img, repost, cont0, _ = foto("antes")
    inicio, _, _ = mod.leer_estados(tel, {"cuenta": cuenta}, "reel", True)
    if modo == "leer":
        resultado = f"lectura del reel {numero}: {inicio}"
    elif modo == "ronda":
        fila = {"cuenta": cuenta, "estado": "correcto", "reels revisados": 0, "reels completos": 0, "me gusta": 0,
                "reposts": 0, "revertidos": 0, "feed": "", "notas": ""}
        p = {**mod.PARAMETROS, "revertir_prueba": True, "hacer_repost": True, "pausa_min": .5, "pausa_max": 1}
        try:
            mod.interactuar(tel, p, fila, "reel")
        finally:
            foto("final")
        resultado = (f"ronda reversible en el reel {numero}: me gusta {fila['me gusta']}, reposts {fila['reposts']}, "
                     f"revertidos {fila['revertidos']}, notas {fila['notas']!r}")
    elif inicio.get("repost", True):
        resultado = f"el reel {numero} ya tiene repost (o es dudoso: {inicio}); no se toca nada"
    else:
        tel.tocar(repost)
        avisos = []
        for i in range(6):
            time.sleep(.7)
            _, _, _, cont, avisos = foto(f"tras_repost_{i}")
            if avisos:
                break
        if any(a.startswith("igds_headline_headline:") and not mod.AVISO_REPOST.match(a.split(":", 1)[1].strip("'\""))
               for a in avisos):
            resultado = "apareció un aviso tras el repost; no se toca nada más (repost puesto)"
        else:
            mod.cerrar_aviso_repost(tel)
            time.sleep(1)
            es, img, repost, cont1, avisos = foto("antes_de_quitar")
            if avisos:
                resultado = "hay un aviso en pantalla; no se quita el repost"
            else:
                tel.tocar(repost)
                for i in range(6):
                    time.sleep(.7)
                    _, _, _, cont, avisos = foto(f"tras_quitar_{i}")
                    if avisos:
                        break
                resultado = f"contador: antes {cont0!r} → con repost {cont1!r} → al quitar {cont!r}; avisos al final {avisos}"
except Exception as e:
    resultado = f"FALLO {type(e).__name__}: {e}"
finally:
    try:
        mod.volver_al_inicio(tel)
    except Exception as e:
        print(f"no se pudo volver a la navegación principal: {e}")
    tel.tecla("inicio")
print("\nRESULTADO:", resultado)
print("teléfono devuelto a la pantalla de inicio")
