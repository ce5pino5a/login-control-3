"""Servidor adb colgado: se detecta, se avisa y se reinicia solo tras varias revisiones."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import adb as adb_mod
from core import controller as ctrl_mod
from core.adb import Adb, AdbHung


class HungServerTests(unittest.TestCase):
    def test_occupied_but_silent_port_is_reported_as_hung(self):
        a = Adb("adb")
        with mock.patch.object(adb_mod, "adb_server_ports", return_value=[]), \
                mock.patch.object(adb_mod, "port_owner", return_value="7104"), \
                mock.patch.object(adb_mod.subprocess, "run") as run:
            with self.assertRaises(AdbHung):
                a.refresh_servers()
            run.assert_not_called()  # nunca lanzar un start-server que se quedaría esperando

    def test_free_port_starts_a_server(self):
        a = Adb("adb")
        with mock.patch.object(adb_mod, "adb_server_ports", return_value=[]), \
                mock.patch.object(adb_mod, "port_owner", return_value=None), \
                mock.patch.object(adb_mod.subprocess, "run") as run:
            self.assertEqual(a.refresh_servers(), [5037])
            self.assertIn("start-server", run.call_args[0][0])

    def test_controller_restarts_after_repeated_hangs(self):
        c = ctrl_mod.Controller.__new__(ctrl_mod.Controller)
        c._servers_checked, c._hung_checks, c.devices = 0, 0, {}
        notices = []
        c.notice = notices.append
        c.adb = mock.Mock()
        c.adb.refresh_servers.side_effect = AdbHung("colgado")
        c.adb.devices.return_value = []
        c.restart_adb = mock.Mock()
        for _ in range(ctrl_mod.HUNG_CHECKS - 1):
            c._servers_checked = 0
            with self.assertRaises(AdbHung):
                c.refresh()
        c.restart_adb.assert_not_called()
        c._servers_checked = 0
        c.refresh()
        c.restart_adb.assert_called_once()
        self.assertTrue(notices)


if __name__ == "__main__":
    unittest.main()
