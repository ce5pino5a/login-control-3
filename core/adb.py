"""Envoltura de adb: listar teléfonos, ejecutar órdenes y mantener una shell abierta por teléfono."""
import base64
import csv
import os
import re
import shutil
import socket
import subprocess
import threading
import uuid
from dataclasses import dataclass
from xml.etree import ElementTree

from .config import BASE_DIR

NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
EXE = ".exe" if os.name == "nt" else ""

KEYCODES = {
    "atras": 4, "inicio": 3, "recientes": 187, "encender": 26, "vol_mas": 24,
    "vol_menos": 25, "enter": 66, "borrar": 67, "menu": 82, "tab": 61,
}


def find_tool(name, configured=""):
    """Busca un ejecutable: ruta de config.json, carpetas tools/ del proyecto o el PATH.
    Primero la copia que viaja con la carpeta, así el programa funciona igual en otro PC."""
    if configured and os.path.isfile(configured):
        return configured
    for folder in (os.path.join(BASE_DIR, "tools", "scrcpy"), os.path.join(BASE_DIR, "tools")):
        local = os.path.join(folder, name + EXE)
        if os.path.isfile(local):
            return local
    return shutil.which(name)


def safe_name(text):
    return re.sub(r"[^\w.-]", "_", text)


DEFAULT_PORT = 5037
# Túneles `adb forward` que abre este programa: video (scrcpy, socket scrcpy_<id>) y lector de
# pantalla (uiautomator2, puertos 9008/7912 del teléfono). Se quitan todos al cerrar la ventana.
APP_FORWARD_PREFIX = "localabstract:scrcpy_"
UI_FORWARD_TARGETS = ("tcp:9008", "tcp:7912")
# Errores de adb (no del teléfono) que significan que la orden no llegó.
TRANSPORT_ERROR = re.compile(r"device .*not found|device offline|no devices|unauthorized|"
                             r"closed|protocol fault|cannot connect", re.I)


def _recv_exact(sock, n):
    data = b""
    while len(data) < n:
        chunk = sock.recv(n - len(data))
        if not chunk:
            raise ConnectionError("el servidor adb cerró la conexión")
        data += chunk
    return data


def host_request(port, request, timeout=3):
    """Pregunta directa al servidor adb por su socket (protocolo host:…).
    A diferencia de `adb -P puerto …`, nunca arranca un servidor nuevo si en ese puerto no hay uno."""
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as sock:
        sock.settimeout(timeout)
        sock.sendall(b"%04x" % len(request) + request.encode())
        if _recv_exact(sock, 4) != b"OKAY":
            raise ConnectionError(f"el puerto {port} no respondió como servidor adb")
        size = int(_recv_exact(sock, 4), 16)
        return _recv_exact(sock, size).decode("utf-8", "replace")


def is_adb_server(port):
    try:
        host_request(port, "host:version", timeout=1)
        return True
    except (OSError, ValueError):
        return False


class AdbHung(RuntimeError):
    """Hay un adb escuchando en el puerto pero no responde: está colgado."""


def port_owner(port):
    """PID del proceso que escucha en ese puerto TCP local, o None."""
    if os.name != "nt":
        return None
    net = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, creationflags=NO_WINDOW)
    for line in net.stdout.decode("utf-8", "replace").splitlines():
        parts = line.split()
        if (len(parts) >= 5 and parts[2] == "0.0.0.0:0"
                and parts[1].rsplit(":", 1)[-1] == str(port) and parts[1].startswith(("127.0.0.1:", "0.0.0.0:"))):
            return parts[-1]
    return None


def adb_server_ports():
    """Puertos de los servidores adb abiertos en el PC. Otros programas abren el suyo
    (Panda usa el 5038) y en Windows cada teléfono queda tomado por un solo servidor."""
    if os.name != "nt":
        return [DEFAULT_PORT]
    tasks = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, creationflags=NO_WINDOW)
    rows = csv.reader(tasks.stdout.decode("utf-8", "replace").splitlines())
    adb_pids = {row[1] for row in rows if len(row) > 1 and row[0].lower().startswith("adb")}
    net = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, creationflags=NO_WINDOW)
    listening = {}
    for line in net.stdout.decode("utf-8", "replace").splitlines():
        parts = line.split()
        # Las filas en escucha tienen dirección remota 0.0.0.0:0 (la columna de estado cambia con el idioma).
        if len(parts) >= 5 and parts[2] == "0.0.0.0:0" and parts[-1] in adb_pids:
            listening.setdefault(parts[-1], set()).add(int(parts[1].rsplit(":", 1)[1]))
    # Cada adb.exe escucha en su puerto de servidor y además en uno por cada `adb forward` (las pantallas),
    # que son puertos altos al azar. Si se tomaran por servidores, `adb -P` arrancaría uno nuevo en cada
    # uno al quedar libre, y esos servidores se quedarían con los teléfonos. Por eso solo cuenta el más
    # bajo de cada proceso, y solo si responde como servidor adb.
    return sorted(port for port in (min(p) for p in listening.values()) if is_adb_server(port))


@dataclass
class Device:
    serial: str
    state: str
    model: str = ""

    @property
    def transport(self):
        if re.match(r"^\d+\.\d+\.\d+\.\d+:\d+$", self.serial) or "._adb-tls-connect." in self.serial:
            return "wifi"
        if self.serial.startswith("emulator-"):
            return "emulador"
        return "usb"


class PersistentShell:
    """Una sesión `adb shell` abierta: los toques salen sin arrancar un proceso adb cada vez."""

    def __init__(self, base_cmd):
        self.base_cmd = base_cmd
        self.proc = None
        self.lock = threading.Lock()

    def send(self, command):
        with self.lock:
            for _ in range(2):
                if self.proc is None or self.proc.poll() is not None:
                    self.proc = subprocess.Popen(
                        self.base_cmd + ["shell"],
                        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
                try:
                    self.proc.stdin.write((command + "\n").encode("utf-8"))
                    self.proc.stdin.flush()
                    return
                except OSError:
                    self.proc = None
            raise RuntimeError(f"No se pudo abrir la shell de {self.base_cmd[-1]}")

    def close(self):
        with self.lock:
            if self.proc and self.proc.poll() is None:
                self.proc.kill()
            self.proc = None


class Adb:
    def __init__(self, path, fixed_port=0):
        self.path = path
        self.fixed_port = fixed_port  # 0 = usar todos los servidores adb abiertos
        self.ports = [fixed_port or DEFAULT_PORT]
        self.port = self.ports[0]  # servidor para órdenes sin teléfono (connect, pair, devices…)
        self.owner = {}  # serie -> puerto del servidor adb que tiene ese teléfono
        self._shells = {}
        self._sizes = {}
        self._adbkeyboard = {}
        self._ui_locks = {}
        self._ui_clients = {}
        self._lock = threading.Lock()

    def base_cmd(self, serial=None):
        port = self.owner.get(serial, self.port) if serial else self.port
        return [self.path, "-P", str(port)] + (["-s", serial] if serial else [])

    def refresh_servers(self):
        ports = [self.fixed_port] if self.fixed_port else adb_server_ports()
        if not ports or (self.fixed_port and not is_adb_server(self.fixed_port)):
            # Solo se arranca un servidor en el puerto fijo o en el 5037, nunca en otro.
            port = self.fixed_port or DEFAULT_PORT
            if port_owner(port):
                # El puerto está tomado pero no responde: arrancar otro se quedaría esperando para siempre.
                raise AdbHung(f"el servidor adb del puerto {port} no responde (está colgado)")
            subprocess.run([self.path, "-P", str(port), "start-server"], capture_output=True, timeout=30,
                           creationflags=NO_WINDOW)
            ports = [port]
        self.ports = ports
        return self.ports

    def restart_server(self):
        """Cierra a la fuerza el servidor adb colgado (el del 5037 o el puerto fijo) y arranca uno nuevo.
        Los demás servidores (por ejemplo el de Panda en el 5038) no se tocan."""
        port = self.fixed_port or DEFAULT_PORT
        pid = port_owner(port)
        if pid:
            subprocess.run(["taskkill", "/F", "/PID", pid], capture_output=True, timeout=15, creationflags=NO_WINDOW)
            for _ in range(20):
                if not port_owner(port):
                    break
                threading.Event().wait(0.25)
        for serial in list(set(self._shells) | set(self._sizes) | set(self._ui_clients)):
            self.forget(serial)
        r = subprocess.run([self.path, "-P", str(port), "start-server"], capture_output=True, timeout=30,
                           creationflags=NO_WINDOW)
        if not is_adb_server(port):
            raise RuntimeError("no se pudo arrancar el servidor adb: " +
                               (r.stdout + r.stderr).decode("utf-8", "replace").strip())
        self.ports = [port] if self.fixed_port else (adb_server_ports() or [port])
        self.port = port
        return port

    def _exec(self, args, serial=None, timeout=30):
        return subprocess.run(self.base_cmd(serial) + list(args), capture_output=True, timeout=timeout,
                              creationflags=NO_WINDOW)

    def run(self, args, serial=None, timeout=30):
        """Ejecuta adb y devuelve (código, salida y errores como texto)."""
        r = self._exec(args, serial, timeout)
        text = (r.stdout + r.stderr).decode("utf-8", "replace").replace("\r\n", "\n").strip()
        return r.returncode, text

    def shell(self, serial, command, timeout=30):
        r = self._exec(["shell", command], serial, timeout)
        return r.stdout.decode("utf-8", "replace").replace("\r\n", "\n").strip()

    def shell_checked(self, serial, command, timeout=30):
        """Como shell, pero lanza RuntimeError si la orden no llegó al teléfono
        (desconectado, sin respuesta o sin autorizar), en vez de devolver texto vacío."""
        r = self._exec(["shell", command], serial, timeout)
        err = r.stderr.decode("utf-8", "replace").strip()
        if r.returncode != 0 and TRANSPORT_ERROR.search(err):
            raise RuntimeError(f"la orden no llegó a {serial}: {err.splitlines()[-1]}")
        return r.stdout.decode("utf-8", "replace").replace("\r\n", "\n").strip()

    def devices(self):
        """Teléfonos de todos los servidores adb; recuerda a cuál pertenece cada uno."""
        found, owner, counts = {}, {}, {}
        for port in self.ports:
            try:
                listing = host_request(port, "host:devices-l", timeout=10)
            except (OSError, ValueError):
                continue  # ese servidor se cerró: se vuelve a buscar en el próximo refresh_servers
            counts[port] = 0
            for line in listing.splitlines():
                parts = line.split()
                if len(parts) < 2 or line.startswith(("List of devices", "*")):
                    continue
                if parts[0] in found and found[parts[0]].state == "device":
                    continue
                info = dict(p.split(":", 1) for p in parts[2:] if ":" in p)
                found[parts[0]] = Device(parts[0], parts[1], info.get("model", "").replace("_", " "))
                owner[parts[0]] = port
                counts[port] += 1
        for serial, port in owner.items():
            if self.owner.get(serial, port) != port:  # el teléfono cambió de servidor
                self.forget(serial)
        if counts:  # solo si algún servidor respondió: un fallo pasajero no debe borrar todo
            ready_now = {s for s, d in found.items() if d.state == "device"}
            for serial in set(self._shells) | set(self._sizes) | set(self._ui_clients):
                if serial not in ready_now:
                    self.forget(serial)
        self.owner = owner
        if counts:
            self.port = max(counts, key=lambda p: (counts[p], p == DEFAULT_PORT))
        return list(found.values())

    # Pantalla

    def screencap(self, serial):
        r = self._exec(["exec-out", "screencap", "-p"], serial, timeout=20)
        if not r.stdout.startswith(b"\x89PNG"):
            raise RuntimeError(r.stderr.decode("utf-8", "replace").strip() or "captura vacía")
        return r.stdout

    def cached_screen_size(self, serial):
        """El tamaño ya leído, o None; nunca llama a adb (para el hilo de la interfaz, 3-12-2026)."""
        return self._sizes.get(serial)

    def screen_size(self, serial):
        """Tamaño en vertical (ancho, alto); usa el 'Override size' si lo hay."""
        if serial not in self._sizes:
            sizes = re.findall(r"(\d+)x(\d+)", self.shell(serial, "wm size"))
            if not sizes:
                raise RuntimeError(f"No se pudo leer el tamaño de pantalla de {serial}")
            self._sizes[serial] = tuple(map(int, sizes[-1]))
        return self._sizes[serial]

    # Entrada: toques, teclas y texto

    def _shell_for(self, serial):
        with self._lock:
            if serial not in self._shells:
                self._shells[serial] = PersistentShell(self.base_cmd(serial))
            return self._shells[serial]

    def send(self, serial, command):
        """Orden de shell por la sesión abierta del teléfono, sin esperar respuesta."""
        self._shell_for(serial).send(command)

    def input(self, serial, command):
        self.send(serial, "input " + command)

    def has_adbkeyboard(self, serial):
        if serial not in self._adbkeyboard:
            out = self.shell(serial, "pm list packages com.android.adbkeyboard")
            self._adbkeyboard[serial] = "com.android.adbkeyboard" in out
        return self._adbkeyboard[serial]

    def text_commands(self, serial, text):
        """Órdenes de shell que escriben el texto. `input text` solo acepta ASCII; para tildes y
        emojis hace falta ADBKeyBoard activo."""
        if text.isascii():
            commands = []
            for i, line in enumerate(text.split("\n")):
                if i:
                    commands.append("input keyevent 66")
                if line:
                    escaped = line.replace("'", "'\\''").replace(" ", "%s")
                    commands.append(f"input text '{escaped}'")
            return commands
        if self.has_adbkeyboard(serial):
            b64 = base64.b64encode(text.encode("utf-8")).decode()
            return [f"am broadcast -a ADB_INPUT_B64 --es msg {b64}"]
        raise ValueError("el texto tiene tildes o emojis: instala ADBKeyBoard en el teléfono "
                         "y elígelo como teclado")

    def type_text(self, serial, text):
        for command in self.text_commands(serial, text):
            self.send(serial, command)
        return "ok" if text.isascii() else "ok (ADBKeyBoard)"

    # Conexión

    def connect(self, address):
        return self.run(["connect", address], timeout=15)[1]

    def disconnect(self, address):
        return self.run(["disconnect", address], timeout=10)[1]

    def pair(self, address, code):
        return self.run(["pair", address, code], timeout=30)[1]

    def wifi_ip(self, serial):
        out = self.shell(serial, "ip -f inet addr show wlan0")
        m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)", out)
        if not m:
            m = re.search(r"src (\d+\.\d+\.\d+\.\d+)", self.shell(serial, "ip route"))
        return m.group(1) if m else None

    def mdns_services(self):
        _, out = self.run(["mdns", "services"], timeout=10)
        return re.findall(r"^(\S+)\s+\S+\s+(\d+\.\d+\.\d+\.\d+:\d+)", out, re.M)

    # Interfaz del teléfono

    def ui_dump(self, serial):
        # Una sesión de accesibilidad por teléfono; nunca mezclar los dos lectores.
        with self._lock:
            lock = self._ui_locks.setdefault(serial, threading.RLock())
        with lock:
            if serial in self._ui_clients:
                return self._ui_dump_live(serial)
            try:
                return self._ui_dump_native(serial)
            except RuntimeError as error:
                reason = str(error).lower()
                if not ("could not get idle state" in reason or
                        "already registered" in reason or
                        reason == "uiautomator no pudo leer la pantalla"):
                    raise
                return self._ui_dump_live(serial)

    def _ui_dump_live(self, serial):
        """Jerarquía nueva sin exigir que las animaciones terminen (UIAutomator2)."""
        try:
            import adbutils
            import uiautomator2
        except ImportError as error:
            raise RuntimeError("Android no alcanza el estado de reposo. Instala las dependencias "
                               "de requirements.txt para habilitar el lector de interfaz en movimiento.") from error
        last_error = None
        # Dos intentos: si el cliente guardado quedó roto (el teléfono se desconectó, se reinició o
        # cambió de servidor adb), se descarta y se abre uno nuevo en vez de fallar para siempre.
        for _ in range(2):
            try:
                client = self._ui_clients.get(serial)
                if client is None:
                    device = adbutils.AdbClient(host="127.0.0.1", port=self.owner.get(serial, self.port)).device(serial=serial)
                    client = uiautomator2.connect(device)
                    self._ui_clients[serial] = client
                    client.jsonrpc.setConfigurator({"waitForIdleTimeout": 0, "waitForSelectorTimeout": 0})
                xml = client.dump_hierarchy(compressed=True)
                root = ElementTree.fromstring(xml)
                if root.tag != "hierarchy" or root.find("node") is None:
                    raise RuntimeError("Android devolvió una jerarquía vacía")
                return xml
            except Exception as error:
                last_error = error
                self._drop_ui_client(serial)
        raise RuntimeError(f"no se pudo leer una interfaz actual: {last_error}") from last_error

    def _drop_ui_client(self, serial):
        client = self._ui_clients.pop(serial, None)
        if client is not None:
            try:
                client.stop_uiautomator(wait=False)
            except Exception:
                pass

    def forget(self, serial):
        """El teléfono se desconectó: olvidar su estado guardado para empezar limpio al volver."""
        with self._lock:
            shell = self._shells.pop(serial, None)
            self._sizes.pop(serial, None)
            self._adbkeyboard.pop(serial, None)
            client = self._ui_clients.pop(serial, None)
        if shell:
            shell.close()
        if client is not None:
            try:
                client.stop_uiautomator(wait=False)
            except Exception:
                pass

    def _ui_dump_native(self, serial):
        # Un nombre por lectura evita reutilizar una pantalla vieja si falla uiautomator,
        # y evita que las lecturas simultáneas de la ventana y un script se pisen.
        remote = f"/sdcard/orq_ui_{uuid.uuid4().hex}.xml"
        try:
            code, out = self.run(["shell", f"uiautomator dump --compressed {remote}"], serial, timeout=40)
            if code != 0 or "ERROR:" in out:
                raise RuntimeError(out or "uiautomator no pudo leer la pantalla")
            xml = self.shell(serial, f"cat {remote}")
            if "<hierarchy" not in xml:
                raise RuntimeError(out or "uiautomator no devolvió una interfaz nueva")
            return xml
        finally:
            try:
                self.run(["shell", f"rm -f {remote}"], serial, timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                pass

    def app_forwards(self):
        """[(serie, puerto local, destino)] de los túneles `adb forward` que abre este programa en sus
        servidores adb: video de las pantallas (scrcpy) y lector de pantalla (uiautomator2)."""
        found = []
        for port in self.ports:
            try:
                listing = host_request(port, "host:list-forward", timeout=5)
            except (OSError, ValueError):
                continue
            for line in listing.splitlines():
                parts = line.split()
                if len(parts) == 3 and (parts[2].startswith(APP_FORWARD_PREFIX) or parts[2] in UI_FORWARD_TARGETS):
                    found.append(tuple(parts))
        return found

    def remove_app_forwards(self):
        """Quita todos esos túneles, también los que quedaron de una ventana cerrada a la fuerza.
        Devuelve cuántos quitó."""
        forwards = self.app_forwards()

        def remove(item):
            serial, local, _ = item
            try:
                return self.run(["forward", "--remove", local], serial, timeout=5)[0] == 0
            except (OSError, subprocess.TimeoutExpired):
                return False
        if not forwards:
            return 0
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=8) as pool:
            return sum(pool.map(remove, forwards))

    def responsive(self):
        """¿Responde el servidor adb principal? (con adb colgado no se intenta nada en los teléfonos)"""
        return is_adb_server(self.fixed_port or self.port)

    def close(self):
        for client in list(self._ui_clients.values()):
            try:
                client.stop_uiautomator(wait=False)
            except Exception:
                pass
        self._ui_clients.clear()
        for shell in self._shells.values():
            shell.close()


def ui_elements(xml_text):
    """Reduce el volcado de uiautomator a lo que sirve para decidir dónde tocar."""
    start = xml_text.find("<hierarchy")
    if start < 0:
        raise RuntimeError("uiautomator no devolvió la interfaz (¿pantalla bloqueada o animación?)")
    root = ElementTree.fromstring(xml_text[start:xml_text.rfind(">") + 1])
    items = []
    for node in root.iter("node"):
        text, desc = node.get("text", ""), node.get("content-desc", "")
        clickable = node.get("clickable") == "true"
        bounds = re.findall(r"\d+", node.get("bounds", ""))
        if not (text or desc or clickable) or len(bounds) != 4:
            continue
        x1, y1, x2, y2 = map(int, bounds)
        item = {
            "texto": text, "descripcion": desc,
            "id": node.get("resource-id", "").split("/")[-1],
            "clase": node.get("class", "").split(".")[-1],
            "tocable": clickable,
            "centro": [(x1 + x2) // 2, (y1 + y2) // 2],
            "limites": [x1, y1, x2, y2],
        }
        # Estado de botones de alternar (me gusta, repost…): solo se anota cuando está activo.
        if node.get("selected") == "true":
            item["seleccionado"] = True
        if node.get("checked") == "true":
            item["marcado"] = True
        items.append(item)
    return items
