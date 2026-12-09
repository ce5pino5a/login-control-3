"""Video de cada teléfono dentro de la ventana: servidor de scrcpy en el teléfono y FFmpeg (PyAV) en el PC.

Es el modo "USB con ADB" del análisis de Panda: el PC copia el servidor de scrcpy al teléfono,
lo ejecuta con adb y recibe H.264 por un túnel. Con raw_stream=true el túnel lleva solo video.
"""
import os
import random
import re
import socket
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import av
from PIL import Image

from .adb import NO_WINDOW, find_tool, safe_name
from .config import BASE_DIR

# Nombre propio en el teléfono: no pisa el servidor que copian scrcpy ni Panda.
REMOTE_JAR = "/data/local/tmp/orq-scrcpy-server.jar"
QUALITY_KEYS = {"grid": ("grid_max_size", "grid_max_fps", "grid_bit_rate"),
                "hd": ("hd_max_size", "hd_max_fps", "hd_bit_rate"),
                "focus": ("focus_max_size", "focus_max_fps", "focus_bit_rate")}
HD_LIMIT = 4  # con más teléfonos espejados, la cuadrícula vuelve a la calidad normal


def find_server(cfg):
    """Devuelve (ruta de scrcpy-server, versión) o (None, motivo)."""
    exe = find_tool("scrcpy", cfg["scrcpy_path"])
    path = cfg["scrcpy_server_path"]
    if not path:
        candidates = [os.path.join(BASE_DIR, "tools", "scrcpy-server")]
        if exe:
            candidates.insert(0, os.path.join(os.path.dirname(exe), "scrcpy-server"))
        path = next((c for c in candidates if os.path.isfile(c)), "")
    if not path:
        return None, "no encontré el archivo scrcpy-server (viene con scrcpy)"
    version = cfg["scrcpy_server_version"]
    if not version and exe:
        out = subprocess.run([exe, "--version"], capture_output=True, timeout=15, creationflags=NO_WINDOW)
        m = re.search(r"scrcpy (\d+\.\d+(?:\.\d+)?)", out.stdout.decode("utf-8", "replace"))
        version = m.group(1) if m else ""
    if not version:
        return None, "no sé la versión de scrcpy-server: ponla en config.json (scrcpy_server_version)"
    return path, version


def encajar(ancho, alto, celda):
    """(ancho, alto) del cuadro dentro de la celda (cw, ch) sin deformarlo: el cálculo de siempre de la cuadrícula."""
    cw, ch = celda
    k = min(cw / ancho, ch / alto)
    return max(1, int(ancho * k)), max(1, int(alto * k))


def reducir(imagen, celda):
    """El cuadro ya del tamaño de su celda, con el mismo método que usaba la ventana (3-12-2026: se hace en el
    hilo de cada pantalla, no en el de la interfaz)."""
    return imagen.resize(encajar(imagen.width, imagen.height, celda), Image.BILINEAR)


def bit_rate(text):
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([KkMm]?)", str(text).strip())
    if not m:
        return 1_000_000
    return int(float(m.group(1)) * {"": 1, "k": 1_000, "m": 1_000_000}[m.group(2).lower()])


class ScreenStream:
    """Un teléfono: mantiene la sesión de video viva y guarda el último cuadro como imagen PIL."""

    def __init__(self, manager, serial, quality):
        self.manager, self.serial, self.quality = manager, serial, quality
        self.level = None  # calidad de la sesión con video: "grid", "hd" o "focus"; None mientras conecta
        self.adb = manager.adb
        self.frame = None
        self.frame_id = 0
        # 3-12-2026: la cuadrícula pone aquí el tamaño (cw, ch) de la celda en que se ve; el hilo deja el cuadro ya
        # reducido en `reducido` = (frame_id, imagen). None = no se ve: no se reduce nada.
        self.objetivo = None
        self.reducido = None
        self.status = "conectando…"
        self.running = True
        self.restarting = False
        self.proc = None
        self.sock = None
        self.local_port = None  # puerto de `adb forward` de la sesión abierta
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self):
        self.running = False
        self._close()

    def restart(self):
        """Corta la sesión para que vuelva a conectar enseguida con la calidad que toque ahora."""
        self.restarting = True
        self.level = None
        self._close()

    def _close(self):
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
        self.proc = None

    def _run(self):
        while self.running:
            try:
                self._session()
                problem = "se cortó el video; reconectando…"
            except Exception as e:
                problem = f"error: {e}"
            self._close()
            self.level = None
            if self.restarting:
                self.restarting = False
                self.status = "cambiando la calidad…"
                continue
            if self.running:
                self.status = problem
                time.sleep(2)

    def _session(self):
        adb, serial, cfg = self.adb, self.serial, self.manager.cfg
        level = "focus" if self.quality == "focus" else self.manager.grid_level()
        size_key, fps_key, rate_key = QUALITY_KEYS[level]
        self.manager.push_server(serial)
        adb.screen_size(serial)  # queda en caché para traducir los clics sin esperar
        scid = "%08x" % random.randrange(1, 0x7FFFFFFF)
        socket_name = f"localabstract:scrcpy_{scid}"
        code, out = adb.run(["forward", "tcp:0", socket_name], serial, timeout=15)
        if code != 0 or not out.strip().isdigit():
            raise RuntimeError(f"adb forward falló: {out}")
        local_port = int(out.strip())
        self.local_port = local_port
        try:
            args = ["shell", f"CLASSPATH={REMOTE_JAR}", "app_process", "/", "com.genymobile.scrcpy.Server",
                    self.manager.version, f"scid={scid}", "log_level=warn", "tunnel_forward=true",
                    "audio=false", "control=false", "cleanup=false", "raw_stream=true",
                    f"max_size={cfg[size_key]}", f"max_fps={cfg[fps_key]}",
                    f"video_bit_rate={bit_rate(cfg[rate_key])}"]
            log_path = os.path.join(self.manager.log_dir, f"video_{safe_name(serial)}.log")
            with open(log_path, "w", encoding="utf-8") as log:
                self.proc = subprocess.Popen(adb.base_cmd(serial) + args, stdout=log,
                                             stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
            data = self._connect(local_port)
            self.level = level  # desde aquí restart() puede cortar la sesión: ya hay socket
            self.status = ""
            codec = av.CodecContext.create("h264", "r")
            codec.thread_count = 1  # con decenas de teléfonos, un hilo por decodificador basta
            while self.running and data:
                for packet in codec.parse(data):
                    for frame in codec.decode(packet):
                        imagen = frame.to_image()
                        objetivo = self.objetivo
                        try:
                            reducido = reducir(imagen, objetivo) if objetivo else None
                        except Exception:  # nunca corta el video: la ventana lo reduce como antes
                            reducido = None
                        self.frame = imagen
                        self.frame_id += 1
                        self.reducido = (self.frame_id, reducido) if reducido is not None else None
                data = self.sock.recv(1 << 16)
        finally:
            self.local_port = None
            try:
                adb.run(["forward", "--remove", f"tcp:{local_port}"], serial, timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                pass

    def _connect(self, port):
        """El servidor tarda en abrir su socket; mientras tanto adb acepta y cierra la conexión."""
        deadline = time.time() + 10
        while self.running and time.time() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError("el servidor de video se cerró al arrancar (ver logs/video_*.log)")
            try:
                sock = socket.create_connection(("127.0.0.1", port), timeout=3)
                sock.settimeout(10)
                first = sock.recv(1 << 16)
                if first:
                    # scrcpy repite el último cuadro con la pantalla quieta, así que no hace falta
                    # plazo de espera; si se desconecta el teléfono, adb cierra el socket.
                    sock.settimeout(None)
                    self.sock = sock
                    return first
                sock.close()
            except OSError:
                pass
            time.sleep(0.15)
        raise RuntimeError("el teléfono no envió video")


class StreamManager:
    def __init__(self, adb, cfg):
        self.adb, self.cfg = adb, cfg
        self.server, self.version = find_server(cfg)
        self.problem = "" if self.server else self.version
        self.streams = {}
        # 3-12-2026: abren y cierran pantallas la ventana y el puente de Claude («espejar»), cada uno en su hilo.
        # Con el cerrojo, dos arranques a la vez del mismo teléfono no dejan una pantalla de más encendida.
        self.lock = threading.RLock()
        self.pushed = set()
        self.push_lock = threading.Lock()
        self.log_dir = os.path.join(BASE_DIR, "logs")
        os.makedirs(self.log_dir, exist_ok=True)

    @property
    def available(self):
        return self.server is not None

    def push_server(self, serial):
        with self.push_lock:
            if serial in self.pushed:
                return
        code, out = self.adb.run(["push", self.server, REMOTE_JAR], serial, timeout=60)
        if code != 0:
            raise RuntimeError(f"no se pudo copiar scrcpy-server: {out}")
        with self.push_lock:
            self.pushed.add(serial)

    def start(self, serial, quality="grid"):
        if not self.available:
            raise RuntimeError(self.problem)
        with self.lock:
            current = self.streams.get(serial)
            if current and current.running and current.quality == quality:
                return
            self.stop(serial)
            self.streams[serial] = ScreenStream(self, serial, quality)

    def stop(self, serial):
        with self.lock:
            stream = self.streams.pop(serial, None)
        if stream:
            stream.stop()

    def snapshot(self):
        """Copia de {serie: pantalla} para recorrerla sin que otro hilo la cambie a medio camino."""
        with self.lock:
            return dict(self.streams)

    def stop_all(self, cleanup=False):
        """cleanup=True (al cerrar la ventana): quitar ya los `adb forward` de las pantallas. Si no, los
        hilos lo hacen solos, pero al salir del programa no llegan y se acumulan en el servidor adb."""
        with self.lock:
            forwards = [(s, st.local_port) for s, st in self.streams.items() if st.local_port]
            serials = list(self.streams)
        for serial in serials:
            self.stop(serial)
        if cleanup and forwards:
            def remove(item):
                try:
                    self.adb.run(["forward", "--remove", f"tcp:{item[1]}"], item[0], timeout=3)
                except (OSError, subprocess.TimeoutExpired):
                    pass
            with ThreadPoolExecutor(max_workers=8) as pool:
                list(pool.map(remove, forwards))

    def grid_level(self):
        """Calidad de la cuadrícula: alta si está activada y hay HD_LIMIT teléfonos espejados o menos."""
        return "hd" if self.cfg["hd_small_grid"] and len(self.streams) <= HD_LIMIT else "grid"

    def rebalance(self, hd_changed=False):
        """Reconecta las pantallas de la cuadrícula cuya calidad ya no corresponde al número de teléfonos.
        hd_changed: cambió la resolución alta, así que también se reconectan las que ya la usan."""
        level = self.grid_level()
        for stream in self.snapshot().values():
            if stream.quality == "grid" and stream.level is not None and (
                    stream.level != level or (hd_changed and level == "hd")):
                stream.restart()

    def running(self, serial):
        return serial in self.streams
