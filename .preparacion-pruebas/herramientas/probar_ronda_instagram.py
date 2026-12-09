"""Pruebas sin teléfono de los cambios de _ronda_instagram.py para la cuenta personal.

Usa un teléfono simulado: no toca ningún dispositivo ni Instagram.
Las copias antiguas del script se borraron el 19-11-2026, así que solo se prueba la versión actual.
"""
import glob
import html
import json
import os
import py_compile
import re
import sys
import types

sys.stdout.reconfigure(encoding="utf-8")
RAIZ = r"C:\Users\DATA\Desktop\Login Control 3.0"
sys.path.insert(0, RAIZ)

from PIL import Image, ImageChops, ImageDraw, ImageStat  # noqa: E402
from core.motor import Script, Elemento, NoEncontrado, NoReintentable, _coincide  # noqa: E402

SCRIPTS = os.path.join(RAIZ, "scripts")
for archivo in ("_ronda_instagram.py", "ronda_instagram.py", "ronda_feed_practica.py"):
    py_compile.compile(os.path.join(SCRIPTS, archivo), doraise=True)

mod = Script(os.path.join(SCRIPTS, "_ronda_instagram.py")).modulo
normal = Script(os.path.join(SCRIPTS, "ronda_instagram.py"))
reversible = Script(os.path.join(SCRIPTS, "ronda_feed_practica.py"))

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
    """Reloj simulado: las esperas del script terminan sin dormir de verdad."""

    def __init__(self):
        self.t = 0.0

    def monotonic(self):
        self.t += 0.25
        return self.t

    def sleep(self, s):
        self.t += s


reloj = Reloj()
ACTUAL = {}


def estado_falso(imagen, elemento, accion, tipo):
    tel = ACTUAL["tel"]
    if hasattr(tel, "leer_estado"):  # teléfonos con contador (1-12-2026): la lectura del icono puede fallar
        return tel.leer_estado(accion)
    return tel.estado[accion]


for m in (mod,):
    m.time = types.SimpleNamespace(monotonic=reloj.monotonic, sleep=reloj.sleep)
    m.estado_visual = estado_falso

LIKE, REPOST, TARJETA, PAUSA = (540, 800), (540, 950), (95, 881), (201, 409)
ANCHO, ALTO = 576, 1280
BLANCO = Image.new("RGB", (ANCHO, ALTO), "white")


def el(texto="", desc="", id="", centro=(0, 0), limites=None):
    x, y = centro
    return {"texto": texto, "descripcion": desc, "id": id, "centro": [x, y],
            "limites": list(limites or (x - 20, y - 20, x + 20, y + 20))}


class FakeAdb:
    def __init__(self, tel):
        self.tel = tel

    def shell(self, serie, comando):
        m = re.fullmatch(r"input tap (\d+) (\d+)", comando)
        if m:
            self.tel.toque((int(m.group(1)), int(m.group(2))))


class FakeCtrl:
    def __init__(self, tel):
        self.tel, self.adb = tel, FakeAdb(tel)

    def elements(self, serie):
        self.tel.lecturas += 1
        return [dict(e) for e in self.tel.elementos_actuales()]

    def screenshot(self, serie):
        return (self.tel.imagenes.get(self.tel.modo, BLANCO),)


class FakeTel:
    serie = "SIMULADO"

    def __init__(self, cuenta="autor.x", modo="reel"):
        self.ctrl = FakeCtrl(self)
        self.cuenta, self.modo = cuenta, modo
        self.estado = {"like": False, "repost": False}
        self.efecto = True        # el toque cambia el estado
        self.aviso = None         # texto de un aviso de Instagram en pantalla
        self.aviso_tras = None    # acción tras la que aparece el aviso
        self.repost_desde = 1     # número de lectura desde la que se ve Repost
        self.lecturas = 0
        self.toques, self.logs = [], []
        self.al_tocar, self.al_atras, self.imagenes, self.extra = {}, {}, {}, {}

    def elementos_actuales(self):
        if self.modo == "reel":
            es = [el(self.cuenta, id="clips_author_username", centro=(100, 1100)),
                  el(desc="Me gusta", id="like_button", centro=LIKE)]
            if self.lecturas >= self.repost_desde:
                es.append(el(desc="Repost", id="clips_repost_button", centro=REPOST))
            if getattr(self, "reel_pausado", False):  # 4-12-2026: pausar_reel espera el botón Play
                es.append(el(desc="Play", id="clips_pause_button", centro=(288, 620)))
        else:
            es = list(self.extra.get(self.modo, []))
        if self.aviso:
            es.append(el(self.aviso, id="igds_headline_headline", centro=(288, 600)))
        return es

    def toque(self, punto):
        self.toques.append(punto)
        if punto in self.al_tocar:
            self.al_tocar[punto](self)
            return
        accion = {LIKE: "like", REPOST: "repost"}.get(punto)
        if accion and self.modo == "reel" and self.efecto and not self.aviso:
            self.estado[accion] = not self.estado[accion]
        if accion and accion == self.aviso_tras:
            self.aviso = "Inténtalo de nuevo más tarde"

    # Lo que el script usa de core.motor.Telefono
    def revisar(self):
        pass

    def tocar(self, objetivo, espera=0.6):
        x, y = objetivo.centro if isinstance(objetivo, dict) else objetivo
        self.toque((int(x), int(y)))

    def pausa(self, segundos, hasta=None):
        reloj.sleep(segundos)

    def log(self, texto):
        self.logs.append(str(texto))

    def progreso(self, paso):
        pass

    def atras(self, espera=0.6):
        self.toques.append("atrás")
        self.modo = self.al_atras.get(self.modo, self.modo)

    def buscar_todos(self, texto=None, desc=None, id=None, clase=None, exacto=False, activo=None, tocable=None):
        return [e for e in map(Elemento, self.ctrl.elements(self.serie))
                if _coincide(e.texto, texto, exacto) and _coincide(e.descripcion, desc, exacto)
                and _coincide(e.id, id, True) and (activo is None or e.activo == activo)]

    def buscar(self, **filtros):
        encontrados = self.buscar_todos(**filtros)
        return encontrados[0] if encontrados else None

    def hay(self, **filtros):
        return self.buscar(**filtros) is not None

    def esperar(self, segundos=10, **filtros):
        e = self.buscar(**filtros)
        if e is None:
            raise NoEncontrado(f"no apareció {filtros} en {segundos} s")
        return e

    def cerrar_app(self, paquete, espera=0.5):
        self.toques.append("cerrar app")

    def abrir_app(self, paquete, espera=1.5):
        self.toques.append("abrir app")


BASE = dict(mod.PARAMETROS)


def params(**cambios):
    return {**BASE, **cambios}


def fila_nueva(cuenta="autor.x"):
    return {"cuenta": cuenta, "estado": "correcto", "reels revisados": 0, "reels completos": 0,
            "me gusta": 0, "reposts": 0, "revertidos": 0, "feed": "", "notas": ""}


# --- 0. Parámetros visibles en las dos rondas -------------------------------------------
for s in (normal, reversible):
    caso(f"{s.archivo}: muestra cuenta propia y hacer repost; revertir sigue oculto",
         {"cuenta_propia", "hacer_repost"} <= set(s.parametros) and "revertir_prueba" not in s.parametros)
caso("ayuda de los parámetros nuevos", all(k in normal.ayuda_parametros for k in ("cuenta_propia", "hacer_repost")))

# --- 1. Avisos de bloqueo ----------------------------------------------------------------
POSITIVOS = [
    "Inténtalo de nuevo más tarde", "INTÉNTALO MÁS TARDE", "Vuelve a intentarlo más tarde",
    "Restringimos determinada actividad para proteger a nuestra comunidad.", "Acción bloqueada",
    "Try Again Later", "We restrict certain activity to protect our community.",
    "Limitamos la frecuencia con la que puedes hacer ciertas cosas en Instagram",
    "Confirma que eres tú", "Ayúdanos a confirmar que eres tú", "Confirm it\u2019s you", "Help us confirm it's you",
    "Detectamos actividad inusual en tu cuenta", "Tu cuenta se ha suspendido", "Suspendimos tu cuenta",
    "Tu cuenta ha sido inhabilitada", "We suspended your account", "Your account has been disabled", "captcha",
]
no_detectadas = [t for t in POSITIVOS
                 if not isinstance(lanza(lambda t=t: mod.revisar_bloqueo([Elemento({"texto": t, "descripcion": ""})])),
                                   mod.Bloqueado)]
caso(f"detecta las {len(POSITIVOS)} frases de aviso", not no_detectadas, "; ".join(no_detectadas))
caso("detecta el aviso también en la descripción",
     isinstance(lanza(lambda: mod.revisar_bloqueo([Elemento({"texto": "", "descripcion": "Acción bloqueada"})])),
                mod.Bloqueado))


def elementos_de_json(ruta):
    with open(ruta, encoding="utf-8") as f:
        pila, out = [json.load(f)], []
    while pila:
        x = pila.pop()
        if isinstance(x, dict):
            if "texto" in x or "descripcion" in x:
                out.append(Elemento({"texto": str(x.get("texto", "")), "descripcion": str(x.get("descripcion", ""))}))
            pila.extend(x.values())
        elif isinstance(x, list):
            pila.extend(x)
    return out


def elementos_de_xml(ruta):
    with open(ruta, encoding="utf-8", errors="replace") as f:
        texto = f.read()
    return [Elemento({"texto": html.unescape(m.group(1)), "descripcion": html.unescape(m.group(2))})
            for m in re.finditer(r'<node [^>]*?text="([^"]*)"[^>]*?content-desc="([^"]*)"', texto)]


carpeta = os.path.join(RAIZ, ".preparacion-pruebas")
falsos, pantallas = [], 0
for ruta in sorted(glob.glob(os.path.join(carpeta, "*.json")) + glob.glob(os.path.join(carpeta, "*.xml"))):
    try:
        es = elementos_de_xml(ruta) if ruta.endswith(".xml") else elementos_de_json(ruta)
    except (OSError, ValueError):
        continue
    if not es:
        continue
    pantallas += 1
    hallado = mod.AVISOS_BLOQUEO.search(mod._plano(" ".join(e.texto + " " + e.descripcion for e in es)))
    if hallado:
        falsos.append(f"{os.path.basename(ruta)}: «{hallado.group(0)}»")
caso(f"ningún falso aviso en {pantallas} pantallas reales guardadas", not falsos and pantallas >= 10, "; ".join(falsos))

# --- 2. Validación de parámetros -----------------------------------------------------------


def valida(**cambios):
    try:
        mod.validar(params(**cambios))
        return True
    except ValueError as e:
        return str(e)


caso("validar: valores por defecto", valida() is True)
caso("validar: cuenta propia vacía desactiva la comprobación", valida(cuenta_propia="") is True)
caso("validar: @usuario con mayúsculas", valida(cuenta_propia="@Mi.Cuenta") is True
     and mod.normalizar_cuenta_propia(" @Mi.Cuenta ") == "mi.cuenta")
caso("validar: enlace al perfil", mod.normalizar_cuenta_propia("https://www.instagram.com/mi.cuenta/") == "mi.cuenta")
caso("validar: rechaza dos cuentas", valida(cuenta_propia=["a.uno", "b.dos"]) is not True)
caso("validar: rechaza un usuario inválido", valida(cuenta_propia="mi cuenta!") is not True)
caso("validar: hacer repost debe ser sí/no", valida(hacer_repost="no") is not True)

# --- 3. Me gusta y repost ---------------------------------------------------------------------
t = FakeTel(); ACTUAL["tel"] = t; f = fila_nueva()
r = mod.interactuar(t, params(revertir_prueba=False), f, "reel")
caso("ronda normal: me gusta y repost confirmados", r is False and f["me gusta"] == 1 and f["reposts"] == 1
     and t.toques == [LIKE, REPOST], f"{t.toques} {f}")

t = FakeTel(); t.aviso_tras = "like"; ACTUAL["tel"] = t; f = fila_nueva()
e = lanza(lambda: mod.interactuar(t, params(revertir_prueba=False), f, "reel"))
caso("aviso tras el me gusta → bloqueado, sin tocar Repost", isinstance(e, mod.Bloqueado) and t.toques == [LIKE],
     f"{e!r} {t.toques}")

t = FakeTel(); t.efecto = False; ACTUAL["tel"] = t; f = fila_nueva()
e = lanza(lambda: mod.interactuar(t, params(revertir_prueba=False), f, "reel"))
caso("toque sin confirmar → bloqueado (no pasa a otra cuenta)", isinstance(e, mod.Bloqueado)
     and "se detiene este teléfono" in str(e) and t.toques == [LIKE], f"{e!r} {t.toques}")

t = FakeTel(); ACTUAL["tel"] = t; f = fila_nueva()
r = mod.interactuar(t, params(revertir_prueba=False, hacer_repost=False), f, "reel")
caso("hacer repost desactivado: solo me gusta", r is False and t.toques == [LIKE] and f["reposts"] == 0
     and not t.estado["repost"] and "repost no disponible" not in f["notas"], f"{t.toques} {f}")

t = FakeTel(); t.estado["like"] = True; ACTUAL["tel"] = t; f = fila_nueva()
r = mod.interactuar(t, params(revertir_prueba=False, hacer_repost=False), f, "reel")
caso("sin repost, un reel con me gusta cuenta como ya hecho", r is True and t.toques == [], f"{t.toques}")

t = FakeTel(); t.repost_desde = 2; ACTUAL["tel"] = t; f = fila_nueva()
e = lanza(lambda: mod.interactuar(t, params(revertir_prueba=False), f, "reel"))
caso("Repost que aparece después del me gusta: sin KeyError y sin tocarlo", e is None and t.toques == [LIKE]
     and "repost no disponible" in f["notas"], f"{e!r} {t.toques}")

t = FakeTel(); ACTUAL["tel"] = t; f = fila_nueva()
r = mod.interactuar(t, params(revertir_prueba=True), f, "reel")
caso("ronda reversible: añade y retira ambos", t.toques == [LIKE, REPOST, REPOST, LIKE] and f["revertidos"] == 2
     and t.estado == {"like": False, "repost": False}, f"{t.toques} {f}")

t = FakeTel(); t.aviso_tras = "like"; ACTUAL["tel"] = t; f = fila_nueva()
e = lanza(lambda: mod.interactuar(t, params(revertir_prueba=True), f, "reel"))
caso("reversible con aviso: no toca nada encima y deja reversión pendiente", isinstance(e, mod.Bloqueado)
     and t.toques == [LIKE] and "REVERSIÓN PENDIENTE" in f["notas"] and "no se tocó nada" in f["notas"],
     f"{e!r} {t.toques} {f['notas']}")

# --- 4. Comparación de capturas antes del toque a ciegas --------------------------------------


def imagen_perfil():
    img = Image.new("RGB", (ANCHO, ALTO), "white")
    d = ImageDraw.Draw(img)
    d.ellipse((24, 140, 120, 236), fill=(180, 120, 90))
    for x in (200, 320, 440):
        d.text((x, 170), "123", fill="black")
        d.text((x - 20, 195), "seguidores", fill="black")
    for y in range(260, 380, 22):
        d.text((24, y), "Linea de biografia de prueba", fill="black")
    d.rounded_rectangle((24, 390, 302, 426), 8, fill=(239, 239, 239))
    d.rounded_rectangle((19, 445, 254, 493), 8, fill=(0, 149, 246))
    d.rounded_rectangle((262, 445, 497, 493), 8, fill=(239, 239, 239))
    for x in (30, 130, 230, 330):
        d.ellipse((x, 520, x + 70, 590), outline=(200, 200, 200), width=3)
    for i in range(6):
        x, y = (i % 3) * 193, 755 + (i // 3) * 255
        d.rectangle((x, y, x + 190, y + 252), fill=(60 + 30 * i, 90, 140))
    return img


def media(a, b):
    caja = (0, int(a.height * .05), a.width, int(a.height * .55))
    x, y = (i.crop(caja).convert("L").resize((48, 64)) for i in (a, b))
    return ImageStat.Stat(ImageChops.difference(x, y)).mean[0]


perfil = imagen_perfil()
casi = imagen_perfil()
dc = ImageDraw.Draw(casi)
dc.rectangle((480, 10, 560, 40), fill="black")              # reloj de la barra de estado
dc.rectangle((0, 755, 190, 1007), fill=(150, 150, 150))     # miniatura pulsada
reel_oscuro = Image.new("RGB", (ANCHO, ALTO), (25, 25, 25))
reel_blanco = Image.new("RGB", (ANCHO, ALTO), (250, 250, 250))
ImageDraw.Draw(reel_blanco).text((150, 600), "TEXTO DEL VIDEO", fill="black")

caso("captura idéntica → perfil sin cambios", mod.pantalla_sin_cambios(perfil, perfil.copy()),
     f"diferencia {media(perfil, perfil.copy()):.2f} (umbral 4)")
caso("solo cambian el reloj y la miniatura pulsada → sin cambios", mod.pantalla_sin_cambios(perfil, casi),
     f"diferencia {media(perfil, casi):.2f} (umbral 4)")
caso("reel oscuro → cambió", not mod.pantalla_sin_cambios(perfil, reel_oscuro),
     f"diferencia {media(perfil, reel_oscuro):.2f} (umbral 4)")
caso("reel de fondo blanco → cambió", not mod.pantalla_sin_cambios(perfil, reel_blanco),
     f"diferencia {media(perfil, reel_blanco):.2f} (umbral 4)")
caso("otro tamaño de captura → cambió", not mod.pantalla_sin_cambios(perfil, perfil.resize((288, 640))))


def tel_perfil(abre):
    t = FakeTel(modo="perfil")
    t.extra["perfil"] = [
        el("autor.x", id="action_bar_title", centro=(288, 92)),
        el(desc="Reels", id="profile_tab_icon_view", centro=(216, 718)),
        el(desc="Reel de autor.x. Número de visualizaciones 10. Toca dos veces para reproducirlo o pausarlo.",
           id="preview_clip_thumbnail", centro=TARJETA, limites=(0, 755, 190, 1007)),
    ]
    t.imagenes = {"perfil": perfil, "reel": reel_oscuro}
    t.al_atras = {"reel": "perfil"}
    t.al_tocar[TARJETA] = (lambda tel: setattr(tel, "modo", "reel")) if abre else (lambda tel: None)
    t.al_tocar[PAUSA] = lambda tel: setattr(tel, "reel_pausado", True)  # el toque sí pausa el reel
    return t


for m in (mod,):
    m.abrir_pestana = lambda tel, nombre: None

t = tel_perfil(abre=True); ACTUAL["tel"] = t; f = fila_nueva()
e = lanza(lambda: mod.ronda_reels(t, params(revertir_prueba=False), f))
caso("reel abierto: pausa, me gusta, repost y vuelta", e is None
     and t.toques == [TARJETA, PAUSA, LIKE, REPOST, "atrás"] and f["reels revisados"] == 1, f"{e!r} {t.toques}")

t = tel_perfil(abre=False); ACTUAL["tel"] = t; f = fila_nueva()
e = lanza(lambda: mod.ronda_reels(t, params(revertir_prueba=False), f))
caso("reel que no se abre: ningún toque a ciegas sobre el perfil", isinstance(e, NoEncontrado)
     and t.toques == [TARJETA], f"{e!r} {t.toques}")

# --- 5. Cuenta propia ---------------------------------------------------------------------------


def tel_sesion(arriba, abajo=None):
    t = FakeTel(modo="inicio")
    comunes = [el(desc="Buscar y explorar", id="search_tab", centro=(173, 1240)),
               el(desc="Perfil", id="profile_tab", centro=(518, 1240))]
    t.extra["inicio"] = list(comunes)
    t.extra["propio"] = list(comunes)
    if arriba:
        t.extra["propio"].append(el(arriba, id="action_bar_large_title_auto_size", centro=(200, 92)))
    if abajo:
        t.extra["propio"].append(el(abajo, id="profile_header_bio_text", centro=(200, 400)))
    t.al_tocar[(518, 1240)] = lambda tel: setattr(tel, "modo", "propio")
    return t


t = tel_sesion("\u2068mi.cuenta\u2069")
e = lanza(lambda: mod.verificar_cuenta_activa(t, "mi.cuenta"))
caso("sesión correcta (con marcas invisibles) → sigue", e is None and any("confirmada" in x for x in t.logs), repr(e))
t = tel_sesion("otra.cuenta")
e = lanza(lambda: mod.verificar_cuenta_activa(t, "mi.cuenta"))
caso("otra sesión abierta → se detiene y dice cuál ve", isinstance(e, NoReintentable) and "@otra.cuenta" in str(e), repr(e))
t = tel_sesion(None, abajo="mi.cuenta")
e = lanza(lambda: mod.verificar_cuenta_activa(t, "mi.cuenta"))
caso("usuario solo en la biografía → no confirma la sesión", isinstance(e, NoReintentable), repr(e))
t = tel_sesion("otra.cuenta")
t.extra["propio"].append({**el("mi.cuenta", id="notification"), "centro": [0, 0], "limites": [0, 0, 0, 0]})
e = lanza(lambda: mod.verificar_cuenta_activa(t, "mi.cuenta"))
caso("texto invisible de tamaño cero → ni confirma ni sale en el mensaje", isinstance(e, NoReintentable)
     and "arriba se ve: @otra.cuenta)" in str(e), repr(e))

# --- 6. ejecutar ---------------------------------------------------------------------------------
original_ir = mod.ir_a_cuenta
llamadas = []


def ir_con_aviso(tel, cuenta):
    llamadas.append(cuenta)
    tel.aviso = "Restringimos determinada actividad para proteger a nuestra comunidad."
    raise NoEncontrado("no apareció la cuenta")


def ir_sin_aviso(tel, cuenta):
    llamadas.append(cuenta)
    raise NoEncontrado("no apareció la cuenta")


dos = params(cuentas=["a.uno", "b.dos"], revertir_prueba=False)
mod.ir_a_cuenta = ir_con_aviso
llamadas.clear(); t = tel_sesion("mi.cuenta"); ACTUAL["tel"] = t
filas = mod.ejecutar(t, dos)
caso("aviso al fallar una cuenta → bloqueado y no sigue", len(filas) == 1 and filas[0]["estado"] == "bloqueado"
     and llamadas == ["a.uno"], f"{filas} {llamadas}")

mod.ir_a_cuenta = ir_sin_aviso
llamadas.clear(); t = tel_sesion("mi.cuenta"); ACTUAL["tel"] = t
filas = mod.ejecutar(t, dos)
caso("fallo sin aviso → error y sigue con la siguiente cuenta", [x["estado"] for x in filas] == ["error", "error"]
     and llamadas == ["a.uno", "b.dos"], f"{filas}")

llamadas.clear(); t = tel_sesion("otra.cuenta"); ACTUAL["tel"] = t
e = lanza(lambda: mod.ejecutar(t, params(cuentas=["a.uno"], cuenta_propia="@mi.cuenta")))
caso("cuenta propia distinta → no entra en ninguna cuenta", isinstance(e, NoReintentable) and llamadas == [],
     f"{e!r} {llamadas}")

llamadas.clear(); t = tel_sesion("mi.cuenta"); ACTUAL["tel"] = t
filas = mod.ejecutar(t, params(cuentas=["a.uno"], cuenta_propia="mi.cuenta"))
caso("cuenta propia correcta → continúa con la ronda", llamadas == ["a.uno"], f"{filas}")

t = FakeTel(modo="verificacion"); t.aviso = "Confirma que eres tú"; ACTUAL["tel"] = t
e = lanza(lambda: mod.ejecutar(t, params(cuentas=["a.uno"])))
caso("aviso al abrir Instagram → bloqueado y sin reintentos", isinstance(e, mod.Bloqueado)
     and isinstance(e, NoReintentable), repr(e))
mod.ir_a_cuenta = original_ir

# --- 8. Español e inglés con pantallas reales guardadas ------------------------------------------------


def cargar(nombre):
    with open(os.path.join(carpeta, nombre), encoding="utf-8") as f:
        return [Elemento(e) for e in json.load(f)]


IDIOMAS = {
    "reels": (("español", "reels_grid_actual.json"), ("inglés", "ingles_perfil_reels.json")),
    "cuadricula": (("español", "perfil_abierto_elementos.json"), ("inglés", "ingles_perfil_publicaciones.json")),
    "reel": (("español", "reel_con_me_gusta.json"), ("inglés", "ingles_reel_pausado.json")),
    "foto": (("español", "foto_feed_actual.json"), ("inglés", "ingles_foto_abierta.json")),
}
for idioma, archivo in IDIOMAS["reels"]:
    cards = mod.tarjetas(cargar(archivo), "reel", "warrieta.gomez")
    caso(f"{idioma}: reels propios en la pestaña Reels (sin los de otro autor)",
         cards and all(mod.reel_de(c.descripcion, "warrieta.gomez") for c in cards),
         f"{len(cards)} tarjetas: {[c.descripcion[:40] for c in cards]}")
for idioma, archivo in IDIOMAS["cuadricula"]:
    cards = mod.tarjetas(cargar(archivo), "feed", "warrieta.gomez")
    fotos = [c for c in cards if mod.TIPO_FOTO.match(c.descripcion)]
    reels = [c for c in cards if c.descripcion.startswith("Reel ")]
    caso(f"{idioma}: la cuadrícula distingue fotos y reels", fotos and len(fotos) + len(reels) == len(cards),
         f"{len(fotos)} fotos, {len(reels)} reels de {len(cards)}")
for idioma, archivo in IDIOMAS["reel"]:
    es = cargar(archivo)
    like, repost = mod.controles(es, "reel", "warrieta.gomez")
    play = [e for e in es if e.id == "clips_pause_button" and mod.REPRODUCIR.match(e.descripcion.strip())]
    caso(f"{idioma}: reel abierto con autor, me gusta, repost y botón de reproducir",
         like is not None and repost is not None and len(play) == 1, f"repost={repost!r} play={play}")
for idioma, archivo in IDIOMAS["foto"]:
    like, repost = mod.controles(cargar(archivo), "feed", "warrieta.gomez")
    caso(f"{idioma}: foto abierta con autor, me gusta y repost", like is not None and repost is not None)
caso("aviso de repost reconocido en los dos idiomas",
     all(mod.AVISO_REPOST.match(t) for t in ("Reposteaste el reel", "You reposted this reel", "You’ve reposted")))
caso("el aviso solo se cierra con Cerrar/Close/Dismiss, nunca Anular/Undo",
     all(mod.CERRAR_AVISO.match(t) for t in ("Cerrar", "Close", "Dismiss"))
     and not any(mod.CERRAR_AVISO.match(t) for t in ("Anular", "Undo", "Deshacer")))

# --- 9. Búsqueda con sugerencias y cuadrícula cortada por el borde ------------------------------------

BUSCAR, CAMPO = (173, 1240), (294, 102)
SUGERENCIA, USUARIO, SEGUIR = (209, 179), (209, 265), (473, 278)


def valor(fn):
    try:
        return fn(), None
    except Exception as e:  # se devuelve para comprobar su tipo
        return None, e


def taps(t):
    return [x for x in t.toques if isinstance(x, tuple) and len(x) == 2]


class FakeTel2(FakeTel):
    """Añade lo que usan la búsqueda y el desplazamiento: borrar, escribir y deslizar."""

    def __init__(self, cuenta="autor.x", modo="inicio"):
        super().__init__(cuenta, modo)
        self.al_escribir, self.al_deslizar = None, {}

    def borrar_campo(self, letras=40):
        self.toques.append("borrar")

    def escribir(self, texto, espera=0.4):
        self.toques.append(f"escribir {texto}")
        if self.al_escribir:
            self.modo = self.al_escribir

    def _shell(self, comando):
        m = re.fullmatch(r"input swipe (\d+) (\d+) (\d+) (\d+) (\d+)", comando)
        if not m:
            raise AssertionError(f"orden no prevista: {comando}")
        self.toques.append(("deslizar",) + tuple(int(v) for v in m.groups()))
        self.modo = self.al_deslizar.get(self.modo, self.modo)


def tel_busqueda(lista, pagina=None, cuenta="autor.x"):
    """inicio → buscador → lista tras escribir → [página de resultados] → perfil."""
    t = FakeTel2(cuenta)
    t.extra["inicio"] = [el(desc="Search and explore", id="search_tab", centro=BUSCAR)]
    t.extra["buscador"] = [{**el(id="action_bar_search_edit_text", centro=CAMPO), "clase": "EditText"}]
    t.extra["lista"], t.extra["pagina"] = lista, pagina or []
    t.extra["perfil"] = [el(cuenta, id="action_bar_title", centro=(234, 100))]
    t.al_tocar[BUSCAR] = lambda tel: setattr(tel, "modo", "buscador")
    t.al_tocar[SUGERENCIA] = lambda tel: setattr(tel, "modo", "pagina")
    t.al_tocar[USUARIO] = lambda tel: setattr(tel, "modo", "perfil")
    t.al_escribir = "lista"
    return t


def fila_usuario(cuenta="autor.x", seguir=None):
    filas = [el(id="row_search_user_container", centro=(288, 270), limites=(0, 215, 576, 324)),
             el(cuenta, id="row_search_user_username", centro=USUARIO, limites=(128, 251, 290, 279))]
    if seguir:
        filas.append(el("Following", desc=f"Following {cuenta}", id="row_search_user_follow_button",
                        centro=SEGUIR, limites=seguir))
    return filas


# Lo que muestra RFCN20CJ3WJ tras escribir la cuenta (ids y posiciones de su pantalla real).
SUGERENCIAS = [el("autor.x", id="row_search_keyword_title", centro=SUGERENCIA, limites=(128, 165, 290, 193)),
               el("autor.x • 1,674 followers", id="row_search_keyword_subtitle", centro=(273, 205))]

t = tel_busqueda(fila_usuario()); ACTUAL["tel"] = t
e = lanza(lambda: mod.ir_a_cuenta(t, "autor.x"))
caso("búsqueda clásica: abre el perfil desde la fila de usuario", e is None and t.modo == "perfil"
     and taps(t) == [BUSCAR, CAMPO, USUARIO], f"{e!r} {t.toques}")

t = tel_busqueda(SUGERENCIAS, fila_usuario(seguir=(396, 252, 550, 303))); ACTUAL["tel"] = t
e = lanza(lambda: mod.ir_a_cuenta(t, "autor.x"))
caso("búsqueda con sugerencias: sugerencia → resultados → perfil, sin tocar Siguiendo",
     e is None and t.modo == "perfil" and taps(t) == [BUSCAR, CAMPO, SUGERENCIA, USUARIO]
     and any("sugerencias" in x for x in t.logs), f"{e!r} {t.toques}")

t = tel_busqueda(SUGERENCIAS + fila_usuario(), fila_usuario()); ACTUAL["tel"] = t
e = lanza(lambda: mod.ir_a_cuenta(t, "autor.x"))
caso("si salen la fila de usuario y la sugerencia, se usa la fila de usuario",
     e is None and taps(t) == [BUSCAR, CAMPO, USUARIO], f"{e!r} {t.toques}")

t = tel_busqueda(SUGERENCIAS, fila_usuario(seguir=(100, 240, 576, 300))); ACTUAL["tel"] = t
e = lanza(lambda: mod.ir_a_cuenta(t, "autor.x"))
caso("fila de la cuenta bajo un botón Seguir → no se toca", isinstance(e, NoEncontrado) and "Seguir" in str(e)
     and USUARIO not in taps(t), f"{e!r} {t.toques}")

t = tel_busqueda([el("otra.cuenta", id="row_search_user_username", centro=USUARIO)]); ACTUAL["tel"] = t
e = lanza(lambda: mod.ir_a_cuenta(t, "autor.x"))
caso("la búsqueda no muestra la cuenta → error sin tocar resultados", isinstance(e, NoEncontrado)
     and taps(t) == [BUSCAR, CAMPO], f"{e!r} {t.toques}")


def tel_perfil_bajo(despues, tipo="reel", cuenta="autor.x"):
    """Perfil en una pantalla baja: pestañas al 84 % y celdas cortadas por el borde (55 px)."""
    t = FakeTel2(cuenta, modo="bajo")
    ident = "preview_clip_thumbnail" if tipo == "reel" else "image_button"

    def pantalla(y_pestanas, y_celdas, alto_celdas):
        es = [el(cuenta, id="action_bar_title", centro=(234, 100)),
              el(desc="Reels" if tipo == "reel" else "Grid view", id="profile_tab_icon_view",
                 centro=(216, y_pestanas + 20), limites=(144, y_pestanas, 288, y_pestanas + 40))]
        for i, x in enumerate((0, 193, 386), 1):
            desc = (f"Reel by {cuenta}. View Count {i}. Double tap to play or pause." if tipo == "reel"
                    else f"Photo by {cuenta} at Row 1, Column {i}")
            es.append(el(desc=desc, id=ident, centro=(x + 95, y_celdas + alto_celdas // 2),
                         limites=(x, y_celdas, x + 190, y_celdas + alto_celdas)))
        return es

    t.extra["bajo"] = pantalla(1080, 1125, 55)
    t.extra["desplazado"] = pantalla(*despues)
    t.al_deslizar = {"bajo": "desplazado"}
    t.imagenes = {"bajo": perfil, "desplazado": perfil, "reel": reel_oscuro}
    return t


BIEN, DE_MAS = (512, 556, 337), (100, 144, 337)   # pestañas al 40 % o pegadas arriba tras deslizar

t = tel_perfil_bajo(BIEN); ACTUAL["tel"] = t
cards, e = valor(lambda: mod.cuadricula(t, "reel", "autor.x", 2))
caso("cuadrícula cortada abajo: desliza una vez, despacio, y lee los reels en orden",
     e is None and t.toques == [("deslizar", 288, 1024, 288, 456, 1200)]
     and [c.centro for c in cards] == [(95, 724), (288, 724), (481, 724)], f"{e!r} {t.toques} {cards}")

t = tel_perfil_bajo(DE_MAS); ACTUAL["tel"] = t
cards, e = valor(lambda: mod.cuadricula(t, "reel", "autor.x", 1))
caso("perfil desplazado de más → se detiene sin tocar ninguna celda", isinstance(e, NoEncontrado)
     and "fuera de orden" in str(e) and not taps(t), f"{e!r} {t.toques}")

t = tel_perfil(abre=True); ACTUAL["tel"] = t
cards, e = valor(lambda: mod.cuadricula(t, "reel", "autor.x", 1))
caso("cuadrícula normal: no desliza", e is None and len(cards) == 1 and t.toques == [], f"{e!r} {t.toques}")

t = tel_perfil_bajo(BIEN); t.modo = "desplazado"; ACTUAL["tel"] = t
cards, e = valor(lambda: mod.cuadricula(t, "reel", "autor.x", 5))
caso("faltan reels pero la cuadrícula ya tiene sitio: no desliza", e is None and len(cards) == 3
     and t.toques == [], f"{e!r} {t.toques}")

t = tel_perfil_bajo(BIEN, tipo="feed"); ACTUAL["tel"] = t
cards, e = valor(lambda: mod.cuadricula(t, "feed", "autor.x"))
caso("cuadrícula de publicaciones cortada: también desliza", e is None and len(cards) == 3
     and t.toques[0][0] == "deslizar", f"{e!r} {t.toques}")

t = tel_perfil_bajo(BIEN); ACTUAL["tel"] = t
t.al_tocar[(95, 724)] = lambda tel: setattr(tel, "modo", "reel")
t.al_tocar[PAUSA] = lambda tel: setattr(tel, "reel_pausado", True)  # 4-12-2026: el toque sí pausa el reel
t.al_atras = {"reel": "desplazado"}
f = fila_nueva()
e = lanza(lambda: mod.ronda_reels(t, params(revertir_prueba=False), f))
caso("pantalla baja: desliza, abre el primer reel, pausa, me gusta, repost y vuelve",
     e is None and t.toques[0][0] == "deslizar" and t.toques[1:] == [(95, 724), PAUSA, LIKE, REPOST, "atrás"]
     and f["reels revisados"] == 1, f"{e!r} {t.toques}")

# --- 10. Pausa al final del reel y orden de la cuadrícula al deslizar --------------------------------

# Capturas reales de diagnostico_pausa.py: la barra del reel de santiagoealcala con el borde
# suavizado (un píxel gris intermedio entre el avance y el resto).
BARRA = Elemento(el(desc="Seekbar", id="scrubber", centro=(288, 1099), limites=(0, 1091, 576, 1107)))
LECTURAS = {"pausa_RFCN104YL0H_lectura0.png": 560 / 576, "pausa_RFCN104YL0H_lectura5.png": 8 / 576,
            "pausa_RFCN205DNJE_lectura5.png": 25.25 / 576, "pausa_RFCN104YL0H_lectura2.png": 571 / 576}
for nombre, esperado in LECTURAS.items():
    imagen = Image.open(os.path.join(carpeta, nombre))
    v = mod.progreso_reel(imagen, BARRA)
    caso(f"barra real {nombre[6:-4]}: se lee {esperado:.1%}", v is not None and abs(v - esperado) < .005, f"ahora={v}")
caso("sin barra (cuadrícula de un perfil, imagen blanca) → no se lee nada",
     mod.progreso_reel(Image.open(os.path.join(carpeta, "ingles_perfil_reels.png")), BARRA) is None
     and mod.progreso_reel(BLANCO, BARRA) is None)

CENTRO = (288, 620)


class FakeReel(FakeTel):
    """Reel en pausa; el control central alterna reproducir y pausar."""

    def __init__(self):
        super().__init__(modo="pausado")
        comunes = [el("autor.x", id="clips_author_username", centro=(207, 990)),
                   el("1804.0", desc="Seekbar", id="scrubber", centro=(288, 1099), limites=(0, 1091, 576, 1107))]
        self.extra["pausado"] = comunes + [el(desc="Play", id="clips_pause_button", centro=CENTRO,
                                              limites=(237, 569, 339, 671))]
        self.extra["sonando"] = comunes
        self.al_tocar[CENTRO] = lambda tel: setattr(tel, "modo", "sonando" if tel.modo == "pausado" else "pausado")


def ver(modulo, valores):
    """ver_completo con lecturas de la barra dadas (None = captura en la que no se reconoce)."""
    t, f, serie_valores = FakeReel(), fila_nueva(), iter(valores)
    original_lectura = modulo.progreso_reel
    modulo.progreso_reel = lambda imagen, barra: next(serie_valores)
    try:
        e = lanza(lambda: modulo.ver_completo(t, params(), f, [Elemento(x) for x in t.elementos_actuales()]))
    finally:
        modulo.progreso_reel = original_lectura
    return t, f, e


t, f, e = ver(mod, [0.0, .5, .95, .02, None, None, .03])
caso("final del reel con 2 capturas sin barra: reintenta, pausa y confirma", e is None and taps(t) == [CENTRO, CENTRO]
     and t.modo == "pausado" and f["reels completos"] == 1, f"{e!r} {t.toques}")
t, f, e = ver(mod, [0.0, .5, .95, None, None, None, None, .02, .03])
caso("reinicio visto tras 4 capturas sin barra (≈5 s) → cuenta como vuelta completa",
     e is None and f["reels completos"] == 1, f"{e!r} {t.toques}")
t, f, e = ver(mod, [0.0, .5, .95, .02] + [None] * 5)
caso("si al final la barra no se ve en 5 capturas → no toca a ciegas y da error",
     isinstance(e, NoEncontrado) and taps(t) == [CENTRO], f"{e!r} {t.toques}")


def celda(desc, x, y1, y2):
    return el(desc=f"Reel by autor.x. View Count {desc}. Double tap to play or pause.", id="preview_clip_thumbnail",
              centro=(x + 95, (y1 + y2) // 2), limites=(x, y1, x + 190, y2))


def vistas(cards):
    return [re.search(r"View Count ([\d,]+)", c.descripcion).group(1) for c in cards or []]


# Lectura real de RFCN205DNJE justo después de deslizar: la tercera celda llega 3 px más arriba.
EN_MOVIMIENTO = [celda("2,768", 0, 859, 1197), celda("4,104", 193, 859, 1197), celda("8,528", 386, 856, 1194),
                 celda("2,434", 0, 1197, 1203)]
orden = vistas(mod.tarjetas([Elemento(x) for x in EN_MOVIMIENTO], "reel", "autor.x"))
caso("celdas de una fila con unos píxeles de diferencia → orden del perfil", orden == ["2,768", "4,104", "8,528"],
     f"ahora={orden}")


class FakeSecuencia(FakeTel2):
    """Cada lectura de pantalla devuelve la siguiente de una lista (la última se repite)."""

    def __init__(self, pantallas):
        super().__init__(modo="perfil")
        self.pantallas = pantallas

    def elementos_actuales(self):
        return list(self.pantallas[min(self.lecturas, len(self.pantallas)) - 1])


def perfil_con(y_pestanas, celdas):
    return [el("autor.x", id="action_bar_title", centro=(234, 100)),
            el(desc="Reels", id="profile_tab_icon_view", centro=(216, y_pestanas + 38),
               limites=(144, y_pestanas, 288, y_pestanas + 76))] + celdas


FILA = [celda("2,768", 0, 863, 1201), celda("4,104", 193, 863, 1201), celda("8,528", 386, 863, 1201)]
CARGANDO = [perfil_con(783, []), perfil_con(783, FILA), perfil_con(783, FILA)]
t = FakeSecuencia(CARGANDO); ACTUAL["tel"] = t
cards, e = valor(lambda: mod.cuadricula(t, "reel", "autor.x", 1))
caso("cuadrícula que aún carga: espera a que se asiente y no desliza", e is None and t.toques == []
     and vistas(cards) == ["2,768", "4,104", "8,528"], f"{e!r} {t.toques} {cards}")

CORTADA = [celda("2,768", 0, 1150, 1203), celda("4,104", 193, 1150, 1203), celda("8,528", 386, 1150, 1203)]
ASENTADA = [celda("2,768", 0, 582, 920), celda("4,104", 193, 582, 920), celda("8,528", 386, 582, 920)]
DESLIZANDO = [perfil_con(1070, CORTADA), perfil_con(1070, CORTADA), perfil_con(779, EN_MOVIMIENTO),
              perfil_con(502, ASENTADA), perfil_con(502, ASENTADA)]
t = FakeSecuencia(DESLIZANDO); ACTUAL["tel"] = t
cards, e = valor(lambda: mod.cuadricula(t, "reel", "autor.x", 1))
caso("después de deslizar espera a que el perfil se pare y lee en orden", e is None
     and vistas(cards) == ["2,768", "4,104", "8,528"] and cards[0]["limites"][1] == 582,
     f"{e!r} {t.toques} {[c['limites'] for c in cards or []]}")

# --- Pestañas debajo de la pantalla («Suggested for you» + destacadas), loginproject 18-11-2026 ------
fresco = Script(os.path.join(SCRIPTS, "_ronda_instagram.py")).modulo  # mod.abrir_pestana está sustituida arriba
for m in (fresco,):
    m.time = types.SimpleNamespace(monotonic=reloj.monotonic, sleep=reloj.sleep)
with open(os.path.join(RAIZ, ".preparacion-pruebas", "ig_perfil_sugerencias_RFCN205DNJE.json"), encoding="utf-8") as f:
    SUGERIDO = json.load(f)
RIESGO = [e for e in SUGERIDO if re.search(r"follow|dismiss|message|similar", f"{e.get('id')} {e.get('descripcion')}", re.I)]
TAB = (216, 0)


def pestanas_en(y, activa=False):
    tab = el(desc="Reels", id="profile_tab_icon_view", centro=(216, y + 38), limites=(144, y, 288, y + 76))
    tab["seleccionado"] = activa
    grid = el(desc="Grid view", id="profile_tab_icon_view", centro=(72, y + 38), limites=(0, y, 144, y + 76))
    return [el("loginproject", id="action_bar_title", centro=(204, 100)), grid, tab]


def tel_sugerencias(despues):
    t = FakeTel2("loginproject", modo="sugerencias")
    t.extra["sugerencias"] = SUGERIDO
    # Lo que vio RFCN104YL0H a las 18:21 tras el primer deslizamiento: pestañas al 68 % y, debajo,
    # la cuadrícula (celdas tocables) y arriba los Follow de las sugerencias.
    cuadro = [{**el(desc=f"Photo by loginproject at Row 1, Column {i}", id="image_button",
                    centro=(x + 95, 1040), limites=(x, 908, x + 190, 1203)), "clase": "Button", "tocable": True}
              for i, x in enumerate((0, 193, 386), 1)]
    sigue = [{**el("Follow", id="suggested_user_card_follow_button", centro=(c, 540), limites=(c - 106, 515, c + 106, 563)),
              "tocable": True} for c in (144, 400)]
    t.extra["asoman"] = pestanas_en(832) + cuadro + sigue
    t.extra["activa_baja"] = pestanas_en(832, activa=True) + cuadro + sigue
    t.extra["arriba"] = pestanas_en(512)
    t.extra["activa"] = pestanas_en(512, activa=True)
    t.extra["otra"] = [el("Reels", id="clips_viewer_action_bar_title", centro=(294, 100))]
    t.al_deslizar = despues
    t.al_tocar[(216, 550)] = lambda tel: setattr(tel, "modo", "activa")
    t.al_tocar[(216, 870)] = lambda tel: setattr(tel, "modo", "activa_baja")
    return t


def sobre_riesgo(t):
    inicios = [(x[1], x[2]) for x in t.toques if isinstance(x, tuple) and x[0] == "deslizar"]
    return [(p, e.get("id") or e.get("descripcion")) for p in inicios for e in RIESGO
            if e["limites"][0] <= p[0] <= e["limites"][2] and e["limites"][1] <= p[1] <= e["limites"][3]]


t = tel_sugerencias({"sugerencias": "asoman", "asoman": "arriba"}); ACTUAL["tel"] = t
e = lanza(lambda: fresco.abrir_pestana(t, "Reels"))
desl = [x for x in t.toques if isinstance(x, tuple) and x[0] == "deslizar"]
caso("perfil con sugerencias (caso real 18:21): un deslizamiento, ve las pestañas al 68 % y abre Reels",
     e is None and t.modo == "activa_baja" and len(desl) == 1 and taps(t) == [(216, 870)], f"{e!r} {t.toques}")
caso("los deslizamientos no empiezan sobre Follow, Dismiss, Message ni cuentas similares", not sobre_riesgo(t),
     f"{sobre_riesgo(t)}")
caso("deslizamientos lentos y hacia arriba", all(x[5] == 1200 and x[4] < x[2] for x in desl), f"{desl}")

t = tel_sugerencias({}); ACTUAL["tel"] = t
e = lanza(lambda: fresco.abrir_pestana(t, "Reels"))
desl = [x for x in t.toques if isinstance(x, tuple) and x[0] == "deslizar"]
caso("si las pestañas nunca aparecen: 4 deslizamientos como máximo, error y ningún toque",
     isinstance(e, NoEncontrado) and len(desl) == 4 and not taps(t), f"{e!r} {t.toques}")

t = tel_sugerencias({"sugerencias": "otra"}); ACTUAL["tel"] = t
e = lanza(lambda: fresco.abrir_pestana(t, "Reels"))
caso("si al deslizar se sale del perfil: se detiene sin tocar nada", isinstance(e, NoEncontrado)
     and "perfil" in str(e) and not taps(t), f"{e!r} {t.toques}")

t = tel_sugerencias({}); t.modo = "arriba"; ACTUAL["tel"] = t
e = lanza(lambda: fresco.abrir_pestana(t, "Reels"))
caso("perfil normal (pestañas a la vista): no desliza", e is None and t.modo == "activa"
     and not any(isinstance(x, tuple) and x[0] == "deslizar" for x in t.toques), f"{e!r} {t.toques}")


# --- neofitafer 23-11-2026: diapositivas blancas, video gris sobre la barra y reel sin barra --------
# Ronda con 39 teléfonos a la vez: las capturas eran lentas, el reel quedaba en pausa sobre una
# diapositiva blanca y los iconos blancos solo se veían por su sombra («estado visual ambiguo»).
visual = Script(os.path.join(SCRIPTS, "_ronda_instagram.py")).modulo  # estado_visual real, sin sustituir
NEO = os.path.join(carpeta, "instagram_neofitafer")
with open(os.path.join(NEO, "casos.json"), encoding="utf-8") as f:
    NEO_CASOS = json.load(f)


def boton_en(limites):
    x1, y1, x2, y2 = limites
    return Elemento({"limites": list(limites), "centro": [(x1 + x2) // 2, (y1 + y2) // 2]})


def estado_leido(imagen, boton, accion):
    try:
        return visual.estado_visual(imagen, boton, accion, "reel")
    except NoEncontrado as e:
        return f"duda: {e}"


for c in NEO_CASOS["iconos"]:
    v = estado_leido(Image.open(os.path.join(NEO, c["archivo"])).convert("RGB"), boton_en(c["limites"]), c["accion"])
    caso(f"1080x2400 {c['archivo'][:11]} ({c['nota']}): {c['accion']} {'puesto' if c['real'] else 'sin poner'}",
         v is c["real"], f"ahora={v}")

# Pantallas a 576 px con sus elementos: las nuevas de neofitafer y las ya validadas (sin cambios).
PANTALLAS_ESTADO = {
    os.path.join(NEO, "neofitafer_RFCN809KCBJ_reel1_pausado"): (False, False),   # diapositiva blanca
    os.path.join(NEO, "neofitafer_RFCN104YL0H_reel1_pausado"): (True, True),     # blanca, con ✓ y corazón
    os.path.join(NEO, "neofitafer_RFCN809KCBJ_reel3_pausado"): (False, False),   # video claro de billetes
    os.path.join(NEO, "neofitafer_RFCN104YL0H_reel4_pausado"): (False, False),   # video horizontal, fondo negro
    os.path.join(NEO, "neofitafer_RFCN20B8LFE_b_reel3_pausado"): (False, False),  # billetes, fondo verdoso
    os.path.join(NEO, "neofitafer_RFCN20B8LFE_reel2_borde_video"): (True, True),  # ✓ sobre negro con el borde del video
    os.path.join(carpeta, "reel_estado_tras_like"): (True, False),
    os.path.join(carpeta, "pausa_RFCN205DNJE_inicio"): (True, False),
    os.path.join(carpeta, "pausa_RFCN104YL0H_inicio"): (True, True),
    os.path.join(carpeta, "ingles_reel_pausado"): (True, False),
    os.path.join(carpeta, "busqueda_RFCN20CJ3WJ_validacion_reel"): (True, True),
}
for ruta, esperado in PANTALLAS_ESTADO.items():
    with open(ruta + ".json", encoding="utf-8") as f:
        es = [Elemento(x) for x in json.load(f)]
    imagen = Image.open(ruta + ".png").convert("RGB")
    like = next(e for e in es if e.id == "like_button")
    repost = next(e for e in es if e.descripcion.strip().lower() == "repost")
    leidos = (estado_leido(imagen, like, "like"), estado_leido(imagen, repost, "repost"))
    caso(f"576 px {os.path.basename(ruta)}: me gusta {esperado[0]}, repost {esperado[1]}", leidos == esperado,
         f"ahora={leidos}")

# RFCN20B8LFE, reel de billetes sin repost: con este tipo de fotograma la regla de color antigua llegó
# a dar «repost ya hecho» en la prueba en vivo. Ahora queda en duda (se cambia de fotograma o se salta).
ruta = os.path.join(NEO, "neofitafer_RFCN20B8LFE_a_reel3_pausado")
with open(ruta + ".json", encoding="utf-8") as f:
    es = [Elemento(x) for x in json.load(f)]
imagen = Image.open(ruta + ".png").convert("RGB")
leido = estado_leido(imagen, next(e for e in es if e.descripcion.strip().lower() == "repost"), "repost")
# 1-12-2026: con la lectura por la forma de la ✓ (check_por_forma) este fotograma ya se lee bien: sin repost.
caso("billetes con textura detrás de Repost (sin repost): «sin repost», nunca «ya hecho»",
     leido is False, f"ahora={leido}")
leido = estado_leido(imagen, next(e for e in es if e.id == "like_button"), "like")
caso("mismo fotograma: Me gusta sin poner (no hay rojo)", leido is False, f"ahora={leido}")
ROJO = Image.new("RGB", (70, 70), (230, 40, 50))
caso("video rojo detrás del corazón: no se toma por me gusta",
     not isinstance(estado_leido(ROJO, boton_en((0, 0, 70, 70)), "like"), bool))

TEXTURA = Image.new("RGB", (70, 70), (250, 250, 250))
dt = ImageDraw.Draw(TEXTURA)
for i in range(0, 70, 6):
    for j in range(0, 70, 6):
        if (i + j) % 12 == 0:
            dt.rectangle((i, j, i + 2, j + 2), fill=(40, 40, 40))
caso("video con textura detrás de Repost: la lectura relativa no lo da por hecho (duda)",
     visual.estado_relativo(TEXTURA, boton_en((0, 0, 70, 70)), "repost", "reel") is None)

for c in NEO_CASOS["barras"]:
    v = visual.progreso_reel(Image.open(os.path.join(NEO, c["archivo"])), boton_en(c["limites"]))
    caso(f"barra 1080x2400 {c['archivo'][:11]} con video gris uniforme encima: se lee {c['avance']:.1%}",
         v is not None and abs(v - c["avance"]) < .005, f"ahora={v}")
v = visual.progreso_reel(Image.open(os.path.join(NEO, "neofitafer_RFCN809KCBJ_reel3_pausado.png")), BARRA)
caso("barra 576 px del reel de billetes: se lee 11 %", v is not None and abs(v - .111) < .005, f"ahora={v}")
caso("video gris uniforme sin barra abajo → no se toma por una barra llena",
     visual.progreso_reel(Image.new("RGB", (ANCHO, ALTO), (205, 205, 205)), BARRA) is None)
for nombre, esperado in LECTURAS.items():  # las barras ya validadas se siguen leyendo igual
    v = visual.progreso_reel(Image.open(os.path.join(carpeta, nombre)), BARRA)
    caso(f"barra validada {nombre[6:-4]} sigue en {esperado:.1%}", v is not None and abs(v - esperado) < .005, f"ahora={v}")

CENTRO_PAUSA = (288, 620)


class FakeReelPausa(FakeTel):
    """Reel en pausa con su botón Reproducir; el toque en el centro alterna reproducir y pausar."""

    def __init__(self):
        super().__init__()
        self.pausado, self.dudas = True, 0
        self.al_tocar[CENTRO_PAUSA] = lambda tel: setattr(tel, "pausado", not tel.pausado)

    def elementos_actuales(self):
        es = super().elementos_actuales()
        if self.modo == "reel" and self.pausado:
            es.append(el(desc="Play", id="clips_pause_button", centro=CENTRO_PAUSA, limites=(237, 569, 339, 671)))
        return es


def estado_con_dudas(t):
    """Las primeras `t.dudas` lecturas salen dudosas, como sobre un fotograma blanco."""
    def estado(imagen, elemento, accion, tipo):
        if t.dudas > 0:
            t.dudas -= 1
            raise NoEncontrado(f"estado visual ambiguo de {accion}; no se alternará el botón")
        return t.estado[accion]
    return estado


def interactuar_con_dudas(t, tipo="reel"):
    f = fila_nueva()
    mod.estado_visual = estado_con_dudas(t)
    try:
        r, e = valor(lambda: mod.interactuar(t, params(revertir_prueba=False), f, tipo))
    finally:
        mod.estado_visual = estado_falso
    return r, e, f


t = FakeReelPausa(); t.dudas = 1; ACTUAL["tel"] = t
r, e, f = interactuar_con_dudas(t)
caso("fotograma dudoso: avanza el reel (reproduce y pausa), vuelve a leer y da me gusta y repost",
     e is None and t.toques == [CENTRO_PAUSA, CENTRO_PAUSA, LIKE, REPOST] and t.pausado
     and f["me gusta"] == 1 and f["reposts"] == 1, f"{e!r} {t.toques} {f}")
t = FakeReelPausa(); t.dudas = 99; ACTUAL["tel"] = t
r, e, f = interactuar_con_dudas(t)
caso("dudoso en 3 fotogramas: no toca me gusta ni repost, lo anota y la ronda sigue (sin error)",
     e is None and r is False and t.toques == [CENTRO_PAUSA] * 4 and t.pausado
     and "no se tocó me gusta ni repost" in f["notas"] and f["me gusta"] == 0 and f["reposts"] == 0,
     f"{e!r} {t.toques} {f}")
t = FakeTel(); t.dudas = 99; ACTUAL["tel"] = t  # reel sin botón Reproducir: no está en pausa
r, e, f = interactuar_con_dudas(t)
caso("dudoso y sin poder cambiar de fotograma: no toca nada, lo anota y sigue (sin error)",
     e is None and r is False and t.toques == [] and "no se tocó me gusta ni repost" in f["notas"],
     f"{e!r} {t.toques} {f}")


def interactuar_repost_dudoso(t):
    """Me gusta se lee bien; Repost sale dudoso en todos los fotogramas."""
    f = fila_nueva()

    def estado(imagen, elemento, accion, tipo):
        if accion == "repost":
            raise NoEncontrado("estado visual ambiguo de repost; no se alternará el botón")
        return t.estado[accion]
    mod.estado_visual = estado
    try:
        r, e = valor(lambda: mod.interactuar(t, params(revertir_prueba=False), f, "reel"))
    finally:
        mod.estado_visual = estado_falso
    return r, e, f


t = FakeReelPausa(); ACTUAL["tel"] = t
r, e, f = interactuar_repost_dudoso(t)
caso("solo Repost dudoso: da el me gusta, no toca Repost y lo anota", e is None and r is False
     and t.toques == [CENTRO_PAUSA] * 4 + [LIKE] and f["me gusta"] == 1 and f["reposts"] == 0
     and "no se tocó repost" in f["notas"], f"{e!r} {t.toques} {f}")
t = FakeReelPausa(); t.estado["like"] = True; ACTUAL["tel"] = t
r, e, f = interactuar_repost_dudoso(t)
caso("me gusta ya puesto y Repost dudoso: no lo da por reel ya hecho (la ronda no se para)",
     e is None and r is False and LIKE not in t.toques and REPOST not in t.toques, f"{e!r} {r!r} {t.toques}")
t = FakeTel(modo="foto"); ACTUAL["tel"] = t; t.dudas = 1
t.extra["foto"] = [el("autor.x", id="row_feed_photo_profile_name", centro=(100, 300)),
                   el(desc="Like", id="row_feed_button_like", centro=(40, 900))]
r, e, f = interactuar_con_dudas(t, "feed")
caso("en una foto del feed una duda sigue siendo error y no se toca nada", isinstance(e, NoEncontrado)
     and not t.toques, f"{e!r} {t.toques}")


class FakeReelSinBarra(FakeReel):
    """Video horizontal: tiene botón Reproducir pero ninguna barra de progreso."""

    def __init__(self):
        super().__init__()
        for modo in ("pausado", "sonando"):
            self.extra[modo] = [x for x in self.extra[modo] if x["id"] != "scrubber"]


t, f = FakeReelSinBarra(), fila_nueva()
e = lanza(lambda: mod.ver_completo(t, params(), f, [Elemento(x) for x in t.elementos_actuales()]))
caso("reel sin barra: se reproduce un tiempo, se pausa y sigue; no cuenta como completo",
     e is None and taps(t) == [CENTRO, CENTRO] and t.modo == "pausado" and f["reels completos"] == 0
     and "sin barra" in f["notas"], f"{e!r} {t.toques} {f}")
t, f = FakeReelSinBarra(), fila_nueva()
t.imagenes = {"sonando": Image.new("RGB", (ANCHO, ALTO), "black")}
e = lanza(lambda: mod.ver_completo(t, params(), f, [Elemento(x) for x in t.elementos_actuales()]))
caso("si mientras suena cambia la pantalla: no toca a ciegas para pausar y da error",
     isinstance(e, NoEncontrado) and taps(t) == [CENTRO], f"{e!r} {t.toques}")
t, f, e = ver(mod, [None, None])
caso("barra ilegible en dos lecturas al empezar: se reproduce por tiempo, sin error",
     e is None and taps(t) == [CENTRO, CENTRO] and t.modo == "pausado" and f["reels completos"] == 0
     and "barra de progreso" in f["notas"], f"{e!r} {t.toques} {f}")
t, f, e = ver(mod, [None, 0.0, .5, .95, .02, .03])
caso("barra ilegible solo en la primera lectura: se sigue confirmando el final por la barra",
     e is None and f["reels completos"] == 1, f"{e!r} {t.toques} {f}")

# --- Feed «Las más recientes (me gusta a cada una)», 24-11-2026 ---------------------------------------
# Con «Primera publicación» el feed de @neofitafer quedaba «saltado (reel)» aunque posts_a_ver valía 20.
# Pantallas reales del feed de la cuenta (RFCN809KCBJ, RFCN104YL0H, RFCN20CJ3WJ), solo navegando.
FEEDN = os.path.join(carpeta, "instagram_feed_neofitafer")


def cargar_feed(nombre):
    with open(os.path.join(FEEDN, nombre + ".json"), encoding="utf-8") as f:
        return [Elemento(x) for x in json.load(f)], Image.open(os.path.join(FEEDN, nombre + ".png")).convert("RGB")


caso("opción nueva en las dos rondas", mod.FEED_RECIENTES in normal.opciones["seleccion_posts"]
     and mod.FEED_RECIENTES in reversible.opciones["seleccion_posts"] and valida(seleccion_posts=mod.FEED_RECIENTES,
                                                                                posts_a_ver=20) is True)
es, img = cargar_feed("feed_RFCN809KCBJ_paso06")
posts = visual.publicaciones_en_pantalla(es, img, "neofitafer")
caso("feed real: carrusel con su corazón entero; el corazón cortado bajo la barra de arriba no es suyo",
     len(posts) == 1 and posts[0]["media"] == ("Photo 1 of 5 by Fernanda Angulo Garcia",)
     and posts[0]["like"]["limites"] == [19, 1055, 58, 1094] and all(e.centro[1] >= 347 for e in posts[0]["elementos"]),
     f"{[(q['cabecera'], q['like']) for q in posts]}")
es, img = cargar_feed("feed_RFCN809KCBJ_paso04")
posts = visual.publicaciones_en_pantalla(es, img, "neofitafer")
caso("feed real: reel con el corazón cortado por la barra de navegación (39x27) → no se toca",
     len(posts) == 1 and posts[0]["like"] is None and posts[0]["cabecera"].endswith("video August 10"))
es, img = cargar_feed("feed_RFCN809KCBJ_paso00")
posts = visual.publicaciones_en_pantalla(es, img, "neofitafer")
caso("feed real: reel arriba del todo con su corazón entero sobre la barra de navegación",
     len(posts) == 1 and posts[0]["like"] is not None and posts[0]["media"] == ())
es, img = cargar_feed("feed_RFCN809KCBJ_paso02")
posts = visual.publicaciones_en_pantalla(es, img, "neofitafer")
caso("feed real: dos carruseles con la misma cabecera se distinguen por la altura",
     len(posts) == 2 and visual.misma_publicacion(posts[0], posts[1])
     and visual.la_mas_cercana(posts, posts[1], posts[1]["arriba"] - 60, img.height * .3) is posts[1]
     and visual.la_mas_cercana(posts, posts[0], posts[0]["arriba"] + 60, img.height * .3) is posts[0])
caso("la cabecera se reconoce aunque avance la hora («18 hours ago» → «19 hours ago»)",
     visual.misma_publicacion({"cabecera": "x posted a video 18 hours ago", "media": ()},
                              {"cabecera": "x posted a video 19 hours ago", "media": ()})
     and not visual.misma_publicacion({"cabecera": "x posted a photo 1 day ago", "media": ("Photo by A",)},
                                      {"cabecera": "x posted a photo 1 day ago", "media": ("Photo 1 of 3 by A",)}))
es, img = cargar_feed("feed_RFCN809KCBJ_paso06")
sobre = {nombre: visual._sobre_boton(es, x, y, img.width) for nombre, (x, y) in
         {"me gusta": (38, 1074), "repost": (206, 1074), "seguir": (493, 100), "foto": (288, 700)}.items()}
caso("deslizar: nunca empieza sobre Me gusta, Repost ni Seguir; sí sobre la foto",
     sobre == {"me gusta": True, "repost": True, "seguir": True, "foto": False}, f"{sobre}")

leidos, mal = 0, []
for ruta in sorted(glob.glob(os.path.join(FEEDN, "*.json"))):
    es, img = cargar_feed(os.path.basename(ruta)[:-5])
    for e in es:
        x1, y1, x2, y2 = e["limites"]
        if e.id != "row_feed_button_like" or y2 - y1 < .8 * (x2 - x1):
            continue
        real = e.descripcion == "Liked"
        try:  # sin la descripción: solo los píxeles
            v = visual.estado_visual(img, Elemento({**e, "descripcion": ""}), "like", "feed")
        except NoEncontrado as x:
            v = f"duda: {x}"
        leidos += 1
        if v is not real:
            mal.append(f"{os.path.basename(ruta)} {e['limites']}: {v}")
caso(f"feed real: el corazón se lee por sus píxeles en {leidos} botones (reels, carruseles y fotos)",
     not mal and leidos >= 12, "; ".join(mal))
caso("«Liked» en la descripción del corazón = ya tiene me gusta",
     visual.estado_visual(BLANCO, Elemento({**boton_en((19, 500, 58, 539)), "descripcion": "Liked"}), "like", "feed")
     is True)

ZONA_ARRIBA, ZONA_ABAJO = 145, 1203


class ImagenesFeed(dict):
    """La captura del feed cambia al desplazarse (una franja oscura que sube con la lista)."""

    def __init__(self, tel):
        super().__init__()
        self.tel = tel

    def get(self, modo, defecto=None):
        if modo != "feed":
            return defecto
        img = Image.new("RGB", (ANCHO, ALTO), "white")
        y = ZONA_ARRIBA + (-self.tel.offset) % (ZONA_ABAJO - ZONA_ARRIBA - 60)
        ImageDraw.Draw(img).rectangle((0, y, ANCHO, y + 60), fill=(30, 30, 30))
        return img


class FakeFeed(FakeTel2):
    """Feed de una cuenta que se desplaza de verdad: cabecera, imagen, barra de botones y texto por
    publicación, recortados como uiautomator por la barra superior y la de navegación."""

    def __init__(self, posts, inercia=0.0, cuenta="autor.x"):
        super().__init__(cuenta, modo="perfil")
        self.posts, self.inercia, self.offset, self.slop = posts, inercia, 0, 0
        self.tocados, self.reposteados, self.mal = [], [], []
        y = ZONA_ARRIBA
        for i, q in enumerate(posts):
            q.setdefault("autor", cuenta)
            q.setdefault("liked", False)
            q.setdefault("reposted", False)  # 1-12-2026: repost en el feed
            q.setdefault("alto", 600)
            q.setdefault("nombre", f"p{i + 1}")
            q["y"] = y
            y += 83 + q["alto"] + 73 + 90
        self.maximo = max(0, y + 40 - ZONA_ABAJO)
        self.al_tocar[TARJETA] = lambda tel: setattr(tel, "modo", "feed")
        self.al_atras["feed"] = "perfil"
        self.imagenes = ImagenesFeed(self)

    def partes(self, q):
        y = q["y"] - self.offset
        b = y + 83 + q["alto"]
        tipo = q["tipo"]
        likes = 3 + q["liked"]  # el contador cambia al dar me gusta: nunca debe identificar la publicación
        media = {"photo": ("row_feed_photo_imageview", f"Photo by Autor X, {likes} likes"),
                 "carousel": ("carousel_image", f"Photo 1 of {q.get('fotos', 4)} by Autor X, {likes} likes"),
                 "video": ("media_group", "")}[tipo]
        return [("row_feed_profile_header", f"{q['autor']} posted a {tipo} {q['fecha']}", "", (0, y, 576, y + 83)),
                ("row_feed_photo_profile_name", "", q["autor"], (78, y, 506, y + 41)),
                (media[0], media[1], "", (0, y + 83, 576, b)),
                ("row_feed_button_like", "Like", "", (19, b + 17, 58, b + 56)),
                ("row_feed_button_comment", "Comment", "", (110, b, 148, b + 73)),
                ("", "Repost", "", (183, b, 228, b + 73)),
                ("", "", f"{q['autor']} texto de la publicación", (19, b + 73, 576, b + 133))]

    @staticmethod
    def recorte(x1, y1, x2, y2):
        y1, y2 = max(y1, ZONA_ARRIBA), min(y2, ZONA_ABAJO)
        return (x1, y1, x2, y2) if y2 > y1 else None

    def rect_like(self, q):
        return self.recorte(*self.partes(q)[3][3])

    def rect_repost(self, q):
        return self.recorte(*self.partes(q)[5][3])

    def elementos_actuales(self):
        if self.modo != "feed":
            return list(self.extra.get(self.modo, []))
        es = [el(id="action_bar", limites=(0, 55, 576, 145), centro=(288, 100)),
              el(id="follow_button", limites=(423, 67, 563, 134), centro=(493, 100)),
              el("Follow", id="action_bar_overflow_text", limites=(423, 67, 544, 121), centro=(483, 94)),
              el(desc="Home", id="home", limites=(224, 1203, 351, 1280), centro=(287, 1241)),
              el(desc="Back", id="back", limites=(386, 1203, 513, 1280), centro=(449, 1241))]
        for q in self.posts:
            for ident, desc, texto, rect in self.partes(q):
                r = self.recorte(*rect)
                if r:
                    es.append({**el(texto, desc, ident, ((r[0] + r[2]) // 2, (r[1] + r[3]) // 2), r),
                               "clase": "Button" if "button" in ident else ""})
        return es

    def toque(self, punto):
        self.toques.append(punto)
        if punto in self.al_tocar:
            self.al_tocar[punto](self)
            return
        for q in self.posts:
            r = self.rect_like(q)
            if self.modo == "feed" and r and ((r[0] + r[2]) // 2, (r[1] + r[3]) // 2) == tuple(punto):
                self.tocados.append(q["nombre"])
                if self.efecto:
                    q["liked"] = not q["liked"]
                return
            r = self.rect_repost(q)
            if self.modo == "feed" and r and ((r[0] + r[2]) // 2, (r[1] + r[3]) // 2) == tuple(punto):
                self.reposteados.append(q["nombre"])
                if self.efecto:
                    q["reposted"] = not q["reposted"]
                return
        self.mal.append(("toque fuera de un Me gusta o un Repost", punto))

    def _shell(self, comando):
        m = re.fullmatch(r"input swipe (\d+) (\d+) (\d+) (\d+) (\d+)", comando)
        if not m:
            raise AssertionError(f"orden no prevista: {comando}")
        x1, y1, x2, y2, ms = (int(v) for v in m.groups())
        self.toques.append(("deslizar", x1, y1, x2, y2, ms))
        for e in self.elementos_actuales():
            a, b, c, d = e["limites"]
            if (a <= x1 <= c and b <= y1 <= d and ("button" in e["id"] or "follow" in e["id"]
                                                   or e["descripcion"] in ("Repost", "Like"))):
                self.mal.append(("deslizamiento sobre un botón", e["id"] or e["descripcion"]))
        inercia = self.inercia() if callable(self.inercia) else self.inercia
        recorrido = max(0, abs(y1 - y2) - self.slop) * (1 + inercia)  # Android se come unos píxeles al empezar
        self.offset = int(max(0, min(self.maximo, self.offset + (recorrido if y1 > y2 else -recorrido))))


def estado_feed(t):
    def estado(imagen, elemento, accion, tipo):
        for q in t.posts:
            r = t.rect_like(q)
            if r and list(r) == list(elemento["limites"]):
                if q.get("dudoso"):
                    raise NoEncontrado("estado visual ambiguo de like; no se alternará el botón")
                return q["liked"]
            r = t.rect_repost(q)
            if r and list(r) == list(elemento["limites"]):
                if q.get("repost_dudoso"):
                    raise NoEncontrado("estado visual ambiguo de repost (el icono no se ve entero sobre el fondo "
                                       "de la app); no se alternará el botón")
                return q["reposted"]
        raise NoEncontrado("botón desconocido en la simulación")
    return estado


def correr_feed(posts, n, inercia=0.0, revertir=False, slop=0, seleccion=None, repost=False, **extra):
    """`repost`: «repost en feed» (1-12-2026). Las pruebas de antes, del recorrido y del me gusta, lo dejan apagado."""
    t, f = FakeFeed(posts, inercia), fila_nueva()
    t.slop = slop
    antes = (mod.abrir_pestana, mod.cuadricula, mod.estado_visual)
    mod.abrir_pestana = lambda tel, nombre: tel.toques.append(f"pestaña {nombre}")
    mod.cuadricula = lambda tel, tipo, cuenta, necesarias=1: [
        Elemento(el(desc="Reel by Autor X at row 1, column 1", id="image_button", centro=TARJETA))]
    mod.estado_visual = estado_feed(t)
    try:
        _, e = valor(lambda: mod.ronda_feed(t, params(revertir_prueba=revertir, posts_a_ver=n, repost_en_feed=repost,
                                                      seleccion_posts=seleccion or mod.FEED_RECIENTES, **extra), f))
    finally:
        mod.abrir_pestana, mod.cuadricula, mod.estado_visual = antes
    return t, f, e


caso("«Las más recientes» es la opción por defecto y «Primera publicación» ya no sale en la lista",
     normal.parametros["seleccion_posts"] == mod.FEED_RECIENTES
     and normal.opciones["seleccion_posts"] == (mod.FEED_RECIENTES, "Recorrer y elegir al azar"))
caso("una configuración guardada con «Primera publicación» sigue siendo válida", valida(seleccion_posts="Primera publicación") is True)


def mezcla(k=8):
    tipos = ("video", "carousel", "photo")
    return [{"tipo": tipos[i % 3], "fecha": f"{i + 1} days ago", "alto": (900, 576, 720)[i % 3]} for i in range(k)]


t, f, e = correr_feed(mezcla(8), 5)
caso("feed: me gusta a las 5 más recientes (reel, carrusel y foto), en orden y una vez cada una",
     e is None and t.tocados == ["p1", "p2", "p3", "p4", "p5"] and f["me gusta"] == 5 and not t.mal
     and f["feed"].startswith("5 de 5 revisadas: 5 me gusta nuevos") and t.toques[-1] == "atrás",
     f"{e!r} {t.tocados} {t.mal} {f}")
t, f, e = correr_feed(mezcla(8), 4, seleccion="Primera publicación")
caso("configuración antigua «Primera publicación» con posts a ver 4: me gusta a las 4 más recientes (el reel incluido)",
     e is None and t.tocados == ["p1", "p2", "p3", "p4"] and "saltado" not in f["feed"], f"{e!r} {t.tocados} {f}")
posts = mezcla(8)
posts[1]["liked"] = posts[3]["liked"] = True
t, f, e = correr_feed(posts, 6)
caso("feed: las que ya tenían me gusta no se tocan y se sigue hasta completar las pedidas",
     e is None and t.tocados == ["p1", "p3", "p5", "p6"] and "4 me gusta nuevos, 2 ya lo tenían" in f["feed"],
     f"{e!r} {t.tocados} {f}")
t, f, e = correr_feed(mezcla(6), 20)
caso("feed: piden 20 y la cuenta tiene 6 → las 6 y se anota",
     e is None and t.tocados == [f"p{i}" for i in range(1, 7)] and f["feed"].startswith("6 de 20 revisadas")
     and "solo mostró 6" in f["notas"], f"{e!r} {t.tocados} {f}")
t, f, e = correr_feed(mezcla(12), 10, inercia=.3)
caso("feed: con la lista corriendo un 30 % de más no se salta ni repite ninguna",
     e is None and t.tocados == [f"p{i}" for i in range(1, 11)] and not t.mal, f"{e!r} {t.tocados} {t.mal}")
import random as azar  # noqa: E402
azar.seed(24112026)
for vuelta in range(5):
    t, f, e = correr_feed(mezcla(32), 30, inercia=lambda: azar.uniform(-.05, .3), slop=12)
    if not (e is None and t.tocados == [f"p{i}" for i in range(1, 31)] and not t.mal):
        break
caso("feed: 30 publicaciones con la lista corriendo al azar (-5 % a +30 %) y gestos que se comen 12 px",
     e is None and t.tocados == [f"p{i}" for i in range(1, 31)] and not t.mal
     and f["feed"].startswith("30 de 30 revisadas"), f"vuelta {vuelta}: {e!r} {t.tocados} {t.mal}")
t, f, e = correr_feed([{"tipo": "video", "fecha": "2 days ago", "alto": 900} for _ in range(6)], 6, inercia=.1)
caso("feed: seis reels seguidos con la misma cabecera → los seis, en orden",
     e is None and t.tocados == [f"p{i}" for i in range(1, 7)], f"{e!r} {t.tocados}")
posts = mezcla(6)
posts[2]["alto"] = 1100  # foto 4:5 en una pantalla 16:9 (RFCN20J7MQL): con la cabecera arriba no cabe su corazón
t, f, e = correr_feed(posts, 5, inercia=.1, slop=12)
caso("feed: publicación más alta que la pantalla → se sube hasta su corazón y recibe su me gusta",
     e is None and t.tocados == ["p1", "p2", "p3", "p4", "p5"] and not f["notas"] and not t.mal,
     f"{e!r} {t.tocados} {t.mal} {f}")
posts = mezcla(6)
posts[2]["alto"] = 3000
t, f, e = correr_feed(posts, 5)
caso("feed: publicación enorme cuyo corazón no aparece → no se toca, se anota y se sigue",
     e is None and t.tocados == ["p1", "p2", "p4", "p5"] and "no cabe entero" in f["notas"]
     and f["feed"].startswith("5 de 5 revisadas") and "1 sin tocar" in f["feed"], f"{e!r} {t.tocados} {f}")
posts = mezcla(7)
posts[2]["autor"] = "otra.cuenta"
t, f, e = correr_feed(posts, 5)
caso("feed: publicación de otra cuenta en medio → ni se toca ni se cuenta",
     e is None and t.tocados == ["p1", "p2", "p4", "p5", "p6"], f"{e!r} {t.tocados}")
posts = mezcla(6)
posts[2]["autor"] = "hemodinamia.x and autor.x"  # colaboración real vista en @neofitafer (24-11-2026)
t, f, e = correr_feed(posts, 5)
caso("feed: colaboración («otra.cuenta and autor.x») cuenta como de la cuenta y recibe su me gusta",
     e is None and t.tocados == ["p1", "p2", "p3", "p4", "p5"], f"{e!r} {t.tocados} {f['notas']}")
caso("autores de una colaboración en inglés y en español",
     mod.autores_de("otra.cuenta and neofitafer") == ["otra.cuenta", "neofitafer"]
     and mod.autores_de("otra.cuenta y neofitafer") == ["otra.cuenta", "neofitafer"]
     and mod.autores_de("neofitafer") == ["neofitafer"])
deslizados = [x for x in t.toques if isinstance(x, tuple) and x[0] == "deslizar"]
caso("feed: ningún gesto es tan corto que Android lo pueda tomar por un toque",
     deslizados and all(abs(x[2] - x[4]) >= ALTO * mod.DESLIZAR_MINIMO for x in deslizados),
     f"{[abs(x[2] - x[4]) for x in deslizados]}")
es = [Elemento(el(desc="Reel by A, double tap to like", id="clips_video_container", centro=(288, 700),
                  limites=(0, 300, 576, 1100)) | {"clase": "Button"})]
caso("una superficie grande (video del feed) no es un botón; un icono pequeño sí",
     not mod._sobre_boton(es, 288, 900, ANCHO, ALTO)
     and mod._sobre_boton([Elemento(el(desc="Like", id="x", centro=(38, 900)))], 38, 900, ANCHO, ALTO))
posts = mezcla(6)
posts[1]["dudoso"] = True
t, f, e = correr_feed(posts, 4)
caso("feed: corazón dudoso → esa no se toca, se anota y se sigue",
     e is None and t.tocados == ["p1", "p3", "p4"] and "ambiguo" in f["notas"], f"{e!r} {t.tocados} {f}")
posts = mezcla(8)
for q in posts[1:4]:
    q["dudoso"] = True
t, f, e = correr_feed(posts, 8)
caso("feed: tres dudosas seguidas → se deja el feed de esa cuenta con error",
     isinstance(e, NoEncontrado) and "tres publicaciones seguidas" in str(e) and t.tocados == ["p1"],
     f"{e!r} {t.tocados}")
t, f, e = correr_feed(mezcla(5), 3, revertir=True)
caso("feed reversible: cada me gusta de prueba se retira y se comprueba",
     e is None and t.tocados == ["p1", "p1", "p2", "p2", "p3", "p3"] and f["revertidos"] == 3
     and not any(q["liked"] for q in t.posts), f"{e!r} {t.tocados} {f}")
t = FakeFeed(mezcla(5))
t.efecto = False
f = fila_nueva()
antes = (mod.abrir_pestana, mod.cuadricula, mod.estado_visual)
mod.abrir_pestana, mod.estado_visual = (lambda tel, nombre: None), estado_feed(t)
mod.cuadricula = lambda tel, tipo, cuenta, necesarias=1: [Elemento(el(desc="Reel", id="image_button", centro=TARJETA))]
try:
    _, e = valor(lambda: mod.ronda_feed(t, params(revertir_prueba=False, seleccion_posts=mod.FEED_RECIENTES,
                                                  posts_a_ver=5), f))
finally:
    mod.abrir_pestana, mod.cuadricula, mod.estado_visual = antes
caso("feed: un me gusta que no se confirma para el teléfono (bloqueado), sin seguir tocando",
     isinstance(e, mod.Bloqueado) and t.tocados == ["p1"], f"{e!r} {t.tocados}")

# RFCN20J7MQL, 24-11-2026: el reel falló en los 3 intentos y el feed de @neofitafer nunca se hizo.
def ejecutar_con(reels_fallan, **extra):
    t = FakeTel2(modo="inicio")
    t.extra["inicio"] = [el(desc="Search and explore", id="search_tab", centro=BUSCAR)]
    pasos = []
    antes = (mod.ir_a_cuenta, mod.ronda_reels, mod.ronda_feed)

    def reels(tel, p, fila):
        pasos.append("reels")
        if reels_fallan:
            raise NoEncontrado("no se confirmó el final del reel en 600 s (límite de espera)")

    def feed(tel, p, fila):
        pasos.append("feed")
        fila["feed"], fila["feed completo"] = "20 de 20 revisadas: 20 me gusta nuevos, 0 ya lo tenían", True

    mod.ir_a_cuenta = lambda tel, cuenta: pasos.append("perfil")
    mod.ronda_reels, mod.ronda_feed = reels, feed
    try:
        filas, e = valor(lambda: mod.ejecutar(t, params(cuentas=["autor.x"], revertir_prueba=False, **extra)))
    finally:
        mod.ir_a_cuenta, mod.ronda_reels, mod.ronda_feed = antes
    return filas, e, pasos


filas, e, pasos = ejecutar_con(True)
caso("si fallan los reels, el feed se hace igual (perfil abierto de nuevo) y la cuenta queda en error por los reels",
     e is None and pasos == ["perfil", "reels", "perfil", "feed"] and filas[0]["estado"] == "error"
     and filas[0]["feed"].startswith("20 de 20") and "final del reel" in filas[0]["notas"], f"{e!r} {pasos} {filas}")
reintento = mod.parametros_reintento(params(cuentas=["autor.x"]), filas)
filas2, e2, pasos2 = ejecutar_con(False, **{k: v for k, v in reintento.items() if k == "feed_hecho"})
caso("el reintento repite solo los reels: el feed ya recorrido no se vuelve a hacer",
     reintento["feed_hecho"] == ["autor.x"] and e2 is None and pasos2 == ["perfil", "reels"]
     and filas2[0]["estado"] == "correcto" and filas2[0]["feed"] == "ya hecho en el intento anterior",
     f"{reintento} {e2!r} {pasos2} {filas2}")
filas3, e3, pasos3 = ejecutar_con(True, incluir_feed=False)
caso("sin feed, un fallo de los reels sigue siendo error sin más pasos",
     e3 is None and pasos3 == ["perfil", "reels"] and filas3[0]["estado"] == "error", f"{e3!r} {pasos3}")

# --- 25-11-2026: Instagram cambió la pantalla «Posts» y la ✓ del repost sobre fondos con textura ----------
# 1) @neofitafer, 15:08-15:41 y 16:00 (RFCN809KCBJ): ya no hay `action_bar` en «Posts» (ahora
#    action_bar_new_title_container + action_bar_button_back + follow_button) y la lista que ve uiautomator acaba
#    en y=1148 sin botones de Android. Con la zona 0-1280 la primera publicación se perdía bajo la barra.
es, img = cargar_feed("diag_feed_abierto_RFCN809KCBJ")
caso("pantalla «Posts» nueva: zona del feed bajo la barra (145) y hasta donde llega la lista (1148)",
     visual.zona_feed(es, img) == (145, 1148), f"{visual.zona_feed(es, img)}")
caso("pantalla «Posts» nueva: la primera publicación con su corazón cortado (39x1) no cuenta como entero",
     [(q["arriba"], q["like"]) for q in visual.publicaciones_en_pantalla(es, img, "neofitafer")] == [(145, None)])
es, img = cargar_feed("feed_RFCN809KCBJ_paso00")
caso("pantalla «Posts» de antes: la zona sigue igual (145-1203)", visual.zona_feed(es, img) == (145, 1203),
     f"{visual.zona_feed(es, img)}")
es, img = cargar_feed("feed_RFCN809KCBJ_paso06")
caso("feed de antes: un carrusel que acaba antes del fondo no encoge la zona por debajo del 85 %",
     visual.zona_feed(es, img)[1] >= ALTO * .85, f"{visual.zona_feed(es, img)}")

# 2) @santiagoealcala, 10:50 (5 teléfonos «bloqueado: no se confirmó repost activado»): el repost se hizo (✓ blanca,
#    contador +1) pero detrás del icono había una pared con textura y la lectura no lo confirmaba. Y 4 lecturas
#    «dudosas» sin ✓ sobre una estantería oscura. Pantallas reales a 1080x2400.
SANTI = os.path.join(carpeta, "instagram_santiago")
BOTON_R = Elemento({"limites": [924, 1146, 1056, 1278], "centro": [990, 1212], "descripcion": "Repost"})
x1, y1, x2, y2 = BOTON_R["limites"]
CAJA_V = (round(x1 + .28 * 132), round(y1 + .28 * 132), round(x1 + .72 * 132), round(y1 + .72 * 132))
sin_rep = {s: Image.open(os.path.join(SANTI, f"sin_repost_{s}.png")).convert("RGB")
           for s in ("RFCN200V4YV", "RFCN20L8H3F", "RFCN20PPYJX", "RFCN600S55V")}
con_rep = {s: Image.open(os.path.join(SANTI, f"con_repost_{s}.png")).convert("RGB") for s in ("RFCN205DNJE", "RFCN809KCBJ")}


def lectura(img):
    try:
        return visual.estado_visual(img, BOTON_R, "repost", "reel")
    except NoEncontrado:
        return "duda"


caso("repost sin ✓ sobre pared/estantería oscura: ahora «sin repost» (antes «dudoso»)",
     all(lectura(i) is False for i in sin_rep.values()), f"{ {s: lectura(i) for s, i in sin_rep.items()} }")
confirmados, distintos = [], []
for s, antes in sin_rep.items():
    for c, con in con_rep.items():
        despues = antes.copy()
        despues.paste(con.crop(CAJA_V), CAJA_V[:2])  # la ✓ real en el mismo fotograma (el reel está en pausa)
        confirmados.append(visual.cambio_confirmado(antes, despues, BOTON_R, "repost", True)
                           and visual.cambio_confirmado(despues, antes, BOTON_R, "repost", False))
caso("repost hecho sobre fondo con textura: se confirma comparando con la captura de antes del toque (8 de 8)",
     all(confirmados) and len(confirmados) == 8, f"{confirmados}")
caso("…pero nunca comparando con otro fotograma (lo de alrededor cambió)",
     not visual.cambio_confirmado(sin_rep["RFCN200V4YV"], con_rep["RFCN205DNJE"], BOTON_R, "repost", True))
caso("con la ✓ sobre la pared, la lectura sola sigue sin atreverse a decir «ya hecho» (no se salta a ciegas)",
     all(lectura(i) == "duda" for i in con_rep.values()))


class TelCapturas:
    """Teléfono mínimo para esperar_estado: devuelve una captura fija y guarda los mensajes."""

    def __init__(self, imagen):
        self.serie, self.logs = "SIM", []
        self.ctrl = types.SimpleNamespace(screenshot=lambda serie: (imagen, 1.0))

    def log(self, texto):
        self.logs.append(texto)


antes = sin_rep["RFCN600S55V"]
despues = antes.copy()
despues.paste(con_rep["RFCN809KCBJ"].crop(CAJA_V), CAJA_V[:2])
t_cap = TelCapturas(despues)
e = valor(lambda: visual.esperar_estado(t_cap, BOTON_R, "repost", "reel", True, antes=antes))[1]
caso("esperar_estado confirma el repost comparando y lo anota en el Registro",
     e is None and any("comparando" in l for l in t_cap.logs), f"{e!r} {t_cap.logs}")
e = valor(lambda: visual.esperar_estado(TelCapturas(despues), BOTON_R, "repost", "reel", True))[1]
caso("sin la captura de antes, ese mismo repost no se confirma (como antes: se para sin repetir)",
     isinstance(e, NoEncontrado), f"{e!r}")
e = valor(lambda: visual.esperar_estado(TelCapturas(antes), BOTON_R, "repost", "reel", True, antes=antes))[1]
caso("si el toque no hizo nada, comparando tampoco se confirma", isinstance(e, NoEncontrado), f"{e!r}")

# 3) Celdas descritas con el nombre visible («Reel by Fernanda Angulo Garcia at row 1, column 1»).
visual.NOMBRES_VISIBLES["neofitafer"] = "Fernanda Angulo Garcia"
caso("reel con el nombre visible de la cuenta o con su usuario: los dos son suyos; otro nombre no",
     visual.reel_de("Reel by Fernanda Angulo Garcia at row 1, column 1", "neofitafer")
     and visual.reel_de("Reel by neofitafer. View Count 798.", "neofitafer")
     and not visual.reel_de("Reel by Santiago Alcala at row 1, column 1", "neofitafer")
     and not visual.reel_de("Reel by neofitafer2. View Count 1.", "neofitafer"))
visual.NOMBRES_VISIBLES.clear()

# --- 1-12-2026: «problemas con los repost» -------------------------------------------------------------
# 30-11: 13 teléfonos «no se distinguió si ya estaba» con la ✓ puesta (tela azul y fondo beige) y 4 teléfonos
# parados con «no se confirmó repost activado» con la ✓ puesta y el contador +1 (fondo beige claro). En vivo
# (RFCN801VW9A, prueba reversible): Repost → «Reposted 6 times» pasó a 7 al instante; al quitarlo, a 6.
# 1) Lectura por la forma de la ✓ (check_por_forma) en recortes de botones reales con su estado conocido.
REP = os.path.join(carpeta, "instagram_repost_check")
with open(os.path.join(REP, "indice.json"), encoding="utf-8") as f:
    REP_CASOS = json.load(f)
mal_forma, mal_visual = [], []
for c in REP_CASOS:
    img = Image.open(os.path.join(REP, c["archivo"])).convert("RGB")
    b = boton_en(c["limites"])
    forma = visual.check_por_forma(img, b)
    leido = valor(lambda: visual.estado_visual(img, b, "repost", "reel"))[0]
    if forma is not c["real"]:
        mal_forma.append(f"{c['archivo']}: {forma}")
    if leido is not c["real"]:
        mal_visual.append(f"{c['archivo']}: {leido}")
con_check = sum(c["real"] for c in REP_CASOS)
caso(f"forma de la ✓ en {len(REP_CASOS)} botones reales ({con_check} con ✓, {len(REP_CASOS) - con_check} sin; 576 y 1080 px)",
     not mal_forma and len(REP_CASOS) >= 30, "; ".join(mal_forma))
caso("…y la lectura completa del repost (estado_visual) da lo mismo: ninguno queda «dudoso»",
     not mal_visual, "; ".join(mal_visual))
caso("las 13 lecturas «dudosas» del 30-11 con ✓ (tela azul y beige) ahora se leen «ya puesto»",
     sum(c["real"] and "30-11 «dudoso»" in c["nota"] for c in REP_CASOS) == 13
     and not any("dudoso" in m for m in mal_visual))
caso("los 4 teléfonos parados el 30-11 (✓ sobre beige claro) ahora la leen puesta",
     sum("bloqueado" in c["nota"] for c in REP_CASOS) == 4 and not any("_error_" in m for m in mal_visual))
for s in ("RFCN205DNJE", "RFCN809KCBJ"):
    img = con_rep[s]
    caso(f"@santiagoealcala {s}: ✓ sobre pared con textura, en su sitio real → «ya puesto» por la forma",
         visual.check_por_forma(img, boton_en([924, 1260, 1056, 1392])) is True)
caso("rectángulo desalineado (las flechas no están donde deben): la forma no decide",
     visual.check_por_forma(con_rep["RFCN205DNJE"], BOTON_R) is None)
with open(os.path.join(NEO, "neofitafer_RFCN809KCBJ_reel1_pausado.json"), encoding="utf-8") as f:
    es_blanca = [Elemento(x) for x in json.load(f)]
img_blanca = Image.open(os.path.join(NEO, "neofitafer_RFCN809KCBJ_reel1_pausado.png")).convert("RGB")
caso("diapositiva blanca detrás del icono: la forma no decide (todo es blanco)",
     visual.check_por_forma(img_blanca, next(e for e in es_blanca if e.descripcion.strip().lower() == "repost")) is None)
caso("video gris liso sin icono: la forma no decide", visual.check_por_forma(
    Image.new("RGB", (200, 200), (128, 128, 128)), boton_en((20, 20, 152, 152))) is None)

# 2) Contadores de un reel.


def es_con(accion, *textos):
    ident = "repost_count" if accion == "repost" else "like_count"
    return [Elemento({"id": ident, "descripcion": d, "texto": ""}) for d in textos]


LECTURAS_CONTADOR = [
    ("repost", "Reposted 7 times", 7), ("repost", "Reposted 1 time", 1), ("repost", "Reposteado 16 veces", 16),
    ("repost", "Reposteado 1 vez", 1), ("repost", "Reposted 1,234 times", 1234), ("repost", "Reposteado 1.234 veces", 1234),
    ("repost", "Reposted 1.2K times", None), ("repost", "Reposteado 1,2 mil veces", None),
    ("like", "Like number is 22. View likes", 22), ("like", "Número de Me gusta: 51. Ver Me gusta.", 51),
    ("like", "Like number is 1.5K. View likes", None), ("like", "Like number is 1,204. View likes", 1204),
]
mal = [f"{t!r} → {visual.contador(es_con(a, t), a)}" for a, t, n in LECTURAS_CONTADOR if visual.contador(es_con(a, t), a) != n]
caso(f"contador: {len(LECTURAS_CONTADOR)} formatos (inglés/español, miles, «1.2K» no se usa)", not mal, "; ".join(mal))
caso("contador: sin elemento o con dos → no se usa", visual.contador([], "repost") is None
     and visual.contador(es_con("repost", "Reposted 3 times", "Reposted 4 times"), "repost") is None)
CAMBIOS = [((6, 7, True), True), ((7, 6, False), True), ((6, 5, True), False), ((6, 8, True), False),
           ((None, 1, True), True), ((None, 2, True), False), ((None, 1, False), False), ((6, None, True), False)]
caso("cambio de contador: solo N→N+1 al poner, N→N−1 al quitar, o aparecer en 1",
     all(visual.cambio_de_contador(*a) is b for a, b in CAMBIOS),
     f"{[(a, visual.cambio_de_contador(*a)) for a, _ in CAMBIOS]}")


class TelContador(TelCapturas):
    """esperar_estado con una captura en la que el icono no confirma nada y un contador que se mueve."""

    def __init__(self, imagen, contadores):
        super().__init__(imagen)
        lista = list(contadores)
        self.ctrl.elements = lambda serie: ([{"id": "repost_count", "descripcion": f"Reposted {lista.pop(0) if len(lista) > 1 else lista[0]} times",
                                              "texto": "", "centro": [0, 0], "limites": [0, 0, 0, 0]}])


LISO, B_LISO = TEXTURA, boton_en((0, 0, 70, 70))  # video con textura: el icono no decide en ningún sentido
caso("(la captura de estas pruebas deja el icono en duda)",
     isinstance(valor(lambda: visual.estado_visual(LISO, B_LISO, "repost", "reel"))[1], NoEncontrado))
ANTES_6 = es_con("repost", "Reposted 6 times")
t_c = TelContador(LISO, [7])
e = valor(lambda: visual.esperar_estado(t_c, B_LISO, "repost", "reel", True, antes=LISO, es_antes=ANTES_6))[1]
caso("esperar_estado: el contador 6 → 7 confirma el repost aunque el icono no lo deje ver, y lo anota",
     e is None and any("contador (6 → 7)" in l for l in t_c.logs), f"{e!r} {t_c.logs}")
e = valor(lambda: visual.esperar_estado(TelContador(LISO, [6]), B_LISO, "repost", "reel", True, antes=LISO,
                                        es_antes=ANTES_6))[1]
caso("esperar_estado: si el contador no se mueve, no se confirma (se para sin repetir, como antes)",
     isinstance(e, NoEncontrado) and not isinstance(e, visual.AlReves), f"{e!r}")
e = valor(lambda: visual.esperar_estado(TelContador(LISO, [5]), B_LISO, "repost", "reel", True, antes=LISO,
                                        es_antes=ANTES_6))[1]
caso("esperar_estado: si el contador baja (6 → 5) avisa de que el toque lo quitó (AlReves)",
     isinstance(e, visual.AlReves), f"{e!r}")
e = valor(lambda: visual.esperar_estado(TelContador(LISO, [6]), B_LISO, "repost", "reel", False, antes=LISO,
                                        es_antes=es_con("repost", "Reposted 7 times")))[1]
caso("esperar_estado: al quitar (limpieza de la prueba), 7 → 6 también lo confirma", e is None, f"{e!r}")


# 3) La ronda con contadores (teléfono simulado).
class FakeContador(FakeTel):
    """Reel con «Like number is N» y «Reposted N times» que suben y bajan al tocar, como en vivo.
    `vision[accion][estado real]` es lo que se lee en el icono: True, False o None (dudoso)."""

    def __init__(self, real=None, vision=None, cuentas=(10, 6)):
        super().__init__()
        self.estado = dict(real or {"like": False, "repost": False})
        self.cuenta_like, self.cuenta_repost = cuentas
        self.vision = vision or {}

    def leer_estado(self, accion):
        v = self.vision.get(accion, {False: False, True: True})[self.estado[accion]]
        if v is None:
            raise NoEncontrado(f"estado visual ambiguo de {accion}; no se alternará el botón")
        return v

    def elementos_actuales(self):
        es = super().elementos_actuales()
        if self.modo == "reel":
            es.append(el(desc=f"Like number is {self.cuenta_like}. View likes", id="like_count", centro=(540, 850)))
            if self.cuenta_repost:
                n = self.cuenta_repost
                es.append(el(desc=f"Reposted {n} time{'s' if n != 1 else ''}", id="repost_count", centro=(540, 1000)))
        return es

    def toque(self, punto):
        accion = {LIKE: "like", REPOST: "repost"}.get(punto)
        antes = self.estado.get(accion) if accion else None
        super().toque(punto)
        if accion and self.estado[accion] != antes:
            delta = 1 if self.estado[accion] else -1
            if accion == "like":
                self.cuenta_like += delta
            else:
                self.cuenta_repost += delta


DUDA_SI_PUESTO = {"repost": {False: False, True: None}}  # sin ✓ se lee; con ✓ el video no deja verla
t = FakeContador(vision=DUDA_SI_PUESTO); ACTUAL["tel"] = t; f = fila_nueva()
r, e = valor(lambda: mod.interactuar(t, params(revertir_prueba=False), f, "reel"))
caso("ronda: repost confirmado por el contador (6 → 7) aunque el icono no deje ver la ✓",
     e is None and r is False and f["reposts"] == 1 and f["me gusta"] == 1 and t.cuenta_repost == 7
     and t.toques == [LIKE, REPOST] and any("contador (6 → 7)" in l for l in t.logs), f"{e!r} {t.toques} {f} {t.logs}")
t = FakeContador(vision=DUDA_SI_PUESTO, cuentas=(10, 0)); ACTUAL["tel"] = t; f = fila_nueva()
r, e = valor(lambda: mod.interactuar(t, params(revertir_prueba=False), f, "reel"))
caso("ronda: reel con 0 reposts (sin contador): se confirma al aparecer «Reposted 1 time»",
     e is None and f["reposts"] == 1 and t.cuenta_repost == 1 and any("sin contador → 1" in l for l in t.logs),
     f"{e!r} {f} {t.logs}")
LEE_MAL = {"repost": {True: False, False: False}}  # el icono parece sin ✓ aunque la tenga
t = FakeContador(real={"like": False, "repost": True}, vision=LEE_MAL); ACTUAL["tel"] = t; f = fila_nueva()
r, e = valor(lambda: mod.interactuar(t, params(revertir_prueba=False), f, "reel"))
caso("ronda: si el toque QUITA un repost que ya estaba (contador 6 → 5), lo vuelve a poner (5 → 6) y no lo cuenta",
     e is None and t.estado["repost"] is True and t.cuenta_repost == 6 and f["reposts"] == 0 and f["me gusta"] == 1
     and t.toques == [LIKE, REPOST, REPOST] and "ya tenía repost" in f["notas"], f"{e!r} {t.toques} {f}")
t = FakeContador(real={"like": True, "repost": True}, vision=LEE_MAL); ACTUAL["tel"] = t; f = fila_nueva()
toque_real, repost_tocado = t.toque, []


def toque_solo_una_vez(punto):
    if punto == REPOST:
        repost_tocado.append(punto)
        if len(repost_tocado) > 1:  # el segundo toque no hace nada
            t.toques.append(punto)
            return
    toque_real(punto)


t.toque = toque_solo_una_vez
r, e = valor(lambda: mod.interactuar(t, params(revertir_prueba=False), f, "reel"))
caso("ronda: si al volver a ponerlo no se confirma → para el teléfono con «REVISAR» (un solo intento)",
     isinstance(e, mod.Bloqueado) and "REVISAR" in f["notas"] and t.toques == [REPOST, REPOST], f"{e!r} {t.toques} {f}")
t = FakeContador(vision=DUDA_SI_PUESTO); ACTUAL["tel"] = t; f = fila_nueva()
r, e = valor(lambda: mod.interactuar(t, params(revertir_prueba=True), f, "reel"))
caso("ronda reversible con contador: pone y quita los dos, y los contadores vuelven a 10 y 6",
     e is None and t.toques == [LIKE, REPOST, REPOST, LIKE] and f["revertidos"] == 2
     and (t.cuenta_like, t.cuenta_repost) == (10, 6) and t.estado == {"like": False, "repost": False},
     f"{e!r} {t.toques} {f}")
t = FakeContador(); t.efecto = False; ACTUAL["tel"] = t; f = fila_nueva()
r, e = valor(lambda: mod.interactuar(t, params(revertir_prueba=False), f, "reel"))
caso("ronda: toque sin efecto (ni icono ni contador cambian) → se para como antes, sin repetir",
     isinstance(e, mod.Bloqueado) and t.toques == [LIKE], f"{e!r} {t.toques}")

# --- 1-12-2026: repost también en el feed («repost en feed») ----------------------------------------------
# 1) Lectura del icono del feed por su forma (repost_feed) en recortes reales. La regla anterior daba «ya puesto»
#    en publicaciones sin ✓ (8 de 23); y con la vista de apps recientes encima (RFCN20CJ3WJ) leía «sin repost».
with open(os.path.join(REP, "indice_feed.json"), encoding="utf-8") as f:
    REP_FEED = json.load(f)
mal_feed, mal_feed_visual = [], []
for c in REP_FEED:
    img = Image.open(os.path.join(REP, c["archivo"])).convert("RGB")
    b = boton_en(c["limites"])
    leido = visual.repost_feed(img, b)
    if leido is not c["real"]:
        mal_feed.append(f"{c['archivo']}: {leido}")
    v, err = valor(lambda: visual.estado_visual(img, b, "repost", "feed"))
    if (c["real"] is None and not isinstance(err, NoEncontrado)) or (c["real"] is not None and v is not c["real"]):
        mal_feed_visual.append(f"{c['archivo']}: {v} {err!r}")
n_con = sum(c["real"] is True for c in REP_FEED)
n_sin = sum(c["real"] is False for c in REP_FEED)
caso(f"feed: forma del icono Repost en {len(REP_FEED)} botones reales ({n_con} con ✓, {n_sin} sin, "
     f"{len(REP_FEED) - n_con - n_sin} cortados o tapados; 576, 720 y 1080 px)", not mal_feed and n_con >= 14 and n_sin >= 16,
     "; ".join(mal_feed))
caso("feed: estado_visual del repost da lo mismo, y con el icono cortado o tapado queda en duda (no se toca)",
     not mal_feed_visual, "; ".join(mal_feed_visual))
caso("feed: con la vista de apps recientes encima (RFCN20CJ3WJ, 1-12-2026) ya no lee «sin repost»: duda",
     any("recientes" in c["nota"] and c["real"] is None for c in REP_FEED) and not any("110813" in m for m in mal_feed))
caso("feed: zona lisa sin icono (otra pantalla) → no decide",
     visual.repost_feed(Image.new("RGB", (80, 120), (255, 255, 255)), boton_en((10, 10, 70, 110))) is None
     and visual.repost_feed(Image.new("RGB", (80, 120), (120, 130, 150)), boton_en((10, 10, 70, 110))) is None)

# 2) La ronda por el feed con «repost en feed».
caso("parámetro «repost en feed» (sí por defecto) en las dos rondas, con su ayuda, y se valida como casilla",
     all(s.parametros.get("repost_en_feed") is True and "repost_en_feed" in s.ayuda_parametros for s in (normal, reversible))
     and valida(repost_en_feed=False) is True and valida(repost_en_feed="no") is not True)
posts = mezcla(8)
posts[1]["liked"] = posts[1]["reposted"] = True   # ya tenía las dos
posts[3]["liked"] = True                          # solo me gusta
t, f, e = correr_feed(posts, 5, repost=True)
caso("feed con repost: me gusta y repost a lo que falte de las 5 más recientes, una vez cada uno",
     e is None and t.tocados == ["p1", "p3", "p5"] and t.reposteados == ["p1", "p3", "p4", "p5"] and not t.mal
     and f["me gusta"] == 3 and f["reposts"] == 4 and "3 me gusta nuevos, 4 reposts nuevos, 1 ya lo tenían" in f["feed"],
     f"{e!r} {t.tocados} {t.reposteados} {t.mal} {f}")
posts = mezcla(6)
posts[1]["repost_dudoso"] = True
t, f, e = correr_feed(posts, 4, repost=True)
caso("feed con repost: icono de Repost dudoso → esa recibe su me gusta, el repost no se toca y se anota",
     e is None and t.tocados == ["p1", "p2", "p3", "p4"] and t.reposteados == ["p1", "p3", "p4"]
     and "no se veía entero" in f["notas"], f"{e!r} {t.tocados} {t.reposteados} {f}")
posts = mezcla(6)
for q in posts:
    q["repost_dudoso"] = True
t, f, e = correr_feed(posts, 5, repost=True)
caso("feed con repost: aunque ningún Repost se pueda leer, los me gusta se dan y el feed no se corta",
     e is None and t.tocados == [f"p{i}" for i in range(1, 6)] and t.reposteados == [], f"{e!r} {t.tocados} {f}")
t, f, e = correr_feed(mezcla(6), 4, repost=False)
caso("«repost en feed» desactivado: en el feed solo me gusta, como antes",
     e is None and t.tocados == ["p1", "p2", "p3", "p4"] and t.reposteados == [] and "reposts" not in f["feed"],
     f"{e!r} {t.reposteados} {f}")
t, f, e = correr_feed(mezcla(6), 4, repost=True, hacer_repost=False)
caso("«hacer repost» desactivado: ni en los reels ni en el feed", e is None and t.reposteados == []
     and t.tocados == ["p1", "p2", "p3", "p4"], f"{e!r} {t.reposteados}")
t, f, e = correr_feed(mezcla(5), 3, revertir=True, repost=True)
caso("feed reversible con repost: cada me gusta y cada repost de prueba se retira y se comprueba",
     e is None and t.tocados == ["p1", "p1", "p2", "p2", "p3", "p3"] and t.reposteados == ["p1", "p1", "p2", "p2", "p3", "p3"]
     and f["revertidos"] == 6 and not any(q["liked"] or q["reposted"] for q in t.posts), f"{e!r} {t.tocados} {t.reposteados} {f}")
capturados, recorrer_real = [], mod.recorrer_posts
mod.recorrer_posts = lambda tel, p, fila: capturados.append(p["hacer_repost"])
try:
    for en_feed in (True, False):
        mod.ronda_feed(None, params(seleccion_posts="Recorrer y elegir al azar", repost_en_feed=en_feed), fila_nueva())
finally:
    mod.recorrer_posts = recorrer_real
caso("«Recorrer y elegir al azar» también respeta «repost en feed»", capturados == [True, False], f"{capturados}")

# --- 4-12-2026: correcciones de la ronda completa (errores ronda completa.csv) ------------------------
# Punto 1: reel que no quedó en pausa.
t = FakeTel(); t.reel_pausado = True; ACTUAL["tel"] = t
es = mod.pausar_reel(t, fila_nueva(), mod.leer(t))
caso("reel ya en pausa: no se vuelve a tocar el video", mod.en_pausa(es) and t.toques == [], f"{t.toques}")

t = FakeTel(); ACTUAL["tel"] = t
t.al_tocar[PAUSA] = lambda tel: setattr(tel, "reel_pausado", True)
es = mod.pausar_reel(t, fila_nueva(), mod.leer(t))
caso("reel sin pausa: un toque más sobre el video y queda en pausa", mod.en_pausa(es) and t.toques == [PAUSA]
     and any("otra vez" in x for x in t.logs), f"{t.toques} {t.logs}")

t = FakeTel(); ACTUAL["tel"] = t
momentos = []
t.al_tocar[PAUSA] = lambda tel: momentos.append(reloj.t)
es, e = valor(lambda: mod.pausar_reel(t, fila_nueva(), mod.leer(t)))
caso("reel que nunca se pausa: dos toques como mucho, separados ≥ 1,5 s (nunca un doble toque) y sin error",
     e is None and not mod.en_pausa(es) and t.toques == [PAUSA, PAUSA] and momentos[1] - momentos[0] >= 1.5
     and not t.estado["like"], f"{e!r} {t.toques} {momentos}")

t = FakeTel(cuenta="otra.cuenta"); ACTUAL["tel"] = t
es = mod.pausar_reel(t, fila_nueva(), mod.leer(t))
caso("reel de otro autor: no se toca el video", t.toques == [], f"{t.toques}")

# Punto 2: «el estado cambió» cuando la acción ya estaba puesta.
t = FakeTel(); t.estado["like"] = True; ACTUAL["tel"] = t
caso("ya_activo_confirmado: dos lecturas ven el me gusta puesto → True",
     mod.ya_activo_confirmado(t, fila_nueva(), "like", "reel") is True and t.toques == [])
t = FakeTel(); ACTUAL["tel"] = t
caso("ya_activo_confirmado: el me gusta no está → False", mod.ya_activo_confirmado(t, fila_nueva(), "like", "reel") is False)
t = FakeTel(); ACTUAL["tel"] = t
secuencia = iter([True, False])
t.leer_estado = lambda accion: next(secuencia)
caso("ya_activo_confirmado: si una de las lecturas lo ve distinto → False (sigue siendo un bloqueo)",
     mod.ya_activo_confirmado(t, fila_nueva(), "like", "reel") is False)
t = FakeTel(cuenta="otra.cuenta"); t.estado["like"] = True; ACTUAL["tel"] = t
caso("ya_activo_confirmado: si no se reconoce el autor → False",
     mod.ya_activo_confirmado(t, fila_nueva(), "like", "reel") is False)

# Punto 4: Instagram sin sesión se salta al momento (también con el perfil recordado).
for textos in (["Join Instagram", "I already have a profile"], ["Continue", "Use another profile"],
               ["Continuar", "Usar otro perfil"], ["Log into another account"]):
    t = FakeTel(modo="sin_sesion"); t.extra["sin_sesion"] = [el(x, centro=(288, 600 + 80 * i)) for i, x in enumerate(textos)]
    ACTUAL["tel"] = t
    antes = reloj.t
    e = lanza(lambda: mod.esperar_inicio(t))
    caso(f"sin sesión ({textos[-1]}): NoReintentable al momento, sin tocar nada",
         isinstance(e, NoReintentable) and "sesión" in str(e) and t.toques == [] and reloj.t - antes < 3,
         f"{e!r} {t.toques} {reloj.t - antes}")
t = FakeTel(modo="inicio"); t.extra["inicio"] = [el(desc="Search", id="search_tab", centro=(170, 1240))]; ACTUAL["tel"] = t
caso("con sesión: esperar_inicio vuelve en cuanto ve la navegación", lanza(lambda: mod.esperar_inicio(t)) is None)
t = FakeTel(modo="cargando"); ACTUAL["tel"] = t
e = lanza(lambda: mod.esperar_inicio(t))
caso("pantalla vacía: sigue esperando y da NoEncontrado (reintentable)",
     isinstance(e, NoEncontrado) and not isinstance(e, NoReintentable), f"{e!r}")

# Punto 8b: una cuenta abierta en dos teléfonos hace la ronda una sola vez.
def run_falso(*series, ciclo=0):
    return types.SimpleNamespace(serials=list(series), estado={s: "corriendo" for s in series}, errores={},
                                 ciclo=ciclo, activa=True)


def tel_de(run, serie):
    return types.SimpleNamespace(_run=run, serie=serie)


run = run_falso("A", "B", "C")
caso("varios_telefonos: con 3 series sí; con 1 o sin run, no",
     mod.varios_telefonos(tel_de(run, "A")) and not mod.varios_telefonos(tel_de(run_falso("A"), "A"))
     and not mod.varios_telefonos(types.SimpleNamespace(serie="A")))
dueno_a = mod.otro_telefono_con_la_cuenta(tel_de(run, "A"), "andry")
dueno_b = mod.otro_telefono_con_la_cuenta(tel_de(run, "B"), "andry")
otra_c = mod.otro_telefono_con_la_cuenta(tel_de(run, "C"), "valeria")
otra_a = mod.otro_telefono_con_la_cuenta(tel_de(run, "A"), "andry")
caso("la primera que lee la cuenta la hace; la segunda ve quién la tiene; otra cuenta no choca",
     (dueno_a, dueno_b, otra_c, otra_a) == (None, "A", None, None), f"{(dueno_a, dueno_b, otra_c, otra_a)}")
caso("sin cuenta leída no se marca nada", mod.otro_telefono_con_la_cuenta(tel_de(run, "B"), None) is None
     and mod.otro_telefono_con_la_cuenta(tel_de(run, "B"), "") is None)
run.errores["A"] = "no apareció search_tab"; run.estado["A"] = "esperando reintento"
caso("si el dueño espera un reintento, la cuenta sigue siendo suya",
     mod.otro_telefono_con_la_cuenta(tel_de(run, "B"), "andry") == "A")
run.estado["A"] = "error: no apareció search_tab"
caso("si el dueño terminó con error, la hace el siguiente teléfono",
     mod.otro_telefono_con_la_cuenta(tel_de(run, "B"), "andry") is None
     and mod.otro_telefono_con_la_cuenta(tel_de(run, "C"), "andry") == "B")
run.ciclo = 1
caso("en la vuelta siguiente (ciclo nuevo) se empieza de cero",
     mod.otro_telefono_con_la_cuenta(tel_de(run, "C"), "andry") is None)
run.activa = False
run2 = run_falso("A", "B")
caso("una ronda nueva no hereda las cuentas de otra ya terminada",
     mod.otro_telefono_con_la_cuenta(tel_de(run2, "B"), "andry") is None
     and not any(v["run"] is run for v in mod._CUENTAS_RONDA.values()), f"{list(mod._CUENTAS_RONDA)}")


def tel_inicio(cuenta_abierta, run, serie):
    t = FakeTel(modo="inicio"); t.serie = serie; t._run = run
    t.extra["inicio"] = [el(desc="Search", id="search_tab", centro=(170, 1240)),
                         el(desc="Profile", id="profile_tab", centro=(518, 1240))]
    t.extra["perfil_propio"] = [el(cuenta_abierta, id="action_bar_title", centro=(234, 100), limites=(80, 80, 390, 120)),
                                el(desc="Search", id="search_tab", centro=(170, 1240))]
    t.al_tocar[(518, 1240)] = lambda tel: setattr(tel, "modo", "perfil_propio")
    return t


run3 = run_falso("A", "B")
mod.otro_telefono_con_la_cuenta(tel_de(run3, "A"), "andry")
t = tel_inicio("andry", run3, "B"); ACTUAL["tel"] = t
filas, e = valor(lambda: mod.ejecutar(t, params(cuentas="autor.x\notra.y", cuenta_propia="")))
caso("ejecutar: la cuenta ya la hace otro teléfono → filas correctas con la nota y sin ir a ninguna cuenta",
     e is None and [f["cuenta"] for f in filas] == ["autor.x", "otra.y"] and all(f["estado"] == "correcto"
     and "también está en A" in f["notas"] and f["me gusta"] == 0 for f in filas)
     and t.toques == ["cerrar app", "abrir app", (518, 1240)], f"{e!r} {filas} {t.toques}")
t = tel_inicio("andry", run_falso("B"), "B"); ACTUAL["tel"] = t
llamadas, ir_real = [], mod.ir_a_cuenta
mod.ir_a_cuenta = lambda tel, cuenta: (llamadas.append(cuenta), (_ for _ in ()).throw(NoEncontrado("parada de prueba")))
try:
    filas, e = valor(lambda: mod.ejecutar(t, params(cuentas="autor.x", cuenta_propia="")))
finally:
    mod.ir_a_cuenta = ir_real
caso("ejecutar con un solo teléfono: no lee la cuenta ni mira duplicados", (518, 1240) not in t.toques
     and llamadas == ["autor.x"], f"{e!r} {t.toques} {llamadas}")

# --- Resumen ----------------------------------------------------------------------------------------
fallos = 0
for nombre, ok, detalle in resultados:
    fallos += not ok
    mostrar = detalle and (not ok or "diferencia" in detalle)
    print(f"{'OK   ' if ok else 'FALLO'} {nombre}" + (f"  [{detalle}]" if mostrar else ""))
print(f"\n{len(resultados) - fallos}/{len(resultados)} comprobaciones correctas")
sys.exit(1 if fallos else 0)
