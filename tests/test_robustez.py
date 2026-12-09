"""Robustez ante desconexiones y cierres: historial, lector de interfaz y órdenes que no llegan."""
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import adb as adb_mod
from core.adb import Adb
from core.motor import Telefono
from core.script_store import RunHistory


class HistoryTests(unittest.TestCase):
    def test_orphan_run_is_shown_as_interrupted(self):
        with tempfile.TemporaryDirectory() as root:
            folder = os.path.join(root, "20260101_000000_abcd1234")
            os.makedirs(folder)
            with open(os.path.join(folder, "ejecucion.json"), "w", encoding="utf-8") as f:
                json.dump({"id": "20260101_000000_abcd1234", "estado": "en curso"}, f)
            [row] = RunHistory.list(root)
            self.assertEqual(row["estado"], "interrumpida")
            with open(os.path.join(folder, "ejecucion.json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f)["estado"], "interrumpida")

    def test_live_run_stays_in_progress_until_it_ends(self):
        with tempfile.TemporaryDirectory() as root:
            history = RunHistory(root, {"script": "x.py"})
            self.assertEqual(RunHistory.list(root)[0]["estado"], "en curso")
            history.save(estado="terminada", fin="ahora")
            self.assertEqual(RunHistory.list(root)[0]["estado"], "terminada")


def completed(code=0, out=b"", err=b""):
    return subprocess.CompletedProcess([], code, out, err)


class ShellTests(unittest.TestCase):
    def setUp(self):
        self.adb = Adb("adb")

    def test_disconnected_phone_raises(self):
        self.adb._exec = lambda *a, **k: completed(1, err=b"adb.exe: device 'X' not found")
        with self.assertRaisesRegex(RuntimeError, "no llegó"):
            self.adb.shell_checked("X", "input tap 1 1")

    def test_remote_command_error_is_not_a_transport_error(self):
        self.adb._exec = lambda *a, **k: completed(1, out=b"salida", err=b"Error: Unknown command")
        self.assertEqual(self.adb.shell_checked("X", "input foo"), "salida")

    def test_script_actions_use_checked_shell(self):
        calls = []
        fake_adb = types.SimpleNamespace(shell=lambda *a: calls.append(("shell", a)),
                                         shell_checked=lambda *a: calls.append(("checked", a)))
        ctrl = types.SimpleNamespace(adb=fake_adb, label=lambda s: s)
        run = types.SimpleNamespace(stop=types.SimpleNamespace(is_set=lambda: False), emit=lambda *a: None)
        Telefono(ctrl, "X", {}, run)._shell("input tap 1 2")
        self.assertEqual(calls, [("checked", ("X", "input tap 1 2"))])


class UiClientTests(unittest.TestCase):
    def test_broken_client_is_replaced(self):
        created = []

        class Client:
            def __init__(self, ok):
                self.ok = ok
                self.jsonrpc = types.SimpleNamespace(setConfigurator=lambda cfg: None)
                created.append(self)

            def dump_hierarchy(self, compressed=True):
                if not self.ok:
                    raise ConnectionError("uiautomator murió")
                return '<hierarchy><node text="hola"/></hierarchy>'

            def stop_uiautomator(self, wait=False):
                pass

        fake_u2 = types.ModuleType("uiautomator2")
        fake_u2.connect = lambda device: Client(ok=True)
        fake_adbutils = types.ModuleType("adbutils")
        fake_adbutils.AdbClient = lambda **k: types.SimpleNamespace(device=lambda serial: serial)
        saved = {m: sys.modules.get(m) for m in ("uiautomator2", "adbutils")}
        sys.modules.update(uiautomator2=fake_u2, adbutils=fake_adbutils)
        try:
            adb = Adb("adb")
            adb._ui_clients["X"] = Client(ok=False)  # cliente viejo, roto tras una reconexión
            self.assertIn("hola", adb._ui_dump_live("X"))
            self.assertTrue(adb._ui_clients["X"].ok)
        finally:
            for name, module in saved.items():
                if module is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = module

    def test_disconnected_phone_state_is_forgotten(self):
        adb = Adb("adb")
        adb.ports = [5037]
        adb._sizes = {"X": (1, 2), "Y": (1, 2)}
        listing = "X\tdevice model:A\n"
        original = adb_mod.host_request
        adb_mod.host_request = lambda port, req, timeout=3: listing
        try:
            adb.devices()
        finally:
            adb_mod.host_request = original
        self.assertEqual(set(adb._sizes), {"X"})


class ForwardCleanupTests(unittest.TestCase):
    def test_only_this_programs_forwards_are_removed(self):
        listing = ("A tcp:5001 localabstract:scrcpy_1a2b3c4d\n"
                   "A tcp:5002 tcp:9008\n"
                   "B tcp:5003 localabstract:otra_app\n"
                   "B tcp:5004 localabstract:scrcpy_99999999\n")
        adb = Adb("adb")
        adb.ports = [5037]
        removed = []
        adb.run = lambda args, serial=None, timeout=30: (removed.append((serial, args[-1])), (0, ""))[1]
        original = adb_mod.host_request
        adb_mod.host_request = lambda port, req, timeout=3: listing if req == "host:list-forward" else ""
        try:
            self.assertEqual(adb.remove_app_forwards(), 3)
        finally:
            adb_mod.host_request = original
        self.assertEqual(sorted(removed), [("A", "tcp:5001"), ("A", "tcp:5002"), ("B", "tcp:5004")])


if __name__ == "__main__":
    unittest.main()
