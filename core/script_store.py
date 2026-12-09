"""Configuraciones, tareas e historial persistente de las rutinas."""
import copy
import csv
import json
import os
import threading
import uuid
from datetime import datetime
from pathlib import Path

from .scheduler import parse_time


def _atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    os.replace(tmp, path)


class ScriptStore:
    def __init__(self, path, archivo=None):
        """archivo: core.programacion.Archivo (auditoría 25): los Horarios van en la sección «horarios» de
        programacion.json y aquí (scripts_config.json) solo quedan las configuraciones guardadas. Sin él, todo en
        `path` como antes (lo usan las pruebas)."""
        self.path = Path(path)
        self.archivo = archivo
        self.lock = threading.RLock()
        self.data = {"presets": {}, "schedules": []}
        self.problem = ""
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(data, dict) or not isinstance(data.get("presets", {}), dict) or not isinstance(data.get("schedules", []), list):
                    raise ValueError("formato de configuraciones no válido")
                for task in data.get("schedules", []):
                    self.check_task(task)
                self.data.update(data)
            except (OSError, ValueError, TypeError, KeyError) as e:
                self.problem = str(e)
                backup = self.path.with_name(self.path.name + f".danado-{uuid.uuid4().hex[:8]}")
                try:
                    os.replace(self.path, backup)
                    self.problem += f"; copia conservada en {backup}"
                except OSError:
                    pass
        if archivo is not None:
            horarios = archivo.leer("horarios")
            validos = []
            for task in horarios:
                try:
                    self.check_task(task)
                    validos.append(task)
                except (ValueError, TypeError, KeyError) as e:
                    self.problem = (self.problem + "; " if self.problem else "") + f"horario dañado en programacion.json: {e}"
            self.data["schedules"] = validos
            self._danados = [t for t in horarios if t not in validos]

    def _guardar(self, data):
        """Las configuraciones en scripts_config.json; los horarios, en programacion.json si lo hay."""
        if self.archivo is None:
            _atomic(self.path, data)
            return
        if data["presets"] != self.data["presets"] or not self.path.exists():
            _atomic(self.path, {k: v for k, v in data.items() if k != "schedules"})
        if data["schedules"] != self.data["schedules"]:
            self.archivo.escribir("horarios", data["schedules"] + self._danados)

    def preset(self, script):
        with self.lock:
            value = self.data["presets"].get(script, {})
            return copy.deepcopy(value) if isinstance(value, dict) else {}

    def save_preset(self, script, params, options):
        with self.lock:
            data = copy.deepcopy(self.data)
            data["presets"][script] = {"params": params, "options": options}
            self._guardar(data)
            self.data = data

    @staticmethod
    def check_task(task):
        if not isinstance(task, dict) or not task.get("id") or not task.get("script"):
            raise ValueError("tarea sin identificador o rutina")
        if Path(task["script"]).name != task["script"]:
            raise ValueError("el archivo de rutina debe estar en la carpeta scripts")
        parse_time(task["hora"])
        if not isinstance(task.get("dias", []), list) or any(type(d) is not int or d not in range(7) for d in task.get("dias", [])):
            raise ValueError("días de la tarea no válidos")
        if not isinstance(task.get("params", {}), dict) or not isinstance(task.get("options", {}), dict):
            raise ValueError("opciones de la tarea no válidas")
        if type(task.get("activa", True)) is not bool:
            raise ValueError("el estado activo de la tarea debe ser sí o no")
        if not isinstance(task.get("series", []), list) or not all(isinstance(s, str) for s in task.get("series", [])):
            raise ValueError("lista de teléfonos no válida")

    def tasks(self):
        with self.lock:
            return copy.deepcopy(self.data["schedules"])

    def put_task(self, task):
        task = copy.deepcopy(task)
        task.setdefault("id", uuid.uuid4().hex[:12])
        task.setdefault("activa", True)
        task.setdefault("ultima", "")
        task.setdefault("resultado", "")
        self.check_task(task)
        with self.lock:
            data = copy.deepcopy(self.data)
            data["schedules"] = [t for t in data["schedules"] if t["id"] != task["id"]] + [task]
            self._guardar(data)
            self.data = data
        return task

    def update_task(self, task_id, **fields):
        task = next((t for t in self.tasks() if t["id"] == task_id), None)
        if task:
            task.update(fields)
            return self.put_task(task)

    def delete_task(self, task_id):
        with self.lock:
            data = copy.deepcopy(self.data)
            data["schedules"] = [t for t in data["schedules"] if t["id"] != task_id]
            self._guardar(data)
            self.data = data


class RunHistory:
    # Ejecuciones abiertas en este proceso. Una "en curso" que no está aquí quedó cortada
    # (la ventana se cerró o el PC se apagó) y se muestra como interrumpida.
    _open = set()

    def __init__(self, root, manifest):
        self.id = datetime.now().strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:8]
        RunHistory._open.add(self.id)
        self.folder = Path(root) / self.id
        self.folder.mkdir(parents=True)
        self.lock = threading.RLock()
        self.manifest = {"id": self.id, "inicio": datetime.now().astimezone().isoformat(timespec="seconds"),
                         "estado": "en curso", **manifest}
        self.save()

    def save(self, **fields):
        with self.lock:
            self.manifest.update(fields)
            _atomic(self.folder / "ejecucion.json", self.manifest)
            if "fin" in fields:
                RunHistory._open.discard(self.id)

    def record(self, kind, data):
        event = {"hora": datetime.now().astimezone().isoformat(timespec="seconds"), "tipo": kind, "dato": data}
        with self.lock:
            with (self.folder / "eventos.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(event, ensure_ascii=False, default=str) + "\n")
            if kind == "fila":
                with (self.folder / "resultados.jsonl").open("a", encoding="utf-8") as f:
                    f.write(json.dumps(data, ensure_ascii=False, default=str) + "\n")

    @staticmethod
    def list(root):
        folder = Path(root)
        if not folder.is_dir():
            return []
        result = []
        for file in sorted(folder.glob("*/ejecucion.json"), reverse=True):
            try:
                row = json.loads(file.read_text(encoding="utf-8"))
                if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"]:
                    continue
                row["carpeta"] = str(file.parent)
                if row.get("estado") == "en curso" and row["id"] not in RunHistory._open:
                    row["estado"] = "interrumpida"
                    row.setdefault("resumen", "La ventana se cerró antes de que terminara; revisa los teléfonos.")
                    try:
                        _atomic(file, {k: v for k, v in row.items() if k != "carpeta"})
                    except OSError:
                        pass
                result.append(row)
            except (OSError, ValueError, TypeError):
                continue
        return result

    @staticmethod
    def export_csv(folder, output):
        file = Path(folder) / "resultados.jsonl"
        columns = []
        if not file.exists():
            raise ValueError("esta ejecución no dejó filas de resultados")
        with file.open(encoding="utf-8") as f:
            for line in f:
                row = json.loads(line)
                columns.extend(k for k in row if k not in columns)
        with open(output, "w", encoding="utf-8-sig", newline="") as dest, file.open(encoding="utf-8") as source:
            writer = csv.DictWriter(dest, fieldnames=columns, delimiter=";", extrasaction="ignore")
            writer.writeheader()
            for line in source:
                row = json.loads(line)
                # Evitar que Excel interprete texto del teléfono como fórmula.
                row = {k: ("'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@")) else v) for k, v in row.items()}
                writer.writerow(row)
