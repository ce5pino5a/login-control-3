"""Corre partes de la ronda de Instagram en un teléfono real a través de la ventana de Login Control.

Todo pasa por el puente local de la ventana (el mismo que usa el servidor MCP): lectura de pantalla,
capturas, toques y teclas. Así no se abre un segundo lector de accesibilidad en el teléfono.
Nunca da me gusta, ni hace repost, ni sigue: en «validar» las acciones sociales se sustituyen por
una lectura de los controles. Al terminar vuelve a la pantalla de inicio del teléfono.

Uso:
    python puente_ronda.py capturar <serie> <cuenta>   guarda pantallas en .preparacion-pruebas/<prefijo>_*.json/png
    python puente_ronda.py validar  <serie> <cuenta>   recorre reels y feed sin interacciones
"""
import base64
import io
import json
import os
import re
import sys
import threading
import time
import traceback
import types
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
RAIZ = r"C:\Users\DATA\Desktop\Login Control 3.0"
sys.path.insert(0, RAIZ)

from PIL import Image  # noqa: E402
from core.motor import Script, Telefono, NoEncontrado  # noqa: E402

ESTADO = os.path.join(os.path.expanduser("~"), ".logincontrol", "bridge.json")
SALIDA = os.path.join(RAIZ, ".preparacion-pruebas")
REJILLA = re.compile(r"^(?:Vista de cuadrícula|Grid view)$")


def puente(tool, **args):
    with open(ESTADO, encoding="utf-8") as f:
        info = json.load(f)
    req = urllib.request.Request(f"http://127.0.0.1:{info['port']}/call",
                                 data=json.dumps({"tool": tool, "args": args}).encode("utf-8"),
                                 headers={"Content-Type": "application/json", "X-Token": info["token"]})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        data = json.load(e)
    if not data.get("ok"):
        raise RuntimeError(data.get("error", "error del puente"))
    return data["result"]


class AdbPuente:
    """Lo que el motor pide a core.adb.Adb, traducido a herramientas del puente (coordenadas de captura)."""

    def __init__(self, serie):
        self.serie, self.tam = serie, None

    def shell(self, serial, comando, timeout=30):
        p = comando.split()
        if comando.startswith("input tap "):
            puente("tocar", series=[serial], x=int(float(p[2])), y=int(float(p[3])))
        elif comando.startswith("input swipe "):
            x1, y1, x2, y2 = (int(float(v)) for v in p[2:6])
            puente("deslizar", series=[serial], x1=x1, y1=y1, x2=x2, y2=y2, ms=int(p[6]) if len(p) > 6 else 300)
        elif comando.startswith("input keyevent "):
            for k in p[2:]:
                puente("tecla", series=[serial], tecla=k)
        elif comando.startswith("input text "):
            puente("escribir", series=[serial], texto=comando[len("input text "):])
        elif comando.startswith("monkey "):
            puente("abrir_app", series=[serial], paquete=p[p.index("-p") + 1])
        else:
            raise RuntimeError(f"orden no admitida en esta prueba: {comando}")
        return ""

    shell_checked = shell

    def text_commands(self, serial, texto):
        return [f"input text {texto}"]

    def screen_size(self, serial):
        return self.tam


class CtrlPuente:
    def __init__(self, serie):
        self.adb = AdbPuente(serie)

    def elements(self, serial):
        r = puente("elementos", serie=serial)
        return json.loads(r) if isinstance(r, str) else r

    def screenshot(self, serial, max_side=None):
        r = puente("captura", serie=serial)
        img = Image.open(io.BytesIO(base64.b64decode(r["png_base64"])))
        img.load()
        self.adb.tam = img.size
        return img.convert("RGB"), 1.0

    def label(self, serial):
        return serial

    def ready(self):
        return [self.adb.serie]


if __name__ != "__main__":
    raise ImportError("puente_ronda.py maneja un teléfono real: ejecútalo como programa, no lo importes")
modo, serie, cuenta = sys.argv[1], sys.argv[2], sys.argv[3]
prefijo = sys.argv[4] if len(sys.argv) > 4 else "ingles"
ctrl = CtrlPuente(serie)
run = types.SimpleNamespace(stop=threading.Event(), progreso=lambda *a, **k: None,
                            emit=lambda tipo, texto=None, *a, **k: print("   ·", texto) if tipo == "log" else None)
tel = Telefono(ctrl, serie, {"capture_dir": os.path.dirname(os.path.abspath(__file__))}, run)
mod = Script(os.path.join(RAIZ, "scripts", "_ronda_instagram.py")).modulo
ctrl.screenshot(serie)  # fija la escala de las coordenadas de captura


def guardar(nombre, es=None):
    es = mod.leer(tel) if es is None else es
    ruta = os.path.join(SALIDA, f"{prefijo}_{nombre}.json")
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump([dict(e) for e in es], f, ensure_ascii=False, indent=1)
    mod.capturar(tel).save(ruta[:-5] + ".png")
    print(f"\n== {nombre} ({len(es)} elementos) → {os.path.basename(ruta)}")
    return es


def mostrar(es, ids=()):
    for e in es:
        if e.id in ids or "repost" in (e.descripcion + e.texto).lower():
            print(f"  {e.id or e.get('clase')}: texto={e.texto!r} desc={e.descripcion!r}{' ACTIVO' if e.activo else ''}")


def paso(nombre, fn):
    try:
        return fn()
    except Exception as e:  # se guarda la pantalla para ver qué texto no coincidió
        print(f"\n!! falló «{nombre}»: {type(e).__name__}: {e}")
        traceback.print_exc(limit=3)
        try:
            mostrar(guardar(f"fallo_{nombre}"), ("action_bar_title", "row_search_user_username", "profile_tab_icon_view"))
        except Exception as e2:
            print(f"   (no se pudo guardar la pantalla: {e2})")
        return None


def capturar():
    paso("ir_a_cuenta", lambda: mod.ir_a_cuenta(tel, cuenta))
    mostrar(guardar("perfil"), ("action_bar_title", "profile_tab_icon_view"))
    paso("pestana_reels", lambda: mod.abrir_pestana(tel, "Reels"))
    mostrar(guardar("perfil_reels"), ("profile_tab_icon_view", "preview_clip_thumbnail"))

    def rejilla():
        tel.tocar(tel.esperar(id="profile_tab_icon_view", desc=REJILLA))
        tel.esperar(segundos=8, id="profile_tab_icon_view", desc=REJILLA, activo=True)
    paso("pestana_publicaciones", rejilla)
    mostrar(guardar("perfil_publicaciones"), ("profile_tab_icon_view", "image_button"))

    def foto():
        celdas = sorted((e for e in mod.leer(tel) if e.id == "image_button" and not e.descripcion.startswith("Reel")
                         and e["limites"][3] - e["limites"][1] >= 150), key=lambda e: (e["limites"][1], e["limites"][0]))
        if not celdas:
            raise RuntimeError("no hay una foto completa visible en la cuadrícula")
        print(f"\nabriendo la foto: {celdas[0].descripcion!r}")
        tel.tocar(celdas[0])
        tel.esperar(segundos=10, id="row_feed_photo_profile_name")
        mostrar(guardar("foto_abierta"), ("row_feed_profile_header", "row_feed_photo_profile_name", "row_feed_button_like"))
        tel.atras()
    paso("abrir_foto", foto)

    def reel():
        mod.abrir_pestana(tel, "Reels")
        celdas = sorted((e for e in mod.leer(tel) if e.id == "preview_clip_thumbnail" and cuenta in e.descripcion
                         and e["limites"][3] - e["limites"][1] >= 150), key=lambda e: (e["limites"][1], e["limites"][0]))
        if not celdas:
            raise RuntimeError("no hay un reel propio completo visible")
        print(f"\nabriendo el reel: {celdas[0].descripcion!r}")
        perfil = mod.capturar(tel)
        tel.tocar(celdas[0])
        imagen = mod.esperar_cambio(tel, perfil)
        tel.tocar((imagen.width * 0.35, imagen.height * 0.32))  # pausa, igual que la ronda
        tel.esperar(segundos=10, id="clips_author_username")
        tel.pausa(1)
        mostrar(guardar("reel_pausado"), ("clips_author_username", "like_button", "clips_pause_button", "scrubber"))
        tel.atras()
    paso("abrir_reel", reel)


def validar():
    """La ronda real, con las acciones sociales cambiadas por una lectura de los controles."""
    registro = []

    def interactuar_sin_tocar(tel, p, fila, tipo):
        es = mod.leer(tel)
        like, repost = mod.controles(es, tipo, fila["cuenta"])
        img = mod.capturar(tel)
        estados = {}
        for nombre, boton in (("me gusta", like), ("repost", repost)):
            if boton is None:
                estados[nombre] = "sin control"
                continue
            try:
                estados[nombre] = "activo" if mod.estado_visual(img, boton, "like" if nombre == "me gusta" else "repost", tipo) else "inactivo"
            except NoEncontrado as e:
                estados[nombre] = f"ambiguo: {e}"
        registro.append(f"{tipo}: autor @{fila['cuenta']} confirmado · me gusta desc={like.descripcion!r} "
                        f"· repost desc={repost.descripcion if repost else None!r} · estados {estados}")
        guardar(f"validacion_{tipo}", es)
        return False

    mod.interactuar = interactuar_sin_tocar
    for seleccion_posts in ("Primera publicación", "Recorrer y elegir al azar"):
        # ver reel completo lee la barra de vídeo a la escala de la ventana; aquí se deja apagado.
        p = {**mod.PARAMETROS, "cuentas": [cuenta], "reels_por_cuenta": 1, "ver_reel_completo": False,
             "limite_reel_segundos": 180, "seleccion_posts": seleccion_posts, "posts_a_ver": 3,
             "pausa_min": 0.3, "pausa_max": 0.6}
        fila = {"cuenta": cuenta, "estado": "correcto", "reels revisados": 0, "reels completos": 0,
                "me gusta": 0, "reposts": 0, "revertidos": 0, "feed": "", "notas": ""}
        inicio = time.monotonic()
        try:
            mod.ir_a_cuenta(tel, cuenta)
            if seleccion_posts == "Primera publicación":
                mod.ronda_reels(tel, p, fila)
            mod.ronda_feed(tel, p, fila)
            resultado = "OK"
        except Exception as e:
            resultado = f"FALLO {type(e).__name__}: {e}"
            traceback.print_exc(limit=3)
            paso("tras_fallo", lambda: guardar(f"validacion_fallo_{len(registro)}"))
        print(f"\n[{resultado}] reels y feed ({seleccion_posts}) en {time.monotonic() - inicio:.0f} s · "
              f"reels revisados {fila['reels revisados']}, completos {fila['reels completos']}, "
              f"feed {fila['feed']!r}, post elegido {fila.get('post elegido')}, notas {fila['notas']!r}")
    print("\nControles leídos (sin tocar):")
    for linea in registro:
        print("  -", linea)


try:
    tel.abrir_app(mod.PAQUETE)
    tel.pausa(3)
    mod.volver_al_inicio(tel)  # Instagram puede reabrirse en otra pantalla (solo atrás)
    {"capturar": capturar, "validar": validar}[modo]()
finally:
    try:
        mod.volver_al_inicio(tel)
    except Exception as e:
        print(f"no se pudo volver a la navegación principal: {e}")
    tel.tecla("inicio")
    print("\nteléfono devuelto a la pantalla de inicio")
