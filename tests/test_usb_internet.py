"""Internet por USB: VPN autorizada, Wi-Fi recordado y comprobación HTTP."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import usb_internet
from core.usb_internet import PACKAGE, UsbInternet

# Nunca cerrar los gnirehtet.exe reales del PC durante las pruebas.
_no_kill = mock.patch.object(usb_internet, "kill_relays")


def setUpModule():
    _no_kill.start()


def tearDownModule():
    _no_kill.stop()


class FakeAdb:
    def __init__(self, replies=None):
        self.calls = []
        self.replies = replies or {}

    def run(self, args, serial=None, timeout=30):
        self.calls.append((serial, tuple(args)))
        for key, reply in self.replies.items():
            if key in " ".join(args):
                return reply(serial) if callable(reply) else reply
        if args[:3] == ["shell", "pm", "list"]:
            return 0, f"package:{PACKAGE}"
        return 0, ""


class UsbInternetTests(unittest.TestCase):
    def test_client_start_authorizes_vpn_before_starting(self):
        adb = FakeAdb()
        usb = UsbInternet(adb)
        usb.port = 1234
        usb._start_client("A")
        commands = [" ".join(args) for _, args in adb.calls]
        appops = next(i for i, c in enumerate(commands) if "ACTIVATE_VPN allow" in c)
        start = next(i for i, c in enumerate(commands) if f"{PACKAGE}.START" in c)
        self.assertLess(appops, start)
        self.assertIn("A", usb.clients)

    def test_wifi_off_is_remembered_and_restored_on_close(self):
        adb = FakeAdb()
        usb = UsbInternet(adb)
        self.assertEqual(usb.set_wifi(["A", "B"], False), {"A": None, "B": None})
        self.assertEqual(usb.wifi_off, {"A", "B"})
        usb.set_wifi(["A"], True)
        self.assertEqual(usb.wifi_off, {"B"})
        adb.calls.clear()
        usb.close()
        self.assertIn(("B", ("shell", "svc", "wifi", "enable")), adb.calls)

    def test_dead_tunnel_is_restarted_and_live_one_is_left_alone(self):
        replies = {"reverse --list": lambda s: (0, "UsbFfs localabstract:gnirehtet tcp:1234") if s == "A" else (0, ""),
                   "tun0": (0, "ok")}
        adb = FakeAdb(replies)
        usb = UsbInternet(adb)
        usb.port = 1234
        usb.relay = type("Relay", (), {"poll": lambda self: None})()
        usb.clients = {"A", "B"}
        self.assertEqual(usb.repair(), {"B": None})
        started = [s for s, args in adb.calls if f"{PACKAGE}.START" in " ".join(args)]
        self.assertEqual(started, ["B"])
        self.assertEqual(usb.clients, {"A", "B"})

    def test_close_returns_wifi_to_tunnel_users(self):
        adb = FakeAdb()
        usb = UsbInternet(adb)
        usb.clients = {"A"}
        usb.close()
        self.assertIn(("A", ("shell", "svc", "wifi", "enable")), adb.calls)

    def test_close_also_shuts_tunnels_opened_elsewhere(self):
        # "C" tiene un túnel de otra sesión o de otro programa; "D" no tiene ninguno.
        replies = {"reverse --list": lambda s: (0, "UsbFfs localabstract:gnirehtet tcp:31416") if s == "C" else (0, ""),
                   "tun0": (0, "")}
        adb = FakeAdb(replies)
        usb = UsbInternet(adb)
        usb.clients = {"A"}
        self.assertEqual(usb.close(["A", "C", "D"]), 2)
        stopped = {s for s, args in adb.calls if f"{PACKAGE}.STOP" in " ".join(args)}
        self.assertEqual(stopped, {"A", "C"})
        removed = {s for s, args in adb.calls if args[:2] == ("reverse", "--remove")}
        self.assertEqual(removed, {"A", "C"})
        usb_internet.kill_relays.assert_called()

    def test_close_with_hung_adb_only_closes_pc_side(self):
        adb = FakeAdb()
        usb = UsbInternet(adb)
        usb.clients = {"A"}
        usb_internet.kill_relays.reset_mock()
        self.assertEqual(usb.close(["A"], reach_phones=False), 0)
        self.assertEqual(adb.calls, [])
        usb_internet.kill_relays.assert_called_once()

    def test_check_reports_each_phone(self):
        replies = {"toybox nc": lambda s: (0, "HTTP/1.1 200 OK") if s == "A" else (1, "nc: No route to host")}
        usb = UsbInternet(FakeAdb(replies))
        result = usb.check(["A", "B"])
        self.assertIsNone(result["A"])
        self.assertIn("No route", result["B"])


if __name__ == "__main__":
    unittest.main()
