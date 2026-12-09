"""Entrada de «Envío de mensaje» (el motor está en _envio_de_mensaje.py)."""
from pathlib import Path

from core.motor import Script

_envio = Script(str(Path(__file__).with_name("_envio_de_mensaje.py"))).modulo

NOMBRE = _envio.NOMBRE
DESCRIPCION = _envio.DESCRIPCION
PARAMETROS = dict(_envio.PARAMETROS)
PAQUETE = _envio.PAQUETE
OPCIONES = _envio.OPCIONES
AYUDA_PARAMETROS = _envio.AYUDA_PARAMETROS
ETIQUETAS = _envio.ETIQUETAS  # nombres legibles en la ventana (auditoría 13)
SECCIONES = _envio.SECCIONES


def validar(p):
    _envio.validar(p)


def ejecutar(tel, p):
    return _envio.ejecutar(tel, p)


def parametros_reintento(p, filas):
    return _envio.parametros_reintento(p, filas)
