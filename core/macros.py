"""Grabar y reproducir acciones ("Registro de acción").

Una macro es la lista de pasos que hiciste en las pantallas: tocar, mantener, deslizar,
tecla, texto y abrir app. Las posiciones se guardan como fracción de la pantalla (0 a 1),
así la misma macro sirve en teléfonos con otra resolución. Cada paso lleva la espera que
hubo antes de él, para repetir el mismo ritmo.
"""
import json
import os
import re
import threading
import time
from datetime import datetime

from .verify import VerifiedRun

FORMAT_VERSION = 1
MAX_WAIT = 300  # segundos: una pausa más larga al grabar se guarda con este máximo
FIRST_WAIT_MAX = 2  # la primera espera es lo que tardaste en empezar; no hace falta repetirla entera
STEP_TYPES = ("tocar", "mantener", "deslizar", "tecla", "texto", "app")
TARGET_FIELDS = ("id", "texto", "descripcion", "clase")


def _file_name(name):
    return re.sub(r'[\\/:*?"<>|]+', "_", name).strip(" .") or "macro"


def _unit(value, size):
    return round(min(max(value / max(size - 1, 1), 0.0), 1.0), 5)


def _pixels(unit, size):
    return round(unit * (size - 1))


def duration(macro):
    """Segundos que tarda una pasada a velocidad 1×."""
    total = 0.0
    for step in macro["pasos"]:
        total += step.get("espera", 0) + step.get("ms", 0) / 1000
    return total


class Recorder:
    """Junta los gestos de la ventana mientras se graba. Lo llama el hilo de la interfaz."""

    def __init__(self):
        self.lock = threading.Lock()
        self.steps = None
        self.last = 0.0

    @property
    def active(self):
        return self.steps is not None

    def start(self):
        with self.lock:
            self.steps = []
            self.last = time.time()

    def discard(self):
        with self.lock:
            self.steps = None

    def stop(self):
        """Termina la grabación y devuelve los pasos (lista vacía si no hubo ninguno)."""
        with self.lock:
            steps, self.steps = self.steps or [], None
        return steps

    def count(self):
        with self.lock:
            return len(self.steps or [])

    def _add(self, step, started_at, ended_at):
        with self.lock:
            if self.steps is None:
                return
            wait = max(0.0, started_at - self.last)
            wait = min(wait, FIRST_WAIT_MAX if not self.steps else MAX_WAIT)
            step["espera"] = round(wait, 2)
            self.steps.append(step)
            self.last = ended_at

    def gesture(self, size, start, end, held, moved):
        """Mismo gesto que App.gesture: puntos en píxeles del teléfono tocado; size = (ancho, alto) actual.
        Devuelve el paso, para que el modo verificado le añada el botón tocado ("objetivo")."""
        w, h = size
        now = time.time()
        x1, y1 = _unit(start[0], w), _unit(start[1], h)
        base = {"horizontal": w > h}
        if not moved:
            if held >= 0.5:
                step = {"tipo": "mantener", "x": x1, "y": y1, "ms": int(held * 1000), **base}
            else:
                step = {"tipo": "tocar", "x": x1, "y": y1, **base}
        else:
            step = {"tipo": "deslizar", "x1": x1, "y1": y1, "x2": _unit(end[0], w), "y2": _unit(end[1], h),
                    "ms": max(80, min(3000, int(held * 1000))), **base}
        self._add(step, now - held, now)
        return step

    def key(self, key):
        now = time.time()
        self._add({"tipo": "tecla", "tecla": key}, now, now)

    def text(self, text):
        now = time.time()
        self._add({"tipo": "texto", "texto": text}, now, now)

    def app(self, package):
        now = time.time()
        self._add({"tipo": "app", "paquete": package}, now, now)


class MacroStore:
    """Macros guardadas como JSON en una carpeta (por defecto macros/ junto a app.py)."""

    def __init__(self, folder):
        self.folder = folder

    def path(self, name):
        return os.path.join(self.folder, _file_name(name) + ".json")

    def names(self):
        if not os.path.isdir(self.folder):
            return []
        return sorted(f[:-5] for f in os.listdir(self.folder) if f.lower().endswith(".json"))

    def exists(self, name):
        return os.path.isfile(self.path(name))

    def load(self, name):
        with open(self.path(name), encoding="utf-8") as f:
            macro = json.load(f)
        validate(macro)
        return macro

    def save(self, name, steps, final=None):
        """final: huella de la pantalla al terminar de grabar en modo verificado (o None)."""
        os.makedirs(self.folder, exist_ok=True)
        macro = {"version": FORMAT_VERSION, "nombre": name, "creada": f"{datetime.now():%Y-%m-%d %H:%M}",
                 "pasos": steps}
        if final:
            macro["final"] = list(final)
        validate(macro)
        tmp = self.path(name) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(macro, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path(name))
        return macro

    def rename(self, old, new):
        macro = self.load(old)
        macro["nombre"] = new
        self.save(new, macro["pasos"], macro.get("final"))
        if _file_name(old) != _file_name(new):
            os.remove(self.path(old))

    def delete(self, name):
        os.remove(self.path(name))


def validate(macro):
    """Revisa una macro antes de usarla: también puede venir de un JSON editado a mano."""
    steps = macro.get("pasos")
    if not isinstance(steps, list):
        raise ValueError("la macro no tiene lista de pasos")
    for i, step in enumerate(steps, 1):
        kind = step.get("tipo")
        if kind not in STEP_TYPES:
            raise ValueError(f"paso {i}: tipo desconocido {kind!r}")
        coords = {"tocar": ("x", "y"), "mantener": ("x", "y"), "deslizar": ("x1", "y1", "x2", "y2")}.get(kind, ())
        for key in coords:
            value = step.get(key)
            if not isinstance(value, (int, float)) or not 0 <= value <= 1:
                raise ValueError(f"paso {i}: '{key}' debe ser una fracción entre 0 y 1")
        if kind == "tecla" and not str(step.get("tecla", "")).strip():
            raise ValueError(f"paso {i}: falta la tecla")
        if kind == "texto" and not isinstance(step.get("texto"), str):
            raise ValueError(f"paso {i}: falta el texto")
        if kind == "app" and not re.fullmatch(r"[A-Za-z][\w]*(\.[A-Za-z][\w]*)+", str(step.get("paquete", ""))):
            raise ValueError(f"paso {i}: paquete no válido")
        if not isinstance(step.get("espera", 0), (int, float)) or step.get("espera", 0) < 0:
            raise ValueError(f"paso {i}: espera no válida")
        target = step.get("objetivo")
        if target is not None and not (isinstance(target, dict) and
                                       all(isinstance(target.get(k, ""), str) for k in TARGET_FIELDS)):
            raise ValueError(f"paso {i}: 'objetivo' no válido")
    final = macro.get("final")
    if final is not None and not (isinstance(final, list) and all(isinstance(s, str) for s in final)):
        raise ValueError("'final' debe ser una lista de textos")


def verified(macro):
    """¿Se grabó en modo verificado? (algún paso con botón o huella de la pantalla final)"""
    return bool(macro.get("final")) or any(s.get("objetivo") for s in macro["pasos"])


class Player:
    """Reproduce una macro en varios teléfonos a la vez, paso por paso."""

    def __init__(self, ctrl, on_event=lambda text: None):
        self.ctrl = ctrl
        self.on_event = on_event
        self.verified = False  # modo verificado (interruptor de la pestaña Macros)
        self.runs = {}  # id -> threading.Event para detener
        self.lock = threading.Lock()
        self._next = 0
        # Auditoría 19 (core/ocupacion.py): la ventana la pone; una macro no usa los teléfonos de otra rutina.
        self.ocupacion = None

    def running(self):
        with self.lock:
            return len(self.runs)

    def stop_all(self):
        with self.lock:
            for stop in self.runs.values():
                stop.set()

    def start(self, macro, serials, repeats=1, pause=0.0, speed=1.0, label=""):
        """Arranca en un hilo y devuelve el Event que la detiene. Con teléfonos ocupados por otra rutina, macro o
        tarea, se hace en los demás y se avisa; si no queda ninguno, RuntimeError (auditoría 19)."""
        stop = threading.Event()
        name = label or macro.get('nombre', 'macro')
        if self.ocupacion is not None:
            from .ocupacion import macro as texto_macro, nota
            serials, ocupados = self.ocupacion.tomar(stop, texto_macro(name), list(serials))
            if ocupados:
                texto = nota(ocupados, self.ctrl.display_name)
                if not serials:
                    raise RuntimeError(f"todos los teléfonos están ocupados: {texto}")
                self.on_event(f"Aviso: la macro {name} no usa {texto}.")
        with self.lock:
            self._next += 1
            run_id = self._next
            self.runs[run_id] = stop

        def run():
            try:
                self.play(macro, serials, repeats, pause, speed, stop, label)
            except Exception as e:
                self.on_event(f"{name}: error: {e}")
            finally:
                with self.lock:
                    self.runs.pop(run_id, None)
                if self.ocupacion is not None:
                    self.ocupacion.soltar(stop)
        threading.Thread(target=run, daemon=True).start()
        return stop

    def play(self, macro, serials, repeats=1, pause=0.0, speed=1.0, stop=None, label=""):
        validate(macro)
        stop = stop or threading.Event()
        name = label or macro.get("nombre", "macro")
        speed = min(max(float(speed), 0.25), 8.0)
        repeats = max(1, int(repeats))
        serials = list(serials)
        if not serials:
            raise RuntimeError("no hay teléfonos para reproducir")
        if self.verified:
            if verified(macro):
                return VerifiedRun(self.ctrl, macro, self._do, self.on_event, stop, repeats, pause, speed,
                                   name).run(serials)
            self.on_event(f"  {name}: se grabó sin modo verificado; se reproduce a ciegas, como siempre")
        self.on_event(f"▶ {name}: {len(macro['pasos'])} pasos × {repeats} en {len(serials)} teléfono(s)")
        for n in range(1, repeats + 1):
            for i, step in enumerate(macro["pasos"], 1):
                if stop.wait(step.get("espera", 0) / speed):
                    self.on_event(f"■ {name}: detenida en la pasada {n}, paso {i}")
                    return False
                errors = self.ctrl.each(serials, lambda s, st=step: self._do(s, st))
                for serial, result in errors.items():
                    if isinstance(result, str) and result.startswith("error:"):
                        self.on_event(f"  {self.ctrl.label(serial)} paso {i} ({step['tipo']}): {result}")
                if step.get("ms") and stop.wait(step["ms"] / 1000):  # el gesto dura eso en el teléfono
                    self.on_event(f"■ {name}: detenida en la pasada {n}, paso {i}")
                    return False
            if n < repeats:
                self.on_event(f"  {name}: pasada {n} de {repeats} terminada")
                if stop.wait(max(0.0, float(pause))):
                    self.on_event(f"■ {name}: detenida entre pasadas")
                    return False
        self.on_event(f"✔ {name}: terminada")
        return True

    def _size(self, serial, horizontal):
        w, h = self.ctrl.adb.screen_size(serial)  # siempre en vertical
        return (h, w) if horizontal else (w, h)

    def _do(self, serial, step):
        kind = step["tipo"]
        adb = self.ctrl.adb
        if kind in ("tocar", "mantener"):
            w, h = self._size(serial, step.get("horizontal", False))
            x, y = _pixels(step["x"], w), _pixels(step["y"], h)
            if kind == "tocar":
                adb.input(serial, f"tap {x} {y}")
            else:
                adb.input(serial, f"swipe {x} {y} {x} {y} {int(step.get('ms', 800))}")
        elif kind == "deslizar":
            w, h = self._size(serial, step.get("horizontal", False))
            adb.input(serial, f"swipe {_pixels(step['x1'], w)} {_pixels(step['y1'], h)} "
                              f"{_pixels(step['x2'], w)} {_pixels(step['y2'], h)} {int(step.get('ms', 300))}")
        elif kind == "tecla":
            self.ctrl.key([serial], step["tecla"])
        elif kind == "texto":
            adb.type_text(serial, step["texto"])
        elif kind == "app":
            self.ctrl.open_app([serial], step["paquete"])
        return "ok"
