"""Internet del PC por USB para dispositivos ADB autorizados."""
import os
import socket
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .adb import NO_WINDOW
from .config import BASE_DIR

PACKAGE = "com.genymobile.gnirehtet"
ACTIVITY = f"{PACKAGE}/.GnirehtetActivity"
TUNNEL = "localabstract:gnirehtet"
TOOLS = Path(BASE_DIR) / "tools" / "gnirehtet" / "gnirehtet-rust-win64"
# Pide una página por HTTP desde el teléfono y devuelve la primera línea de la respuesta.
CHECK_COMMAND = ("(printf 'GET / HTTP/1.0\\r\\nHost: example.com\\r\\n\\r\\n'; sleep 4) "
                 "| toybox nc example.com 80 | head -1")


class UsbInternet:
    def __init__(self, adb):
        self.adb = adb
        self.relay = None
        self.port = None
        self.clients = set()
        self.wifi_off = set()  # teléfonos a los que esta ventana les apagó el Wi-Fi
        self.closed = threading.Event()
        self.lock = threading.Lock()

    def _adb(self, serial, *args, timeout=12):
        code, output = self.adb.run(list(args), serial, timeout=timeout)
        if code != 0 or output.startswith(("Error:", "Failure", "Exception")):
            raise RuntimeError(output or "ADB no completó la operación")
        return output

    def _start_relay(self):
        if self.relay and self.relay.poll() is None:
            return
        executable = TOOLS / "gnirehtet.exe"
        if not executable.is_file() or not (TOOLS / "gnirehtet.apk").is_file():
            raise RuntimeError("Faltan gnirehtet.exe y gnirehtet.apk en tools/gnirehtet.")
        with socket.socket() as reserve:
            reserve.bind(("127.0.0.1", 0))
            self.port = reserve.getsockname()[1]
        self.relay = subprocess.Popen(
            [str(executable), "relay", "-p", str(self.port)],
            cwd=TOOLS, creationflags=NO_WINDOW,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + 3
        while not self.closed.is_set() and self.relay.poll() is None and time.monotonic() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=.2):
                    return
            except OSError:
                self.closed.wait(.1)
        self._stop_relay()
        raise RuntimeError("No se pudo iniciar el puente de Internet USB.")

    def _start_client(self, serial):
        packages = self._adb(serial, "shell", "pm", "list", "packages", PACKAGE)
        if f"package:{PACKAGE}" not in packages.splitlines():
            self._adb(serial, "install", "-r", str(TOOLS / "gnirehtet.apk"), timeout=60)
        # Autoriza la VPN de gnirehtet sin el aviso en pantalla de cada teléfono.
        self.adb.run(["shell", "appops", "set", PACKAGE, "ACTIVATE_VPN", "allow"], serial, timeout=10)
        with self.lock:
            if self.closed.is_set():
                return
            self._adb(serial, "reverse", TUNNEL, f"tcp:{self.port}")
            try:
                self._adb(serial, "shell", "am", "start", "-a", f"{PACKAGE}.START", "-n", ACTIVITY)
            except Exception:
                self.adb.run(["reverse", "--remove", TUNNEL], serial, timeout=3)
                raise
            self.clients.add(serial)

    def _stop_client(self, serial):
        for args in (["shell", "am", "start", "-a", f"{PACKAGE}.STOP", "-n", ACTIVITY],
                     ["reverse", "--remove", TUNNEL]):
            try:
                self.adb.run(args, serial, timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                pass

    def _stop_relay(self):
        if self.relay and self.relay.poll() is None:
            self.relay.terminate()
        self.relay = None

    def reconcile(self, serials, enabled, force=False):
        present = set(serials)
        if self.closed.is_set():
            return {}
        if not enabled:
            with self.lock:
                active = self.clients & present
                self.clients.clear()
                self._stop_relay()
            if active:
                with ThreadPoolExecutor(max_workers=8) as pool:
                    list(pool.map(self._stop_client, active))
            return {}
        with self.lock:
            self.clients.intersection_update(present)
            if not present:
                self._stop_relay()
                return {}
            if not self.relay or self.relay.poll() is not None:
                self.clients.clear()
            self._start_relay()
            waiting = present if force else present - self.clients
        results = {}
        for serial in sorted(waiting):
            if self.closed.is_set():
                break
            try:
                self._start_client(serial)
            except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
                results[serial] = str(error)
            else:
                results[serial] = None
        return results

    # Wi-Fi y comprobación

    def set_wifi(self, serials, on):
        """Enciende o apaga el Wi-Fi. Con el Wi-Fi apagado, todo el tráfico sale por el cable."""
        def one(serial):
            self._adb(serial, "shell", "svc", "wifi", "enable" if on else "disable")
            if on:
                self.wifi_off.discard(serial)
            else:
                self.wifi_off.add(serial)
        return self._each(serials, one)

    def check(self, serials):
        """Prueba HTTP real desde cada teléfono (gnirehtet no deja pasar ping).
        Devuelve {serie: None si navega, o el motivo}."""
        def one(serial):
            code, out = self.adb.run(["shell", CHECK_COMMAND], serial, timeout=20)
            first = out.strip().splitlines()[0] if out.strip() else ""
            if " 200 " in first or " 30" in first:
                return None
            raise RuntimeError(first or "sin respuesta de internet")
        return self._each(serials, one)

    def _each(self, serials, fn):
        def wrap(serial):
            try:
                return serial, fn(serial)
            except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
                return serial, str(error)
        with ThreadPoolExecutor(max_workers=8) as pool:
            return dict(pool.map(wrap, serials))

    def repair(self):
        """Revisa los túneles que se dan por activos y vuelve a levantar los caídos
        (teléfono reconectado, app de gnirehtet cerrada, adb reiniciado…). Devuelve {serie: error o None}."""
        with self.lock:
            if self.closed.is_set() or not self.clients:
                return {}
            if not self.relay or self.relay.poll() is not None:
                dead = set(self.clients)  # sin puente no hay túnel que valga
                self.clients.clear()
                self._start_relay()
            else:
                dead = None
            active = set(self.clients)

        def alive(serial):
            _, out = self.adb.run(["reverse", "--list"], serial, timeout=5)
            if "localabstract:gnirehtet" not in out:
                return False
            _, tun = self.adb.run(["shell", "ip addr show tun0 >/dev/null 2>&1 && echo ok"], serial, timeout=8)
            return tun.strip() == "ok"

        if dead is None:
            states = self._each(active, lambda s: None if alive(s) else "caído")
            dead = {s for s, problem in states.items() if problem}
        results = {}
        for serial in sorted(dead):
            if self.closed.is_set():
                break
            with self.lock:
                self.clients.discard(serial)
            try:
                self._start_client(serial)
                results[serial] = None
            except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
                results[serial] = str(error)
        return results

    def _has_tunnel(self, serial):
        """¿Tiene el teléfono un túnel de gnirehtet abierto? (por esta ventana, otra anterior u otro programa)"""
        try:
            _, out = self.adb.run(["reverse", "--list"], serial, timeout=4)
            if TUNNEL in out:
                return True
            _, tun = self.adb.run(["shell", "ip addr show tun0 >/dev/null 2>&1 && echo ok"], serial, timeout=5)
            return tun.strip() == "ok"
        except (OSError, subprocess.TimeoutExpired):
            return False

    def close(self, serials=(), reach_phones=True):
        """Al cerrar la ventana: corta TODOS los túneles de gnirehtet, no solo los abiertos aquí.

        serials: teléfonos conectados ahora; en cada uno se cierra el túnel que tenga (también los de una
        sesión anterior o de otro programa) y se le devuelve el Wi-Fi para que no quede sin internet.
        reach_phones=False (adb colgado): solo se cierran los puentes del PC.
        Devuelve cuántos túneles se cerraron en los teléfonos."""
        self.closed.set()
        with self.lock:
            active = self.clients.copy()
            self.clients.clear()
            self._stop_relay()
        closed = 0
        if reach_phones:
            candidates = set(serials) | active | self.wifi_off

            def shut(serial):
                if not (serial in active or serial in self.wifi_off or self._has_tunnel(serial)):
                    return False
                self._stop_client(serial)
                # Sin el puente no hay internet por el cable: devolver el Wi-Fi.
                try:
                    self.adb.run(["shell", "svc", "wifi", "enable"], serial, timeout=5)
                except (OSError, subprocess.TimeoutExpired):
                    pass
                return True
            if candidates:
                with ThreadPoolExecutor(max_workers=8) as pool:
                    closed = sum(pool.map(shut, candidates))
        kill_relays()
        return closed


def kill_relays():
    """Cierra todos los puentes gnirehtet.exe del PC: el de esta ventana, los que quedaron de una
    ventana cerrada a la fuerza y los abiertos a mano. Sin puente no queda ningún túnel vivo."""
    if os.name != "nt":
        return
    try:
        subprocess.run(["taskkill", "/F", "/T", "/IM", "gnirehtet.exe"], capture_output=True, timeout=10,
                       creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        pass
