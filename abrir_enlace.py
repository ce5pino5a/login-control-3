"""Abre un enlace en todos los teléfonos conectados y dice en cuáles se ve.

    abrir_enlace.py <enlace> [paquete de la app] [texto que debe verse]

Ejemplo: abrir_enlace.py https://www.facebook.com/... com.facebook.katana "Login Project"
Si Android pregunta con qué app abrirlo, elige esa app "solo una vez". No acepta condiciones ni
inicia sesión: esos teléfonos quedan anotados para que lo hagas tú.
"""
import shlex
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from core import adb as m
from core import config

WAIT = 30  # segundos como mucho por teléfono
LOGIN_HINTS = ("Log in", "Iniciar sesión", "Meta Terms and Privacy Policy", "Welcome to Chrome",
               "Mobile number or email", "Create new account")


def label(e):
    return (e["texto"] or e["descripcion"]).strip()


def elements(a, serial):
    for _ in range(3):
        try:
            return m.ui_elements(a.ui_dump(serial))
        except RuntimeError:
            time.sleep(1)
    return []


def open_on(a, serial, url, package, expected):
    pkg = ""
    if package and package in a.shell(serial, f"pm list packages {package}"):
        pkg = f" -p {package}"
    a.shell(serial, "input keyevent 224")  # encender la pantalla
    a.shell(serial, f"am start -a android.intent.action.VIEW -d {shlex.quote(url)}{pkg}", timeout=20)
    end = time.time() + WAIT
    texts = []
    while time.time() < end:
        time.sleep(2.5)
        els = elements(a, serial)
        texts = [label(e) for e in els if label(e)]
        if expected and any(expected in t for t in texts):
            return "ok"
        if "Open with" in texts or "Abrir con" in texts:  # menú de Android: esa app, solo una vez
            choice = next((e for e in els if label(e) and label(e) not in ("Open with", "Abrir con", "Information",
                                                                            "Información", "Just once", "Solo una vez",
                                                                            "Always", "Siempre")), None)
            if choice:
                a.input(serial, "tap {} {}".format(*choice["centro"]))
                time.sleep(1)
                once = next((e for e in elements(a, serial) if label(e) in ("Just once", "Solo una vez")), None)
                if once:
                    a.input(serial, "tap {} {}".format(*once["centro"]))
            continue
        dismiss = next((e for e in els if label(e) == "Dismiss update dialog"), None)
        if dismiss:  # Google Play quiere bajar archivos de la app: se cierra el aviso
            a.input(serial, "tap {} {}".format(*dismiss["centro"]))
            continue
        if any(t in texts for t in LOGIN_HINTS):
            return "pide aceptar condiciones o iniciar sesión (hazlo tú en ese teléfono)"
        if not expected and texts:
            return "abierto"
    if "launcher" in a.shell(serial, "dumpsys window | grep -m1 mCurrentFocus"):
        return "la app no se abrió: ábrela una vez en ese teléfono e inicia sesión"
    return "no se vio el perfil · en pantalla: " + ", ".join(texts[:6])


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    url = sys.argv[1]
    package = sys.argv[2] if len(sys.argv) > 2 else ""
    expected = sys.argv[3] if len(sys.argv) > 3 else ""
    cfg = config.load()
    a = m.Adb(m.find_tool("adb", cfg["adb_path"]), int(cfg["adb_port"] or 0))
    a.refresh_servers()
    devices = [d for d in a.devices() if d.state == "device"]
    if not devices:
        print("No hay teléfonos conectados.")
        return 1
    print(f"Abriendo el enlace en {len(devices)} teléfonos…")
    with ThreadPoolExecutor(16) as ex:
        results = dict(zip((d.serial for d in devices), ex.map(lambda d: open_on(a, d.serial, url, package, expected),
                                                               devices)))
    a.close()
    ok = [s for s, r in results.items() if r in ("ok", "abierto")]
    print(f"\nListo en {len(ok)} de {len(devices)}.")
    for s, r in sorted(results.items()):
        if s not in ok:
            print(f"  {s}: {r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
