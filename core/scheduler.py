"""Tareas programadas: reproducir una macro a una hora, ciertos días y N veces.

La lista se guarda en tareas.json junto a app.py. Una tarea solo corre si la ventana
está abierta a esa hora (con un margen de TOLERANCE_MINUTES); si el PC estaba apagado,
se salta ese día en vez de correr tarde.
"""
import json
import os
import re
import threading
import uuid
from datetime import datetime, timedelta

DAY_NAMES = ("L", "M", "X", "J", "V", "S", "D")  # lunes = 0, como datetime.weekday()
TOLERANCE_MINUTES = 10
CHECK_SECONDS = 15


def parse_time(text):
    m = re.fullmatch(r"\s*(\d{1,2})[:.](\d{2})\s*", str(text))
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        raise ValueError("la hora va como HH:MM, por ejemplo 09:30")
    return int(m.group(1)), int(m.group(2))


def days_text(days):
    if not days or len(days) == 7:
        return "todos"
    return " ".join(DAY_NAMES[d] for d in sorted(days))


def new_task(**fields):
    task = {
        "id": uuid.uuid4().hex[:8],
        "nombre": "",
        "macro": "",
        "hora": "09:00",
        "dias": [],  # vacío = todos los días
        "repeticiones": 1,
        "pausa": 5,  # segundos entre repeticiones
        "velocidad": 1.0,
        "series": [],  # vacío = todos los teléfonos conectados a esa hora
        "activa": True,
        "ultima": "",  # fecha y hora de la última ejecución programada
        "resultado": "",
    }
    task.update(fields)
    check(task)
    return task


def check(task):
    parse_time(task["hora"])
    if not task["macro"]:
        raise ValueError("elige una macro")
    if any(d not in range(7) for d in task["dias"]):
        raise ValueError("días no válidos")
    if int(task["repeticiones"]) < 1:
        raise ValueError("las repeticiones empiezan en 1")
    if float(task["pausa"]) < 0:
        raise ValueError("la pausa no puede ser negativa")


def due(task, now):
    """¿Toca correr la tarea ahora? Una vez por día, dentro del margen tras la hora fijada."""
    if not task.get("activa"):
        return False
    if task["dias"] and now.weekday() not in task["dias"]:
        return False
    hour, minute = parse_time(task["hora"])
    at = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if not at <= now < at + timedelta(minutes=TOLERANCE_MINUTES):
        return False
    return not str(task.get("ultima", "")).startswith(f"{now:%Y-%m-%d}")


def next_run(task, now):
    """Próxima fecha en que correría (para mostrarla en la lista), o None si está pausada."""
    if not task.get("activa"):
        return None
    hour, minute = parse_time(task["hora"])
    for offset in range(8):
        day = now + timedelta(days=offset)
        at = day.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if task["dias"] and at.weekday() not in task["dias"]:
            continue
        if at + timedelta(minutes=TOLERANCE_MINUTES) <= now:
            continue
        if offset == 0 and str(task.get("ultima", "")).startswith(f"{now:%Y-%m-%d}"):
            continue
        return at
    return None


def _valida(task):
    try:
        new_task(**task)
        return True
    except (ValueError, TypeError, KeyError):
        return False


class TaskStore:
    def __init__(self, path, archivo=None):
        """archivo: core.programacion.Archivo (auditoría 25): las tareas se guardan en su sección «tareas» de
        programacion.json. Sin él, en `path` como antes (lo usan las pruebas)."""
        self.path = path
        self.archivo = archivo
        self.lock = threading.Lock()
        self.tasks = []
        self.danadas = []
        self.problem = ""  # aviso para la ventana si el archivo estaba dañado
        self.load()

    def load(self):
        with self.lock:
            self.tasks = []
            if self.archivo is not None:
                # Una tarea dañada no tumba las demás: se avisa, no se usa y se conserva tal cual en el archivo.
                crudas = self.archivo.leer("tareas")
                self.tasks = [new_task(**t) for t in crudas if _valida(t)]
                self.danadas = [t for t in crudas if not _valida(t)]
                if self.danadas:
                    self.problem = f"{len(self.danadas)} tarea(s) dañada(s) en {os.path.basename(self.archivo.path)}"
                return
            if not os.path.isfile(self.path):
                return
            try:
                with open(self.path, encoding="utf-8") as f:
                    self.tasks = [new_task(**t) for t in json.load(f)]
            except (OSError, ValueError, TypeError, KeyError) as e:
                # Se aparta el archivo en vez de pisarlo con la próxima tarea que se guarde.
                backup = self.path + f".dañado-{datetime.now():%Y%m%d%H%M%S}"
                try:
                    os.replace(self.path, backup)
                except OSError:
                    backup = ""
                self.problem = f"{e}" + (f" (copia en {backup})" if backup else "")

    def save(self):
        with self.lock:
            if self.archivo is not None:
                self.archivo.escribir("tareas", self.tasks + self.danadas)
                return
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.tasks, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)

    def all(self):
        with self.lock:
            return [dict(t) for t in self.tasks]

    def get(self, task_id):
        with self.lock:
            return next((dict(t) for t in self.tasks if t["id"] == task_id), None)

    def put(self, task):
        check(task)
        with self.lock:
            for i, t in enumerate(self.tasks):
                if t["id"] == task["id"]:
                    self.tasks[i] = dict(task)
                    break
            else:
                self.tasks.append(dict(task))
        self.save()

    def update(self, task_id, **fields):
        with self.lock:
            for t in self.tasks:
                if t["id"] == task_id:
                    t.update(fields)
        self.save()

    def delete(self, task_id):
        with self.lock:
            self.tasks = [t for t in self.tasks if t["id"] != task_id]
        self.save()


class Scheduler:
    """Hilo que revisa la lista cada CHECK_SECONDS y lanza las tareas que tocan."""

    def __init__(self, store, macros, player, ready, on_event=lambda text: None, on_change=lambda: None):
        self.store = store
        self.macros = macros
        self.player = player
        self.ready = ready  # función que devuelve las series conectadas
        self.on_event = on_event
        self.on_change = on_change
        self.running = {}  # id de tarea -> Event de la ejecución en curso
        self.stop_event = threading.Event()
        self.ocupacion = None  # auditoría 19 (core/ocupacion.py): la ventana la pone

    def start(self):
        threading.Thread(target=self.loop, daemon=True).start()

    def stop(self):
        self.stop_event.set()

    def loop(self):
        while not self.stop_event.wait(CHECK_SECONDS):
            now = datetime.now()
            for task in self.store.all():
                try:
                    if due(task, now):
                        self.store.update(task["id"], ultima=f"{now:%Y-%m-%d %H:%M}")
                        self.run(task, scheduled=True)
                except Exception as e:
                    self.on_event(f"Tarea {task.get('nombre') or task['id']}: {e}")

    def run(self, task, scheduled=False):
        """Ejecuta una tarea ya (botón 'Ejecutar ahora' o por la hora)."""
        name = task["nombre"] or task["macro"]
        if task["id"] in self.running:
            self.on_event(f"Tarea {name}: sigue corriendo la ejecución anterior; se salta esta")
            return
        ready = set(self.ready())
        wanted = task["series"] or sorted(ready)
        serials = [s for s in wanted if s in ready]
        missing = [s for s in wanted if s not in ready]
        if missing:
            self.on_event(f"Tarea {name}: sin conexión {', '.join(missing)}")
        if not serials:
            self._finish(task["id"], "sin teléfonos conectados")
            return
        try:
            macro = self.macros.load(task["macro"])
        except (OSError, ValueError) as e:
            self.on_event(f"Tarea {name}: no se pudo abrir la macro '{task['macro']}': {e}")
            self._finish(task["id"], "error: macro no encontrada o dañada")
            return
        stop = threading.Event()
        if self.ocupacion is not None:
            # Auditoría 19: no usa los teléfonos que maneja otra rutina, macro o tarea.
            from .ocupacion import nota, tarea
            serials, ocupados = self.ocupacion.tomar(stop, tarea(name), serials)
            if ocupados:
                texto = nota(ocupados)
                if not serials:
                    self.on_event(f"Aviso: tarea {name}: no se hizo, todos sus teléfonos están ocupados: {texto}")
                    self._finish(task["id"], f"{datetime.now():%d/%m %H:%M} no se hizo: teléfonos ocupados")
                    return
                self.on_event(f"Aviso: tarea {name}: no usa {texto}")
        self.store.update(task["id"], resultado="corriendo…")
        self.on_change()
        self.running[task["id"]] = stop

        def work():
            result = "error"
            try:
                ok = self.player.play(macro, serials, task["repeticiones"], task["pausa"], task["velocidad"],
                                      stop, label=f"Tarea {name}")
                result = "terminada" if ok else "detenida"
            except Exception as e:
                result = f"error: {e}"
                self.on_event(f"Tarea {name}: {result}")
            finally:
                self.running.pop(task["id"], None)
                if self.ocupacion is not None:
                    self.ocupacion.soltar(stop)
                self._finish(task["id"], f"{datetime.now():%d/%m %H:%M} {result} ({len(serials)} tel.)")
        threading.Thread(target=work, daemon=True).start()
        if not scheduled:
            self.on_event(f"Tarea {name}: ejecutando ahora")

    def stop_task(self, task_id):
        stop = self.running.get(task_id)
        if stop:
            stop.set()

    def stop_all(self):
        for stop in list(self.running.values()):
            stop.set()

    def _finish(self, task_id, result):
        self.store.update(task_id, resultado=result)
        self.on_change()
