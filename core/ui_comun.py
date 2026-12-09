"""Imports y constantes que comparten app.py y sus partes (core/ui_*.py), 3-12-2026 (auditoría 10).

Antes estaban al principio de app.py; los valores no cambian."""
import collections
import json
import math
import os
import queue
import re
import sys
import threading
import time
import tkinter as tk
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from tkinter import filedialog, messagebox, simpledialog, ttk

from PIL import Image, ImageTk

from . import (assistant, config, eventos, groups, indicadores, macros, netscan, ocupacion, programacion, registro,
                  scheduler, theme, verify)
from .bridge import ClaudeBridge
from .ronda_claude import RondaClaude
from .adb import AdbHung
from .controller import Controller
from .stream import HD_LIMIT, encajar
from .usb_internet import UsbInternet

POLL_SECONDS = 2
# Con pythonw no hay consola: los errores internos van aquí y una línea al Registro.
ERROR_LOG = os.path.join(config.BASE_DIR, "logs", "errores.log")
PHONE_RATIO = 9 / 19.5
# Teclado del PC: estas teclas van como tecla de Android (keycode); las letras, como texto.
PC_KEYS = {"BackSpace": 67, "Return": 66, "KP_Enter": 66, "Tab": 61, "Delete": 112, "Escape": 4,
           "Left": 21, "Right": 22, "Up": 19, "Down": 20, "Home": 122, "End": 123, "Prior": 92, "Next": 93}
TYPE_FLUSH_MS = 150  # letras seguidas se mandan juntas: cada `input text` tarda en el teléfono
# Resolución alta de la cuadrícula (lado mayor) y la tasa de bits que le corresponde.
HD_SIZES = {"720 px": (720, "2M"), "1080 px": (1080, "4M"), "1280 px": (1280, "6M"), "1600 px": (1600, "8M")}
GAP, CAPTION = 8, 24
SCREENS_PER_PAGE = 8
AUTO_START_BATCH = 3
USB_REPAIR_MS = 45_000  # cada cuánto se revisan los túneles de internet por USB
ADB_STATES = {"device": "Listo", "unauthorized": "Por autorizar", "offline": "Sin respuesta"}
# Zoom adaptativo: ancho de la franja lateral (fracción del lienzo) según cuántos teléfonos quedan en ella.
ZOOM_STRIP_BASE, ZOOM_STRIP_STEP, ZOOM_STRIP_MAX = 0.14, 0.02, 0.34
ZOOM_STRIP_MIN = 90  # píxeles
CAPTION_FULL_MIN = 150  # celdas más angostas muestran solo el final de la serie
ZOOM_HD = 2  # con este número de destacados o menos, se espejan en calidad alta
# Doble clic en una pantalla = agrandarla (los demás quedan en la franja). Un toque simple espera este
# tiempo por si llega el segundo clic; así un doble clic nunca manda dos toques al teléfono.
DOUBLE_CLICK_MS = 300
COLORS = {"active": theme.PALETTE["warn"], "selected": theme.PALETTE["accent"], "normal": theme.PALETTE["border"]}
EN_CURSO_MS = 1000  # cada cuánto se actualiza el indicador «En curso» de la cabecera (auditoría 11)
# Auditoría 14: texto de los botones que actúan sobre «los seleccionados o, sin selección, todos».
# {destino} = «3 seleccionados» / «todos (39)»; {n} = cuántos teléfonos; {usb} / {wifi} = seleccionados por cada vía.
TARGET_TEXTS = {
    "Ver pantallas": "Ver pantallas ({n})",
    "Ocultar pantallas": "Ocultar pantallas ({n})",
    "Captura al PC": "Captura al PC ({n})",
    "Activar ADB por Wi-Fi": "Activar ADB por Wi-Fi ({usb})",
    "Desconectar Wi-Fi": "Desconectar Wi-Fi ({wifi})",
    "Enviar a los seleccionados": "Enviar a {destino}",
    "▶ Reproducir en seleccionados": "▶ Reproducir en {destino}",
    "Instalar APK en los seleccionados…": "Instalar APK en {destino}…",
    "Elegir archivos y enviar…": "Elegir archivos y enviar a {destino}…",
    "Abrir en los seleccionados": "Abrir en {destino}",
    "▶ Ejecutar": "▶ Ejecutar en {destino}",
}
