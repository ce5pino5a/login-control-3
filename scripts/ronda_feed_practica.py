"""Entrada de la ronda reversible; el nombre histórico se conserva."""
from pathlib import Path

from core.motor import Script

_ronda = Script(str(Path(__file__).with_name("_ronda_instagram.py"))).modulo

NOMBRE = "Ronda Instagram (prueba reversible)"
DESCRIPCION = ("Prueba me gusta y repost en Instagram real y retira al terminar solo "
               "las interacciones que añade. Conserva las anteriores.")
PARAMETROS = {k: v for k, v in _ronda.PARAMETROS.items() if k != "revertir_prueba"}
PAQUETE = _ronda.PAQUETE
OPCIONES = _ronda.OPCIONES
AYUDA_PARAMETROS = _ronda.AYUDA_PARAMETROS
ETIQUETAS = _ronda.ETIQUETAS  # nombres legibles en la ventana (auditoría 13)
SECCIONES = _ronda.SECCIONES


def validar(p):
    _ronda.validar(p)


def ejecutar(tel, p):
    return _ronda.ejecutar(tel, {**p, "revertir_prueba": True})


def parametros_reintento(p, filas):
    return _ronda.parametros_reintento(p, filas)
