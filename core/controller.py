"""Operaciones sobre varios teléfonos a la vez; las usan la ventana y el puente de Claude."""
import heapq
import io
import itertools
import os
import random
import re
import shlex
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from PIL import Image

from . import config
from .adb import KEYCODES, Adb, AdbHung, find_tool, safe_name, ui_elements
from .stream import StreamManager

SHOT_MAX = 1280  # lado mayor de las capturas que recibe Claude
TEST_LOCATION_ACTION = "co.logincontrol.DEBUG_SET_LOCATION"
TAP_PAUSE = (0.1, 0.5)  # segundos entre el toque de un teléfono y el del siguiente
HUNG_CHECKS = 3  # revisiones seguidas (cada 10 s) con adb colgado antes de reiniciarlo solo (~20-30 s)


def split_args(line):
    # Comillas como en una consola, pero sin tratar "\" como escape (rutas de Windows).
    lex = shlex.shlex(line, posix=True)
    lex.whitespace_split = True
    lex.escape = ""
    return list(lex)


class Delivery:
    """Manda toques, teclas y texto a su hora y, en cada teléfono, en el orden en que se pidieron.
    Un toque recorre los teléfonos con una pausa al azar entre uno y otro (varios segundos con muchos);
    lo que se pida mientras tanto (deslizar, escribir) espera en cada teléfono a que le llegue ese toque,
    en vez de adelantarse y hacer que el toque caiga en otra parte de la pantalla."""

    def __init__(self, send):
        self.send = send
        self.on_error = None  # fn(serie, error); sin ella los fallos se pierden
        self.queue = []  # (hora, orden, serie, comando, Event de «ya se mandó»)
        self.last = {}  # serie -> hora de su última orden en cola
        self.seq = itertools.count()
        self.cv = threading.Condition()
        threading.Thread(target=self._run, daemon=True).start()

    def put(self, serial, command, delay=0.0):
        """Devuelve un Event que se activa cuando la orden ya se mandó (o falló): así Claude puede esperarla."""
        hecho = threading.Event()
        with self.cv:
            due = max(time.monotonic() + delay, self.last.get(serial, 0.0))
            self.last[serial] = due
            heapq.heappush(self.queue, (due, next(self.seq), serial, command, hecho))
            self.cv.notify()
        return hecho

    def _run(self):
        while True:
            with self.cv:
                while not self.queue or self.queue[0][0] > time.monotonic():
                    self.cv.wait(max(0.0, self.queue[0][0] - time.monotonic()) if self.queue else None)
                _, _, serial, command, hecho = heapq.heappop(self.queue)
            try:
                self.send(serial, command)
            except Exception as e:
                if self.on_error:
                    self.on_error(serial, e)
            finally:
                hecho.set()


def esperar_entregas(hechos, tope):
    """Auditoría 20: espera a que lleguen las órdenes (como mucho `tope` segundos en total). True si llegaron todas."""
    fin = time.monotonic() + tope
    return all(h.wait(max(0.0, fin - time.monotonic())) for h in hechos)


class Controller:
    # Valores por defecto (auditoría 22) también a nivel de clase, por si algo crea el Controller sin __init__.
    reinicio_pendiente = False

    @staticmethod
    def en_rutina():
        return False

    def __init__(self, cfg):
        self.cfg = cfg
        adb_path = find_tool("adb", cfg["adb_path"])
        if not adb_path:
            raise FileNotFoundError("No encontré adb. Instala scrcpy (trae adb) o pon su ruta en config.json.")
        self.adb = Adb(adb_path, int(cfg["adb_port"] or 0))
        self.delivery = Delivery(self.adb.send)
        self.streams = StreamManager(self.adb, cfg)
        self.devices = {}
        self.last_size = {}  # tamaño real de la pantalla con la orientación que se ve ahora
        self._servers_checked = 0
        self._hung_checks = 0
        self.notice = lambda text: None  # la ventana lo cambia para anotar avisos en el Registro
        # Auditoría 22: ¿corre una rutina, macro o tarea? Mientras tanto adb no se reinicia solo; se reinicia al
        # terminar (la ventana pone aquí Ocupacion.hay_alguno).
        self.en_rutina = lambda: False
        self.reinicio_pendiente = False

    def refresh(self):
        # Buscar servidores adb (tasklist + netstat) cada 10 s basta; listar teléfonos, cada vez.
        if self.reinicio_pendiente and not self.en_rutina():
            self.reinicio_pendiente = False
            self.notice("Terminó la rutina: se reinicia ahora el servidor adb que no respondía.")
            self.restart_adb()
        if time.time() - self._servers_checked > 10:
            try:
                self.adb.refresh_servers()
                self._hung_checks = 0
            except AdbHung as error:
                self._hung_checks += 1
                if self._hung_checks < HUNG_CHECKS:
                    self._servers_checked = time.time()  # volver a mirar en 10 s, no en cada vuelta
                    raise
                self._hung_checks = 0
                if self.en_rutina():
                    # Reiniciar cortaría la rutina a mitad: se espera a que termine.
                    if not self.reinicio_pendiente:
                        self.reinicio_pendiente = True
                        self.notice(f"Aviso: {error}. Hay una rutina en marcha: el servidor adb se reiniciará "
                                    "cuando termine (o pulsa Reiniciar ADB en Teléfonos).")
                    self._servers_checked = time.time()
                    raise
                # Colgado en varias revisiones seguidas: reiniciarlo para que vuelvan los teléfonos.
                self.notice(f"{error}. Se reinicia el servidor adb; las pantallas vuelven en unos segundos.")
                self.restart_adb()
            self._servers_checked = time.time()
        self.devices = {d.serial: d for d in self.adb.devices()}
        return list(self.devices.values())

    def restart_adb(self):
        """Reinicia el servidor adb (botón Reiniciar ADB o cuando se cuelga). Las pantallas se reconectan solas."""
        self._servers_checked = time.time() + 30  # mientras se reinicia, no avisar de que no responde
        self._hung_checks = 0
        self.reinicio_pendiente = False
        self.streams.stop_all()
        port = self.adb.restart_server()
        self._servers_checked = time.time()
        self.devices = {d.serial: d for d in self.adb.devices()}
        return port

    def servers_text(self):
        counts = {}
        for serial, port in self.adb.owner.items():
            counts[port] = counts.get(port, 0) + 1
        return ", ".join(f"{port}: {n}" for port, n in sorted(counts.items())) or "ninguno"

    def ready(self):
        return [s for s, d in self.devices.items() if d.state == "device"]

    def label(self, serial):
        name = self.display_name(serial)
        return f"{name} ({serial})" if name != serial else serial

    def custom_name(self, serial):
        names = self.cfg.get("device_names", {})
        name = names.get(serial, "") if isinstance(names, dict) else ""
        return name if isinstance(name, str) else ""

    def display_name(self, serial):
        d = self.devices.get(serial)
        return self.custom_name(serial) or (d.model if d and d.model else serial)

    def set_device_name(self, serial, name):
        if not isinstance(name, str):
            raise ValueError("el nombre debe ser texto")
        name = name.strip()
        if len(name) > 60 or any(ord(c) < 32 or ord(c) == 127 for c in name):
            raise ValueError("usa hasta 60 caracteres, sin saltos de línea ni caracteres de control")
        existing = self.cfg.get("device_names", {})
        if not isinstance(existing, dict):
            raise ValueError("device_names en config.json debe ser un objeto de nombres")
        names = dict(existing)
        if name:
            names[serial] = name
        else:
            names.pop(serial, None)
        config.save({"device_names": names})
        self.cfg["device_names"] = names

    def each(self, serials, fn):
        """Corre fn(serie) en paralelo y devuelve {serie: resultado o 'error: …'}."""
        with ThreadPoolExecutor(max(1, min(16, len(serials)))) as ex:
            futures = {s: ex.submit(fn, s) for s in serials}
        out = {}
        for s, f in futures.items():
            try:
                out[s] = f.result()
            except Exception as e:
                out[s] = f"error: {e}"
        return out

    # Pantalla

    def set_rotation_lock(self, serials, locked):
        """Bloqueado: rotación automática apagada y fija en vertical. Libre: vuelve la rotación automática."""
        if locked:
            command = "settings put system accelerometer_rotation 0; settings put system user_rotation 0"
        else:
            command = "settings put system accelerometer_rotation 1"
        return self.each(list(serials), lambda s: self.adb.shell_checked(s, command))

    def screenshot(self, serial, max_side=None):
        img = Image.open(io.BytesIO(self.adb.screencap(serial)))
        img.load()
        self.last_size[serial] = img.size
        scale = 1.0
        if max_side and max(img.size) > max_side:
            scale = max_side / max(img.size)
            img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
        return img, scale

    def save_screenshots(self, serials):
        os.makedirs(self.cfg["capture_dir"], exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        def save(s):
            path = os.path.join(self.cfg["capture_dir"], f"{safe_name(s)}_{stamp}.png")
            with open(path, "wb") as f:
                f.write(self.adb.screencap(s))
            return path
        return self.each(serials, save)

    def elements(self, serial):
        return ui_elements(self.adb.ui_dump(serial))

    # Control sincronizado: los puntos llegan en píxeles del teléfono de referencia

    def ref_size(self, ref):
        return self.last_size.get(ref) or self.adb.screen_size(ref)

    def _targets(self, ref, serials, points):
        """Lleva los puntos a cada teléfono en proporción a su pantalla, con la orientación de la referencia."""
        rw, rh = self.ref_size(ref)
        landscape = rw > rh
        for s in serials:
            if s == ref:
                tw, th = rw, rh
            else:
                tw, th = self.adb.screen_size(s)
                if (tw > th) != landscape:
                    tw, th = th, tw
            yield s, [(round(x * tw / rw), round(y * th / rh)) for x, y in points]

    # Toques, teclas y texto van a la cola de entrega (Delivery), que respeta el orden. Los de la ventana no esperan
    # a llegar; los de Claude sí (auditoría 20): `esperar` = segundos como mucho.

    def tap(self, ref, serials, x, y, esperar=0):
        delay, hechos = 0.0, []
        for i, (s, [(tx, ty)]) in enumerate(self._targets(ref, serials, [(x, y)])):
            if i:  # pausa al azar entre un teléfono y el siguiente
                delay += random.uniform(*TAP_PAUSE)
            hechos.append(self.delivery.put(s, f"input tap {tx} {ty}", delay))
        return esperar_entregas(hechos, esperar) if esperar else hechos

    def swipe(self, ref, serials, x1, y1, x2, y2, ms=300, esperar=0):
        hechos = [self.delivery.put(s, f"input swipe {a} {b} {c} {d} {int(ms)}")
                  for s, [(a, b), (c, d)] in self._targets(ref, serials, [(x1, y1), (x2, y2)])]
        return esperar_entregas(hechos, esperar) if esperar else hechos

    def key(self, serials, key, esperar=0):
        key = str(key).strip()
        code = KEYCODES.get(key.lower(), key)
        if not re.fullmatch(r"\d+|KEYCODE_[A-Z0-9_]+", str(code)):
            raise ValueError(f"tecla desconocida '{key}'. Usa {', '.join(KEYCODES)}, un número o KEYCODE_…")
        hechos = [self.delivery.put(s, f"input keyevent {code}") for s in serials]
        return esperar_entregas(hechos, esperar) if esperar else hechos

    def text(self, serials, text, esperar=0):
        # Preparar las órdenes puede preguntar al teléfono (¿tiene ADBKeyBoard?): eso va en paralelo,
        # y luego se ponen en cola en el orden de siempre.
        plans = self.each(serials, lambda s: self.adb.text_commands(s, text))
        out, hechos = {}, []
        for s in serials:
            if isinstance(plans[s], str):
                out[s] = plans[s]  # "error: …"
                continue
            for command in plans[s]:
                hechos.append(self.delivery.put(s, command))
            out[s] = "ok" if text.isascii() else "ok (ADBKeyBoard)"
        if esperar:
            esperar_entregas(hechos, esperar)
        return out

    # Apps, archivos y consola

    def install(self, serials, apk):
        return self.each(serials, lambda s: self.adb.run(["install", "-r", apk], s, timeout=600)[1])

    def push(self, serials, local, remote):
        return self.each(serials, lambda s: self.adb.run(["push", local, remote], s, timeout=1200)[1])

    def open_app(self, serials, package):
        cmd = f"monkey -p {shlex.quote(package)} -c android.intent.category.LAUNCHER 1"
        return self.each(serials, lambda s: self.adb.shell(s, cmd))

    def packages(self, serial, filt=""):
        out = self.adb.shell(serial, "pm list packages")
        names = sorted(line[8:] for line in out.splitlines() if line.startswith("package:"))
        return [n for n in names if filt.lower() in n.lower()]

    def test_location(self, serials, package, lat, lng):
        """Manda una ubicación de prueba solo a `package` (ver docs/ubicacion_de_prueba.md).
        No cambia el GPS del teléfono: solo la usa una app propia que tenga el receptor de depuración."""
        if not re.fullmatch(r"[A-Za-z][\w]*(\.[A-Za-z][\w]*)+", package):
            raise ValueError(f"paquete no válido: {package}")
        lat, lng = float(lat), float(lng)
        if not (-90 <= lat <= 90 and -180 <= lng <= 180):
            raise ValueError("la latitud va de -90 a 90 y la longitud de -180 a 180")
        cmd = (f"am broadcast -a {TEST_LOCATION_ACTION} -p {package} "
               f"--es lat {lat:.6f} --es lng {lng:.6f}")
        return self.each(serials, lambda s: self.adb.shell(s, cmd))

    def shell(self, serials, command):
        return self.each(serials, lambda s: self.adb.run(["shell", command], s, timeout=120)[1])

    def command(self, serials, line):
        """Una orden de la consola ADB; sin teléfonos seleccionados va sin -s (devices, connect…)."""
        args = split_args(line)
        if args and args[0].lower() in ("adb", "adb.exe"):
            args = args[1:]
        if not args:
            return {}
        if not serials:
            return {"(global)": self.adb.run(args, timeout=120)[1]}
        return self.each(serials, lambda s: self.adb.run(args, s, timeout=120)[1])

    # Wi-Fi

    def enable_wifi(self, serial):
        ip = self.adb.wifi_ip(serial)
        if not ip:
            raise RuntimeError("el teléfono no tiene IP de Wi-Fi (¿está conectado a la red?)")
        port = self.cfg["wifi_port"]
        self.adb.run(["tcpip", str(port)], serial, timeout=20)
        time.sleep(2)
        return self.adb.connect(f"{ip}:{port}")

    def close(self, reach_phones=True):
        """Al cerrar la ventana: pantallas, lector de pantalla y todos los túneles adb de este programa."""
        self.streams.stop_all(cleanup=reach_phones)
        self.adb.close()
        return self.adb.remove_app_forwards() if reach_phones else 0
