"""Grupos de teléfonos con nombre, para seleccionarlos de una vez.

Se guardan en grupos.json junto a app.py: {"nombre": ["serie", ...]}.
Un teléfono puede estar en varios grupos y seguir en ellos aunque esté desconectado.
"""
import json
import os
import threading
from datetime import datetime


class GroupStore:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.groups = {}
        self.problem = ""  # aviso para la ventana si el archivo estaba dañado
        self.load()

    def load(self):
        with self.lock:
            self.groups = {}
            if not os.path.isfile(self.path):
                return
            try:
                with open(self.path, encoding="utf-8") as f:
                    data = json.load(f)
                if not isinstance(data, dict):
                    raise ValueError("se esperaba un objeto {nombre: [series]}")
                self.groups = {str(name): [str(s) for s in serials] for name, serials in data.items()}
            except (OSError, ValueError, TypeError) as e:
                # Se aparta el archivo en vez de pisarlo con el próximo grupo que se guarde.
                backup = self.path + f".dañado-{datetime.now():%Y%m%d%H%M%S}"
                try:
                    os.replace(self.path, backup)
                except OSError:
                    backup = ""
                self.problem = f"{e}" + (f" (copia en {backup})" if backup else "")

    def save(self):
        with self.lock:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.groups, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)

    def names(self):
        with self.lock:
            return sorted(self.groups, key=str.lower)

    def exists(self, name):
        with self.lock:
            return name in self.groups

    def members(self, name):
        with self.lock:
            return list(self.groups.get(name, []))

    def of(self, serial):
        """Grupos a los que pertenece un teléfono."""
        with self.lock:
            return sorted((n for n, s in self.groups.items() if serial in s), key=str.lower)

    def put(self, name, serials):
        name = name.strip()
        if not name:
            raise ValueError("el grupo necesita un nombre")
        with self.lock:
            self.groups[name] = list(dict.fromkeys(serials))
        self.save()

    def add(self, name, serials):
        self.put(name, self.members(name) + list(serials))

    def remove(self, name, serials):
        self.put(name, [s for s in self.members(name) if s not in set(serials)])

    def rename(self, old, new):
        new = new.strip()
        if not new:
            raise ValueError("el grupo necesita un nombre")
        with self.lock:
            if new in self.groups:
                raise ValueError(f"ya existe un grupo '{new}'")
            self.groups[new] = self.groups.pop(old)
        self.save()

    def delete(self, name):
        with self.lock:
            self.groups.pop(name, None)
        self.save()
