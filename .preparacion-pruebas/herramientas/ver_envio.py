"""Lectura de la pantalla por el puente de la ventana para «Envío de mensaje» (solo lee; no toca nada).

Uso: python ver_envio.py <serie> <nombre> [filtro]
Guarda .preparacion-pruebas/envio_de_mensaje/<nombre>_<serie>.json y .png (mismo formato que ver_fb.py)
e imprime los elementos sin las barras de Android. Con filtro, solo las líneas que lo contienen.
"""
import base64
import json
import os
import sys
import urllib.error
import urllib.request

if __name__ != "__main__":
    raise ImportError("ver_envio.py es un programa")

sys.stdout.reconfigure(encoding="utf-8")
RAIZ = r"C:\Users\DATA\Desktop\Login Control 3.0"
SALIDA = os.path.join(RAIZ, ".preparacion-pruebas", "envio_de_mensaje")
ESTADO = os.path.join(os.path.expanduser("~"), ".logincontrol", "bridge.json")
SISTEMA = {"clock", "wifi_combo", "mobile_signal", "battery", "battery_percentage_view", "recent_apps",
           "back", "home", "trigger_layout_container", "trigger_layout", "navigation_bar_frame"}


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


serie, nombre = sys.argv[1], sys.argv[2]
filtro = sys.argv[3].lower() if len(sys.argv) > 3 else ""
os.makedirs(SALIDA, exist_ok=True)
base = os.path.join(SALIDA, f"{nombre}_{serie}")
es = puente("elementos", serie=serie)
es = json.loads(es) if isinstance(es, str) else es
if nombre == "-":  # solo mirar, sin guardar
    print(f"{len(es)} elementos (sin guardar)")
else:
    with open(base + ".json", "w", encoding="utf-8") as f:
        json.dump(es, f, ensure_ascii=False, indent=1)
    try:
        cap = puente("captura", serie=serie)
    except RuntimeError as e:  # Mensajes de Instagram en RFCN1040HHA no se deja capturar
        print(f"{len(es)} elementos → {base}.json (sin captura: {e})")
    else:
        with open(base + ".png", "wb") as f:
            f.write(base64.b64decode(cap["png_base64"]))
        print(f"{len(es)} elementos · captura {cap['ancho']}x{cap['alto']} "
              f"(real {cap['ancho_real']}x{cap['alto_real']}) → {base}.*")
for i, e in enumerate(es):
    if e.get("id") in SISTEMA or (e["limites"][3] <= 56 and not e.get("texto")):
        continue
    if (e.get("descripcion") or "").startswith(("System UI notification", "SIM manager", "Configuration update")):
        continue
    banderas = "".join(c for c, k in (("t", "tocable"), ("S", "seleccionado"), ("M", "marcado"), ("F", "foco"))
                       if e.get(k))
    ident = e.get("id") or ""
    ident = "" if ident in ("", "(name removed)") else f" id={ident}"
    linea = (f"{i:3} {str(e['limites']):22} {e.get('clase', '')[:12]:12} {banderas:3}{ident}"
             f" T={e.get('texto', '')[:70]!r} D={e.get('descripcion', '')[:110]!r}")
    if filtro and filtro not in linea.lower():
        continue
    print(linea)
