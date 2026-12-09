"""Ajustes de Login Control 3.0. Cualquier valor se puede cambiar en config.json, junto a app.py."""
import json
import os
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE_DIR = os.path.join(os.path.expanduser("~"), ".logincontrol")

DEFAULTS = {
    # Rutas a los programas; vacío = buscar en tools/ del proyecto y luego en el PATH.
    "adb_path": "",
    "scrcpy_path": "",
    # scrcpy-server viene junto a scrcpy.exe; la versión se lee de `scrcpy --version`.
    "scrcpy_server_path": "",
    "scrcpy_server_version": "",
    # 0 = usar todos los servidores adb abiertos en el PC (Panda abre el suyo en el 5038).
    "adb_port": 0,
    # Cuadrícula: calidad baja para que quepan muchos teléfonos (Panda arranca igual, en mínima).
    "grid_max_size": 480,
    "grid_max_fps": 10,
    "grid_bit_rate": "800K",
    # Doble clic en una pantalla: ese teléfono solo, en calidad alta.
    "focus_max_size": 1280,
    "focus_max_fps": 30,
    "focus_bit_rate": "4M",
    # Zoom adaptativo: los teléfonos seleccionados se ven en grande y el resto en una franja al lado.
    "auto_zoom": True,
    # Cuadrícula con 4 teléfonos espejados o menos: más resolución (se cambia en Configuración).
    "hd_small_grid": False,
    "hd_max_size": 1080,
    "hd_max_fps": 30,
    "hd_bit_rate": "4M",
    # Mostrar solas las pantallas de los teléfonos que se conecten.
    "auto_start_screens": True,
    "panel_width": 430,
    "bridge_port": 47110,
    "wifi_port": 5555,
    # Internet del PC por el cable USB (gnirehtet, en tools/gnirehtet) y si apagar el Wi-Fi al conectar.
    "usb_internet": False,
    "usb_internet_wifi_off": True,
    # Bloqueo de rotación: con True, todos los teléfonos quedan fijos en vertical (también los que se conecten).
    "rotation_lock": True,
    "remote_dir": "/sdcard/Download/",
    "capture_dir": os.path.join(BASE_DIR, "capturas"),
    # Macros grabadas (un JSON por macro) y tareas programadas.
    "macro_dir": os.path.join(BASE_DIR, "macros"),
    # Motor de scripts (pestaña Scripts): carpeta de los .py y si guardar captura cuando un script falla.
    "scripts_dir": os.path.join(BASE_DIR, "scripts"),
    "script_captura_error": True,
    "script_settings_file": os.path.join(BASE_DIR, "scripts_config.json"),
    "script_history_dir": os.path.join(BASE_DIR, "logs", "scripts"),
    "tasks_file": os.path.join(BASE_DIR, "tareas.json"),
    # Escribir en el teléfono activo con el teclado del PC (pestaña Control).
    "pc_keyboard": True,
    # Modo verificado de las macros (interruptor de la pestaña Macros).
    "verified_macros": False,
    # Grupos de teléfonos con nombre.
    "groups_file": os.path.join(BASE_DIR, "grupos.json"),
    # Nombres visibles en el PC, asociados a la serie estable de cada teléfono.
    "device_names": {},
    # (El botón «Ronda Instagram» del Asistente se retiró el 3-12-2026, auditoría 23: la ronda está en Scripts.)
    # Registro de actividad desplegado al abrir (3-12-2026, auditoría 15). «Ocultar» / «Mostrar» lo recuerda.
    "registro_visible": True,
    # Programación única (3-12-2026, auditoría 25): tareas de Macros y Horarios de Scripts. La primera vez se
    # traen solas de tasks_file y de la clave «schedules» de script_settings_file (core/programacion.py).
    "programacion_file": os.path.join(BASE_DIR, "programacion.json"),
    # Permisos de Claude (sección Claude → Permisos), guardados al cambiarlos (3-12-2026, auditoría 21).
    # «rutinas»: lanzar, programar o cambiar rutinas de Scripts (Ronda completa); apagado hasta que lo marques.
    "claude_control": True,
    "claude_admin": False,
    "claude_rutinas": False,
}


CONFIG_FILE = os.path.join(BASE_DIR, "config.json")
# 3-12-2026: aviso para la ventana si config.json no se pudo leer (ver load). Vacío = todo bien.
PROBLEMA = ""


def load():
    """Valores iniciales y, encima, lo de config.json. Si config.json está dañado, se aparta una copia
    («config.json.dañado-AAAAMMDDhhmmss»), se usan los valores iniciales y PROBLEMA dice qué pasó: antes la
    ventana no arrancaba y, abierta con pythonw, no mostraba nada."""
    global PROBLEMA
    PROBLEMA = ""
    cfg = dict(DEFAULTS)
    if os.path.isfile(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("no contiene un objeto de ajustes")
        except (OSError, ValueError) as error:
            copia = f"{CONFIG_FILE}.dañado-{datetime.now():%Y%m%d%H%M%S}"
            try:
                os.replace(CONFIG_FILE, copia)
            except OSError:
                copia = ""
            PROBLEMA = f"{error}" + (f" (copia en {copia})" if copia else "")
            return cfg
        cfg.update(data)
    return cfg


def save(changes):
    """Guarda solo esos valores en config.json, sin tocar lo demás que haya escrito el usuario."""
    data = {}
    if os.path.isfile(CONFIG_FILE):
        with open(CONFIG_FILE, encoding="utf-8") as f:
            data = json.load(f)
    data.update(changes)
    tmp = CONFIG_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG_FILE)
