"""Qué automatismo maneja cada teléfono (3-12-2026, auditoría 19), sin widgets.

Una rutina de Scripts, una macro o una tarea programada toma sus teléfonos al empezar y los suelta al terminar.
Mientras tanto, otra rutina, macro o tarea no los toma (se hace en los demás y se avisa), y los toques, teclas,
texto y apps que pida Claude no se hacen en ellos. Lo que haces tú a mano en la ventana no se bloquea.
"""
import threading


def rutina(nombre):
    return f"la rutina «{nombre}»"


def macro(nombre):
    return f"la macro «{nombre}»"


def tarea(nombre):
    return f"la tarea «{nombre}»"


def nota(ocupados, nombre=str):
    """«Granja 1 (lo usa la rutina «X»), Granja 2 (lo usa la macro «Y»)»."""
    return ", ".join(f"{nombre(s)} (lo usa {quien})" for s, quien in ocupados.items())


class Ocupacion:
    def __init__(self):
        self._lock = threading.Lock()
        self._duenos = {}  # serie -> (dueño, texto)

    def tomar(self, dueno, texto, serials):
        """Toma para `dueno` los que estén libres. Devuelve (tomados, {serie: quién lo ocupa})."""
        with self._lock:
            ocupados = {s: self._duenos[s][1] for s in serials
                        if s in self._duenos and self._duenos[s][0] is not dueno}
            tomados = [s for s in serials if s not in ocupados]
            for s in tomados:
                self._duenos[s] = (dueno, texto)
        return tomados, ocupados

    def soltar(self, dueno):
        with self._lock:
            for s in [s for s, (d, _) in self._duenos.items() if d is dueno]:
                del self._duenos[s]

    def ocupados(self, serials):
        with self._lock:
            return {s: self._duenos[s][1] for s in serials if s in self._duenos}

    def hay_alguno(self):
        with self._lock:
            return bool(self._duenos)

    def foto(self):
        with self._lock:
            return {s: texto for s, (_, texto) in self._duenos.items()}
