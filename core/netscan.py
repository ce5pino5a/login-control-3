"""Busca teléfonos con ADB por Wi-Fi en la red local."""
import re
import socket
import subprocess
from concurrent.futures import ThreadPoolExecutor

from .adb import NO_WINDOW


def local_ipv4():
    # Un socket UDP "conectado" revela la IP de salida sin enviar ningún paquete.
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def arp_ips():
    out = subprocess.run(["arp", "-a"], capture_output=True, creationflags=NO_WINDOW).stdout
    ips = set(re.findall(r"\b(\d+\.\d+\.\d+\.\d+)\b", out.decode("utf-8", "replace")))
    return sorted(ip for ip in ips if not ip.endswith(".255") and int(ip.split(".")[0]) < 224)


def port_open(ip, port, timeout):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        return s.connect_ex((ip, port)) == 0


def scan(port=5555, timeout=0.4):
    """Prueba primero las IP de la tabla ARP y luego el resto de la subred /24. Devuelve (mi_ip, encontradas)."""
    me = local_ipv4()
    base = me.rsplit(".", 1)[0]
    arp = [ip for ip in arp_ips() if ip.startswith(base + ".") and ip != me]
    rest = [f"{base}.{i}" for i in range(1, 255) if f"{base}.{i}" not in arp and f"{base}.{i}" != me]
    ordered = arp + rest
    with ThreadPoolExecutor(128) as ex:
        results = list(ex.map(lambda ip: port_open(ip, port, timeout), ordered))
    return me, [ip for ip, ok in zip(ordered, results) if ok]
