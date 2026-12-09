"""Programación en un solo archivo (3-12-2026, auditoría 25), sin widgets.

`programacion.json` = {"tareas": [...], "horarios": [...]}:
- «tareas»: las tareas programadas de Macros (antes en `tareas.json`);
- «horarios»: los Horarios de Scripts (antes la clave «schedules» de `scripts_config.json`).

Cada lista conserva su formato de siempre; solo cambia el archivo. La primera vez se migra solo: `tareas.json` pasa
a `tareas.json.migrado-<fecha>` y `scripts_config.json` se queda con sus configuraciones guardadas (presets), con
una copia previa en `scripts_config.json.migrado-<fecha>`. TaskStore (core/scheduler.py) y ScriptStore
(core/script_store.py) leen y escriben aquí su lista.
"""
import copy
import json
import os
import threading
from datetime import datetime

SECCIONES = ("tareas", "horarios")
DIAS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")  # en español, sin depender del idioma de Windows


def _guardar(path, data):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _apartar(path, sufijo):
    destino = f"{path}.{sufijo}-{datetime.now():%Y%m%d%H%M%S}"
    os.replace(path, destino)
    return destino


def filas(tareas, horarios, ahora, nombre_script=None):
    """Auditoría 17: tareas de Macros y Horarios de Scripts en una sola lista, ordenada por la próxima ejecución
    (las pausadas al final). Solo texto: cada una se sigue editando donde estaba."""
    from .scheduler import days_text, next_run
    nombre_script = nombre_script or (lambda archivo: os.path.splitext(archivo)[0].replace("_", " "))
    salida = []
    for tipo, lista in (("Macro", tareas), ("Rutina", horarios)):
        for t in lista:
            que = t.get("macro", "") if tipo == "Macro" else nombre_script(t.get("script", ""))
            try:
                proxima = next_run(t, ahora)
            except (ValueError, KeyError, TypeError):
                proxima = None
            salida.append({
                "tipo": tipo, "id": t.get("id", ""), "nombre": t.get("nombre") or que, "que": que,
                "cuando": f"{t.get('hora', '')} · {days_text(t.get('dias', []))}",
                "proxima": proxima,
                "proxima_texto": (f"{DIAS[proxima.weekday()]} {proxima:%d/%m %H:%M}" if proxima else
                                  "pausada" if not t.get("activa", True) else "—"),
                "resultado": t.get("resultado", ""), "activa": bool(t.get("activa", True))})
    return sorted(salida, key=lambda f: (f["proxima"] is None, f["proxima"] or ahora, f["tipo"], f["nombre"]))


class Archivo:
    def __init__(self, path, tareas_viejas=None, scripts_config=None):
        self.path = path
        self.lock = threading.RLock()
        self.data = {s: [] for s in SECCIONES}
        self.problem = ""  # aviso para la ventana (archivo dañado o migración con problemas)
        self.migrado = ""  # qué se trajo de los archivos viejos, para el Registro
        if os.path.isfile(path):
            self._cargar()
        else:
            self._migrar(tareas_viejas, scripts_config)

    def _cargar(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict) or not all(isinstance(data.get(s, []), list) for s in SECCIONES):
                raise ValueError("formato de programación no válido")
            self.data.update({s: data.get(s, []) for s in SECCIONES})
        except (OSError, ValueError) as e:
            # Se aparta en vez de pisarlo con lo próximo que se guarde.
            try:
                copia = _apartar(self.path, "dañado")
            except OSError:
                copia = ""
            self.problem = f"{e}" + (f" (copia en {copia})" if copia else "")

    def _migrar(self, tareas_viejas, scripts_config):
        avisos, traidas = [], []
        tareas, horarios = [], []
        if tareas_viejas and os.path.isfile(tareas_viejas):
            try:
                with open(tareas_viejas, encoding="utf-8") as f:
                    tareas = json.load(f)
                if not isinstance(tareas, list):
                    raise ValueError("no es una lista")
            except (OSError, ValueError) as e:
                tareas = []
                try:
                    avisos.append(f"tareas.json dañado ({e}); copia en {_apartar(tareas_viejas, 'dañado')}")
                except OSError:
                    avisos.append(f"tareas.json dañado ({e})")
        config_viejo = None
        if scripts_config and os.path.isfile(scripts_config):
            try:
                with open(scripts_config, encoding="utf-8") as f:
                    config_viejo = json.load(f)
                if isinstance(config_viejo, dict) and isinstance(config_viejo.get("schedules"), list):
                    horarios = config_viejo["schedules"]
                else:
                    config_viejo = None
            except (OSError, ValueError):
                config_viejo = None  # ScriptStore ya avisa y lo aparta si está dañado
        self.data = {"tareas": tareas, "horarios": horarios}
        _guardar(self.path, self.data)
        # Solo después de guardar el nuevo: apartar tareas.json y quitar los horarios de scripts_config.json.
        if tareas_viejas and os.path.isfile(tareas_viejas):
            _apartar(tareas_viejas, "migrado")
            traidas.append(f"{len(tareas)} tarea(s) de Macros")
        if config_viejo is not None:
            with open(scripts_config, encoding="utf-8") as f:
                original = f.read()
            with open(f"{scripts_config}.migrado-{datetime.now():%Y%m%d%H%M%S}", "w", encoding="utf-8") as f:
                f.write(original)
            _guardar(scripts_config, {k: v for k, v in config_viejo.items() if k != "schedules"})
            traidas.append(f"{len(horarios)} horario(s) de Scripts")
        if traidas:
            self.migrado = f"Programación: se pasaron {' y '.join(traidas)} a {os.path.basename(self.path)}."
        self.problem = "; ".join(avisos)

    def leer(self, seccion):
        with self.lock:
            return copy.deepcopy(self.data[seccion])

    def escribir(self, seccion, lista):
        with self.lock:
            data = copy.deepcopy(self.data)
            data[seccion] = copy.deepcopy(list(lista))
            _guardar(self.path, data)
            self.data = data
