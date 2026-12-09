"""Registro de actividad con filtro y contador de errores sin leer (3-12-2026, auditoría 15), sin widgets.

app.py anota cada línea aquí y muestra las que pasan el filtro elegido. Las líneas son las mismas de siempre;
además entran las órdenes de Claude (las mismas que la pestaña Claude), con su origen para poder filtrarlas.
"""
import collections
import re

FILTROS = ("Todo", "Errores", "Claude", "Scripts")
VENTANA, SCRIPT, CLAUDE = "ventana", "script", "claude"
# Textos de error de la ventana, los scripts y las macros: «Error: …», «Error interno al …», «[tel] error: …»,
# «macro: error: …», «No llegó una orden…», «adb devices falló…», «No se pudo…», «Aviso: …», «…se cortó…».
ERROR = re.compile(r"^\s*(?:error|aviso)\b|\berror(?: interno|:)|\bfall[óo]\b|\bno se pudo\b|\bno llegó\b|\bse cortó\b",
                   re.IGNORECASE)


def es_error(texto):
    return bool(ERROR.search(str(texto)))


class Registro:
    def __init__(self, maximo=2000):
        self.lineas = collections.deque(maxlen=maximo)
        self.sin_leer = 0

    def anotar(self, hora, texto, origen=VENTANA):
        # Las órdenes de Claude son lo que pidió, no un resultado: nunca cuentan como error (p. ej. «escribir error:»).
        linea = {"hora": hora, "texto": str(texto), "origen": origen, "error": origen != CLAUDE and es_error(texto)}
        self.lineas.append(linea)
        if linea["error"]:
            self.sin_leer += 1
        return linea

    @staticmethod
    def pasa(linea, filtro):
        return (filtro not in FILTROS[1:] or (filtro == "Errores" and linea["error"])
                or (filtro == "Claude" and linea["origen"] == CLAUDE)
                or (filtro == "Scripts" and linea["origen"] == SCRIPT))

    def ver(self, filtro):
        return [linea for linea in self.lineas if self.pasa(linea, filtro)]

    def leidos(self):
        self.sin_leer = 0
