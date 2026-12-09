"""Motor de scripts: corre scripts de Python que manejan los teléfonos, sin Claude ni API.

Un script es un archivo .py en la carpeta scripts/ con:

    NOMBRE = "Mi script"
    DESCRIPCION = "Qué hace, en una línea."
    PARAMETROS = {"cuentas": "demo_ana\\ndemo_beto", "n": 3}   # valores por defecto, editables en la ventana

    def ejecutar(tel, p):
        tel.abrir_app("co.logincontrol.practica")
        ...
        return [{"cuenta": "demo_ana", "resultado": "ok"}]   # filas para la tabla de resultados (opcional)

`tel` es un Telefono (abajo): lee la pantalla con uiautomator, busca elementos por texto, descripción o id,
toca, escribe y espera. Cada acción es síncrona: cuando vuelve, la orden ya llegó al teléfono.
`p` trae los parámetros con el tipo del valor por defecto (número, texto, sí/no; texto de varias líneas
→ lista con una línea por elemento).
"""
import importlib.util
import copy
import math
import os
import re
import shlex
import subprocess
import threading
import time
from datetime import datetime

from .adb import KEYCODES, safe_name
from .script_store import RunHistory


class Detenido(Exception):
    """El usuario pulsó Detener."""


class NoEncontrado(Exception):
    """El elemento esperado no apareció en la pantalla a tiempo."""


class NoReintentable(Exception):
    """Requiere revisión; no debe repetirse automáticamente."""


class Elemento(dict):
    """Un elemento de la pantalla (lo que da uiautomator), con atajos de lectura."""

    texto = property(lambda self: self.get("texto", ""))
    descripcion = property(lambda self: self.get("descripcion", ""))
    id = property(lambda self: self.get("id", ""))
    centro = property(lambda self: tuple(self["centro"]))
    # Botones de alternar (me gusta, repost, pestañas, casillas): activo si está seleccionado o marcado.
    activo = property(lambda self: bool(self.get("seleccionado") or self.get("marcado")))

    def __repr__(self):
        nombre = self.texto or self.descripcion or self.id or self.get("clase", "")
        return f"<{nombre!r}{' activo' if self.activo else ''} en {self.centro}>"


def _coincide(valor, buscado, exacto):
    if buscado is None:
        return True
    if isinstance(buscado, re.Pattern):
        return bool(buscado.search(valor))
    return valor == buscado if exacto else buscado.lower() in valor.lower()


class Telefono:
    """Lo que un script puede hacer en un teléfono."""

    def __init__(self, ctrl, serial, cfg, run):
        self.ctrl = ctrl
        self.serie = serial
        self.nombre = ctrl.label(serial)
        self.cfg = cfg
        self._run = run
        self.acciones = 0

    # --- Control del script ---

    def log(self, texto):
        """Escribe una línea en el Registro, con el nombre del teléfono."""
        self.progreso(str(texto)[:140])
        self._run.emit("log", f"[{self.nombre}] {texto}")

    def revisar(self):
        """Lanza Detenido si el usuario pulsó Detener. Las demás funciones ya lo llaman solas."""
        if self._run.stop.is_set():
            raise Detenido()

    def progreso(self, paso):
        if hasattr(self._run, "progreso"):
            self._run.progreso(self.serie, str(paso), self.acciones)

    def pausa(self, segundos, hasta=None):
        """Espera `segundos` (o un número al azar entre segundos y hasta). Se corta con Detener."""
        if hasta is not None:
            import random
            segundos = random.uniform(segundos, hasta)
        fin = time.monotonic() + max(0.0, float(segundos))
        while True:
            self.revisar()
            falta = fin - time.monotonic()
            if falta <= 0:
                return segundos
            time.sleep(min(0.2, falta))

    # --- Leer la pantalla ---

    def elementos(self):
        """Todos los elementos visibles: texto, descripción, id, clase, centro, límites, estado."""
        self.revisar()
        self.progreso("Leyendo pantalla")
        return [Elemento(e) for e in self.ctrl.elements(self.serie)]

    def buscar_todos(self, texto=None, desc=None, id=None, clase=None, exacto=False, activo=None, tocable=None):
        """Elementos que cumplen todos los filtros dados. texto y desc aceptan texto o re.compile(...)."""
        out = []
        for e in self.elementos():
            if not (_coincide(e.texto, texto, exacto) and _coincide(e.descripcion, desc, exacto)
                    and _coincide(e.id, id, True) and _coincide(e.get("clase", ""), clase, True)):
                continue
            if activo is not None and e.activo != activo:
                continue
            if tocable is not None and bool(e.get("tocable")) != tocable:
                continue
            out.append(e)
        return out

    def buscar(self, **filtros):
        """El primer elemento que cumple los filtros, o None. Mismos filtros que buscar_todos."""
        encontrados = self.buscar_todos(**filtros)
        return encontrados[0] if encontrados else None

    def hay(self, **filtros):
        return self.buscar(**filtros) is not None

    def esperar(self, segundos=10, **filtros):
        """Espera a que aparezca un elemento y lo devuelve. Si no aparece, lanza NoEncontrado."""
        fin = time.monotonic() + segundos
        self.progreso("Esperando un elemento de pantalla")
        while True:
            try:
                e = self.buscar(**filtros)
            except RuntimeError:  # uiautomator falla durante animaciones: se reintenta
                e = None
            if e is not None:
                return e
            if time.monotonic() >= fin:
                raise NoEncontrado(f"no apareció {filtros} en {segundos} s")
            self.pausa(0.5)

    def esperar_que_desaparezca(self, segundos=10, **filtros):
        fin = time.monotonic() + segundos
        while self.hay(**filtros):
            if time.monotonic() >= fin:
                raise NoEncontrado(f"{filtros} sigue en pantalla tras {segundos} s")
            self.pausa(0.5)

    # --- Actuar ---

    def _shell(self, comando):
        self.revisar()
        self.acciones += 1
        paso = next((label for prefix, label in (
            ("monkey ", "Abriendo aplicación"), ("am force-stop ", "Cerrando aplicación"),
            ("input tap ", "Tocando un control"), ("input swipe ", "Deslizando pantalla"),
            ("input text ", "Escribiendo texto"), ("input keyevent ", "Pulsando una tecla")
        ) if comando.startswith(prefix)), "Ejecutando una acción")
        self.progreso(paso)
        # Si el teléfono se desconectó, fallar aquí con un motivo claro en vez de seguir a ciegas.
        enviar = getattr(self.ctrl.adb, "shell_checked", None) or self.ctrl.adb.shell
        return enviar(self.serie, comando)

    def tocar(self, objetivo, espera=0.6):
        """Toca un Elemento (en su centro) o un punto (x, y) en píxeles del teléfono."""
        x, y = objetivo.centro if isinstance(objetivo, dict) else objetivo
        self._shell(f"input tap {int(x)} {int(y)}")
        self.pausa(espera)

    def tocar_si(self, segundos=0, **filtros):
        """Toca el elemento si está (o si aparece dentro de `segundos`). Devuelve True si lo tocó."""
        try:
            e = self.esperar(segundos, **filtros) if segundos else self.buscar(**filtros)
        except NoEncontrado:
            e = None
        if e is None:
            return False
        self.tocar(e)
        return True

    def escribir(self, texto, espera=0.4):
        """Escribe en el campo que tiene el foco (tócalo antes)."""
        for comando in self.ctrl.adb.text_commands(self.serie, str(texto)):
            self._shell(comando)
        self.pausa(espera)

    def borrar_campo(self, letras=40):
        """Borra el texto del campo con el foco (mueve el cursor al final y borra hacia atrás)."""
        self._shell("input keyevent KEYCODE_MOVE_END")
        self._shell("input keyevent " + " ".join(["67"] * int(letras)))

    def tecla(self, nombre, espera=0.4):
        """Tecla de Android: atras, inicio, recientes, enter… (ver KEYCODES) o un KEYCODE_…"""
        codigo = KEYCODES.get(str(nombre).lower(), nombre)
        self._shell(f"input keyevent {codigo}")
        self.pausa(espera)

    def atras(self, espera=0.6):
        self.tecla("atras", espera)

    def deslizar(self, direccion="arriba", espera=0.8):
        """Desliza media pantalla: 'arriba' muestra lo de abajo (como bajar en una lista)."""
        w, h = self.ctrl.adb.screen_size(self.serie)
        cx, cy, d = w // 2, h // 2, h // 4
        puntos = {"arriba": (cx, cy + d, cx, cy - d), "abajo": (cx, cy - d, cx, cy + d),
                  "izquierda": (cx + w // 4, cy, cx - w // 4, cy), "derecha": (cx - w // 4, cy, cx + w // 4, cy)}
        x1, y1, x2, y2 = puntos[direccion]
        self._shell(f"input swipe {x1} {y1} {x2} {y2} 300")
        self.pausa(espera)

    def abrir_app(self, paquete, espera=1.5):
        self._shell(f"monkey -p {shlex.quote(paquete)} -c android.intent.category.LAUNCHER 1")
        self.pausa(espera)

    def cerrar_app(self, paquete, espera=0.5):
        self._shell(f"am force-stop {shlex.quote(paquete)}")
        self.pausa(espera)

    def captura(self, nombre="captura"):
        """Guarda una captura en la carpeta de capturas y devuelve la ruta."""
        self.revisar()
        carpeta = self.cfg["capture_dir"]
        os.makedirs(carpeta, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        ruta = os.path.join(carpeta, f"{safe_name(self.serie)}_{safe_name(nombre)}_{stamp}.png")
        with open(ruta, "wb") as f:
            f.write(self.ctrl.adb.screencap(self.serie))
        return ruta


# ---------- Cargar y correr scripts ----------

class Script:
    def __init__(self, ruta):
        self.ruta = ruta
        self.archivo = os.path.basename(ruta)
        spec = importlib.util.spec_from_file_location(f"script_{safe_name(self.archivo)}", ruta)
        self.modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.modulo)
        if not callable(getattr(self.modulo, "ejecutar", None)):
            raise ValueError(f"{self.archivo} no tiene la función ejecutar(tel, p)")
        self.nombre = getattr(self.modulo, "NOMBRE", self.archivo)
        self.descripcion = getattr(self.modulo, "DESCRIPCION", "")
        self.parametros = dict(getattr(self.modulo, "PARAMETROS", {}))
        self.paquete = getattr(self.modulo, "PAQUETE", "")
        self.opciones = dict(getattr(self.modulo, "OPCIONES", {}))
        self.ayuda_parametros = dict(getattr(self.modulo, "AYUDA_PARAMETROS", {}))
        # 3-12-2026 (auditoría 13), solo para la ventana: nombre legible de cada parámetro y secciones
        # [(título, [claves])]. Las claves y los valores que se guardan no cambian.
        # Si están mal escritas se ignoran: nunca impiden cargar ni ejecutar el script.
        try:
            self.etiquetas = {str(k): str(v) for k, v in dict(getattr(self.modulo, "ETIQUETAS", {})).items()}
        except (TypeError, ValueError):
            self.etiquetas = {}
        try:
            self.secciones = [(str(t), [str(c) for c in claves]) for t, claves in getattr(self.modulo, "SECCIONES", ())]
        except (TypeError, ValueError):
            self.secciones = []

    def validar(self, params):
        fn = getattr(self.modulo, "validar", None)
        if callable(fn):
            fn(params)


def listar(carpeta):
    """[(archivo, Script o texto del error)] de los .py de la carpeta (los que empiezan por _ no)."""
    if not os.path.isdir(carpeta):
        return []
    out = []
    for archivo in sorted(os.listdir(carpeta)):
        if archivo.endswith(".py") and not archivo.startswith("_"):
            try:
                out.append((archivo, Script(os.path.join(carpeta, archivo))))
            except Exception as e:  # un script roto no debe esconder los demás
                out.append((archivo, f"{type(e).__name__}: {e}"))
    return out


def convertir(valor, por_defecto):
    """Texto escrito en la ventana → el tipo del valor por defecto."""
    if isinstance(por_defecto, bool):
        return str(valor).strip().lower() in ("1", "si", "sí", "true", "x", "yes")
    if isinstance(por_defecto, int):
        return int(str(valor).strip())
    if isinstance(por_defecto, float):
        return float(str(valor).strip().replace(",", "."))
    if isinstance(por_defecto, (list, tuple)) or (isinstance(por_defecto, str) and "\n" in por_defecto):
        lineas = valor if isinstance(valor, (list, tuple)) else str(valor).splitlines()
        return [l.strip() for l in lineas if l.strip()]
    return str(valor)


def validar_ciclos(ciclos, pausa):
    if isinstance(ciclos, bool) or not re.fullmatch(r"\d+", str(ciclos)):
        raise ValueError("el número de ciclos debe ser entero")
    ciclos, pausa = int(ciclos), float(pausa)
    if not 0 <= ciclos <= 100000 or not math.isfinite(pausa) or pausa < 0:
        raise ValueError("revisa el número de ciclos y la pausa")
    if ciclos == 0 and pausa < 1:
        raise ValueError("el modo continuo necesita al menos 1 segundo entre ciclos")
    return ciclos, pausa


def validar_reintentos(cantidad, pausa):
    if isinstance(cantidad, bool) or not re.fullmatch(r"[0-2]", str(cantidad)):
        raise ValueError("los reintentos automáticos deben ser 0, 1 o 2")
    pausa = float(pausa)
    if not math.isfinite(pausa) or not 1 <= pausa <= 300:
        raise ValueError("la pausa de reintentos debe estar entre 1 y 300 segundos")
    return int(cantidad), pausa


def validar_tanda(tamano):
    """Teléfonos por tanda: 0 = sin tandas; N = de N en N (cada tanda a la vez, una detrás de otra)."""
    if isinstance(tamano, bool) or not re.fullmatch(r"\d+", str(tamano).strip()):
        raise ValueError("el tamaño de la tanda debe ser un número entero")
    tamano = int(str(tamano).strip())
    if tamano > 1000:
        raise ValueError("el tamaño de la tanda debe estar entre 1 y 1000 teléfonos")
    return tamano


def preflight(ctrl, serial, script):
    """Comprobaciones de lectura: conexión, pantalla, bloqueo y paquete declarado."""
    checks = []
    def add(nombre, ok, detalle):
        checks.append({"nombre": nombre, "ok": bool(ok), "detalle": detalle})
    if serial not in ctrl.ready():
        add("Conexión", False, "teléfono desconectado o no autorizado")
        return {"serie": serial, "ok": False, "checks": checks}
    add("Conexión", True, "ADB autorizado")
    try:
        power = ctrl.adb.shell(serial, "dumpsys power", timeout=15)
        awake = bool(re.search(r"mWakefulness\s*=\s*Awake|mInteractive\s*=\s*true|Display Power: state=ON", power, re.I))
        add("Pantalla", awake, "encendida" if awake else "enciende la pantalla del teléfono")
        policy = ctrl.adb.shell(serial, "dumpsys window policy", timeout=15)
        flags = re.findall(r"\b(?:showing|mShowingLockscreen|isStatusBarKeyguard|mKeyguardShowing)\s*[:=]\s*(true|false)\b", policy, re.I)
        unlocked = bool(flags) and not any(v.lower() == "true" for v in flags)
        add("Desbloqueo", unlocked, "desbloqueado" if unlocked else "desbloquea el teléfono o revisa su estado")
        package = getattr(script, "paquete", "")
        if package:
            if not re.fullmatch(r"[A-Za-z][\w]*(\.[A-Za-z][\w]*)+", package):
                raise ValueError("la rutina declara un paquete no válido")
            listing = ctrl.adb.shell(serial, f"pm list packages {package}", timeout=15)
            installed = f"package:{package}" in listing.splitlines()
            add("Aplicación", installed, package + (" instalada" if installed else " no está instalada"))
    except Exception as e:
        add("Lectura", False, str(e))
    return {"serie": serial, "ok": all(c["ok"] for c in checks), "checks": checks}


class Ejecucion:
    """Una corrida de un script en varios teléfonos, en un hilo aparte.

    on_event(tipo, dato): 'log' (texto), 'fila' (dict), 'estado' ((serie, texto)), 'fin' (resumen).
    En paralelo, cada teléfono va en su propio hilo; si no, uno detrás de otro.
    Con por_tanda=N (30-11-2026) van de N en N: cada tanda a la vez y la siguiente cuando termina la anterior.
    """

    def __init__(self, ctrl, cfg, script, serials, params, paralelo=False, on_event=None,
                 ciclos=1, pausa_ciclos=0, validar=True, historial=True, reintentos=0, pausa_reintentos=5,
                 por_tanda=0):
        self.ctrl, self.cfg, self.script = ctrl, cfg, script
        self.serials = list(serials)
        self.params = copy.deepcopy(params)
        script.validar(self.params)
        self.ciclos, self.pausa_ciclos = validar_ciclos(ciclos, pausa_ciclos)
        if not self.serials or len(set(self.serials)) != len(self.serials):
            raise ValueError("elige teléfonos sin duplicados")
        self.reintentos, self.pausa_reintentos = validar_reintentos(reintentos, pausa_reintentos)
        self.intentos = {s: 0 for s in self.serials}
        self.reintentables = {}
        self._ultimas_filas = {}
        self._params_actuales = {}
        self.validar = bool(validar)
        self.paralelo = paralelo
        self.por_tanda = validar_tanda(por_tanda)
        if self.por_tanda:
            self.paralelo = True  # dentro de cada tanda, los teléfonos van a la vez
        self.on_event = on_event or (lambda kind, data: None)
        self.stop = threading.Event()
        self.filas = []
        self.estado = {}
        self.lock = threading.Lock()
        self.thread = None
        self.ciclo = 0
        self.completados = {s: 0 for s in self.serials}
        self.errores = {}
        self.avances = {}
        self.resumen = ""
        self._history_warning = False
        self.historial = None
        if historial:
            self.historial = RunHistory(cfg["script_history_dir"], {
                "script": script.archivo, "nombre": script.nombre, "series": self.serials,
                "params": self.params, "options": {"parallel": self.paralelo, "batch": self.por_tanda,
                "cycles": self.ciclos,
                "pause": self.pausa_ciclos, "preflight": self.validar,
                "retries": self.reintentos, "retry_pause": self.pausa_reintentos}})

    @property
    def fallidos(self):
        with self.lock:
            return list(self.errores)

    def emit(self, kind, data):
        if self.historial:
            try:
                self.historial.record(kind, data)
            except OSError as e:
                if not self._history_warning:
                    self._history_warning = True
                    self.on_event("log", f"No se pudo escribir parte del historial: {e}")
        self.on_event(kind, data)

    def progreso(self, serial, paso, acciones=0):
        data = {"serie": serial, "paso": paso, "ciclo": self.ciclo,
                "acciones": acciones, "completados": self.completados.get(serial, 0),
                "intento": self.intentos.get(serial, 0)}
        with self.lock:
            self.avances[serial] = data
        self.emit("progreso", data)

    def start(self):
        self.thread = threading.Thread(target=self._todo, daemon=True)
        self.thread.start()
        return self

    def detener(self):
        self.stop.set()

    @property
    def activa(self):
        return self.thread is not None and self.thread.is_alive()

    def _todo(self):
        inicio = time.monotonic()
        modo = (f", de {self.por_tanda} en {self.por_tanda} (cada tanda a la vez)" if self.por_tanda else
                " a la vez" if self.paralelo else ", uno a la vez")
        self.emit("log", f"Script «{self.script.nombre}» en {len(self.serials)} teléfono(s){modo}.")
        eligible = list(self.serials)
        try:
            while eligible and not self.stop.is_set() and (self.ciclos == 0 or self.ciclo < self.ciclos):
                self.ciclo += 1
                self.emit("ciclo", {"actual": self.ciclo, "total": self.ciclos, "pausa": False})
                self._params_actuales = {s: copy.deepcopy(self.params) for s in eligible}
                self._ultimas_filas = {s: [] for s in eligible}
                try:
                    self.ctrl.refresh()
                except Exception as error:
                    for serial in eligible:
                        self.errores[serial] = f"no se pudo actualizar la conexión: {error}"
                        self.reintentables[serial] = True
                        self.intentos[serial] = 0
                        self._estado(serial, f"error: {self.errores[serial]}")
                else:
                    self._grupo(eligible, 0)
                self._reintentar(eligible)
                eligible = [s for s in eligible if s not in self.errores]
                self._save_history()
                if eligible and not self.stop.is_set() and (self.ciclos == 0 or self.ciclo < self.ciclos):
                    self.emit("ciclo", {"actual": self.ciclo, "total": self.ciclos, "pausa": True, "segundos": self.pausa_ciclos})
                    if self.stop.wait(self.pausa_ciclos):
                        break
        except Exception as e:
            for serial in eligible:
                self.errores[serial] = str(e)
                self._estado(serial, f"error: {e}")
        finally:
            result = "detenida" if self.stop.is_set() else ("con errores" if self.errores else "terminada")
            self.resumen = (f"{self.script.nombre}: {result} · ciclo {self.ciclo}"
                            f" · {len(self.errores)} teléfono(s) con error · {time.monotonic()-inicio:.0f} s")
            self._save_history(estado=result, fin=datetime.now().astimezone().isoformat(timespec="seconds"), resumen=self.resumen)
            self.emit("log", self.resumen)
            self.emit("fin", self.resumen)

    def _save_history(self, **fields):
        if self.historial:
            try:
                self.historial.save(ciclo=self.ciclo, telefonos=self.estado, completados=self.completados,
                                    fallidos=self.fallidos, errores=self.errores, intentos=self.intentos, **fields)
            except OSError as e:
                self.on_event("log", f"No se pudo actualizar el historial: {e}")

    def _estado(self, serial, texto):
        with self.lock:
            self.estado[serial] = texto
        self.emit("estado", (serial, texto))

    def _grupo(self, serials, intento):
        if self.por_tanda:
            self._por_tandas(list(serials), intento)
        elif self.paralelo:
            hilos = [threading.Thread(target=self._uno, args=(s, intento), daemon=True) for s in serials]
            for hilo in hilos:
                hilo.start()
            for hilo in hilos:
                hilo.join()
        else:
            for serial in serials:
                if self.stop.is_set():
                    self._estado(serial, "detenido")
                else:
                    self._uno(serial, intento)

    def _por_tandas(self, serials, intento):
        """De N en N: los N de cada tanda a la vez; la siguiente tanda empieza cuando terminan todos."""
        n = self.por_tanda
        tandas = [serials[i:i+n] for i in range(0, len(serials), n)]
        for numero, tanda in enumerate(tandas[1:], 2):
            for serial in tanda:
                self._estado(serial, f"esperando tanda {numero}")
        for numero, tanda in enumerate(tandas, 1):
            if self.stop.is_set():
                for serial in tanda:
                    self._estado(serial, "detenido")
                continue
            if len(tandas) > 1:
                self.emit("log", f"Tanda {numero}/{len(tandas)}: {len(tanda)} teléfono(s) a la vez")
            hilos = [threading.Thread(target=self._uno, args=(s, intento), daemon=True) for s in tanda]
            for hilo in hilos:
                hilo.start()
            for hilo in hilos:
                hilo.join()

    def _reintentar(self, serials):
        for intento in range(1, self.reintentos+1):
            if self.stop.is_set():
                return
            pendientes = [s for s in serials if s in self.errores and self.reintentables.get(s, False)]
            elegidos = []
            for serial in pendientes:
                try:
                    params = copy.deepcopy(self._params_actuales[serial])
                    preparar = getattr(self.script.modulo, "parametros_reintento", None)
                    if callable(preparar):
                        params = preparar(params, copy.deepcopy(self._ultimas_filas.get(serial, [])))
                    if params is None:
                        self.reintentables[serial] = False
                        self.emit("log", f"[{self.ctrl.label(serial)}] no hay pasos que puedan reintentarse automáticamente")
                        continue
                    if not isinstance(params, dict):
                        raise ValueError("parametros_reintento debe devolver opciones o None")
                    self.script.validar(params)
                    self._params_actuales[serial] = copy.deepcopy(params)
                    elegidos.append(serial)
                    self._estado(serial, "esperando reintento")
                    self.progreso(serial, f"Reintento {intento}/{self.reintentos} en {self.pausa_reintentos:g} s")
                except Exception as error:
                    self.reintentables[serial] = False
                    self.emit("log", f"[{self.ctrl.label(serial)}] no se preparó el reintento: {error}")
            if not elegidos:
                return
            self._save_history()
            if self.stop.wait(self.pausa_reintentos):
                for serial in elegidos:
                    self._estado(serial, "detenido")
                return
            try:
                self.ctrl.refresh()
            except Exception as error:
                for serial in elegidos:
                    self.errores[serial] = f"no se pudo actualizar la conexión: {error}"
                    self._estado(serial, f"error: {self.errores[serial]}")
                self._save_history()
                continue
            self.emit("log", f"Reintento automático {intento}/{self.reintentos} en {len(elegidos)} teléfono(s) fallidos")
            self._grupo(elegidos, intento)
            self._save_history()

    def _uno(self, serial, intento=0):
        tel = Telefono(self.ctrl, serial, self.cfg, self)
        self.intentos[serial] = intento+1
        self._ultimas_filas[serial] = []
        self.reintentables[serial] = False
        self._estado(serial, "corriendo")
        try:
            self.progreso(serial, "Validando teléfono")
            if self.validar:
                result = preflight(self.ctrl, serial, self.script)
                self.emit("validacion", result)
                if not result["ok"]:
                    raise RuntimeError("; ".join(c["detalle"] for c in result["checks"] if not c["ok"]))
            elif serial not in self.ctrl.ready():
                raise RuntimeError("teléfono desconectado o no autorizado")
            tel.revisar()
            params = self._params_actuales.get(serial, self.params)
            filas = self.script.modulo.ejecutar(tel, copy.deepcopy(params)) or []
            report_errors, bloqueado = [], False
            for fila in filas:
                self._ultimas_filas[serial].append(copy.deepcopy(fila))
                fila = {**fila, "teléfono": tel.nombre, "serie": serial, "ciclo": self.ciclo, "intento": intento+1}
                with self.lock:
                    self.filas.append(fila)
                    if len(self.filas) > 2000:
                        del self.filas[:-2000]
                self.emit("fila", fila)
                estado = str(fila.get("estado", "")).lower()
                if estado in ("error", "fallo", "bloqueado"):
                    detalle = str(fila.get("notas") or estado)
                    report_errors.append(detalle)
                    bloqueado |= estado == "bloqueado" or "reversión pendiente" in detalle.lower()
            if report_errors:
                raise (NoReintentable if bloqueado else RuntimeError)("; ".join(report_errors))
            with self.lock:
                self.completados[serial] += 1
                self.errores.pop(serial, None)
            self.progreso(serial, "Ciclo completado", tel.acciones)
            self._estado(serial, "terminado")
        except Detenido:
            tel.log("detenido por el usuario")
            self._estado(serial, "detenido")
        except Exception as e:
            tel.log(f"error: {type(e).__name__}: {e}")
            with self.lock:
                self.errores[serial] = str(e)
                self.reintentables[serial] = (not isinstance(e, NoReintentable) and
                    isinstance(e, (NoEncontrado, RuntimeError, OSError, TimeoutError, subprocess.TimeoutExpired)))
            self._estado(serial, f"error: {e}")
            if self.cfg.get("script_captura_error", True) and serial in self.ctrl.ready():
                try:
                    tel.log(f"captura del error: {tel.captura('error')}")
                except Exception:
                    pass
