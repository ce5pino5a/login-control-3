"""Entrada de la ronda normal de Facebook."""
from pathlib import Path

from core.motor import Script

_ronda = Script(str(Path(__file__).with_name("_ronda_facebook.py"))).modulo

NOMBRE = "Ronda Facebook"
DESCRIPCION = ("Revisa reels y publicaciones en Facebook real. Da los me gusta que falten (en los reels y en las "
               "últimas publicaciones del perfil), comparte en tu feed los reels que acaban de recibir tu me gusta "
               "y lo deja puesto.")
PARAMETROS = {k: v for k, v in _ronda.PARAMETROS.items() if k != "revertir_prueba"}
PAQUETE = _ronda.PAQUETE
OPCIONES = _ronda.OPCIONES
AYUDA_PARAMETROS = _ronda.AYUDA_PARAMETROS
ETIQUETAS = _ronda.ETIQUETAS  # nombres legibles en la ventana (auditoría 13)
SECCIONES = _ronda.SECCIONES


def validar(p):
    _ronda.validar(p)


def ejecutar(tel, p):
    return _ronda.ejecutar(tel, {**p, "revertir_prueba": False})


def parametros_reintento(p, filas):
    return _ronda.parametros_reintento(p, filas)
