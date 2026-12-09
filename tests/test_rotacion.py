"""Bloqueo de rotación: vertical fija al bloquear, rotación automática al liberar."""
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.controller import Controller


def fake_controller(fail=()):
    calls = []

    def shell_checked(serial, command):
        if serial in fail:
            raise RuntimeError("la orden no llegó")
        calls.append((serial, command))
        return ""

    ctrl = types.SimpleNamespace(adb=types.SimpleNamespace(shell_checked=shell_checked))
    ctrl.each = lambda serials, fn: Controller.each(ctrl, serials, fn)
    return ctrl, calls


class RotationLockTests(unittest.TestCase):
    def test_lock_sets_portrait_and_disables_auto_rotation(self):
        ctrl, calls = fake_controller()
        Controller.set_rotation_lock(ctrl, ["A", "B"], True)
        self.assertEqual({s for s, _ in calls}, {"A", "B"})
        for _, command in calls:
            self.assertIn("accelerometer_rotation 0", command)
            self.assertIn("user_rotation 0", command)

    def test_unlock_enables_auto_rotation(self):
        ctrl, calls = fake_controller()
        Controller.set_rotation_lock(ctrl, ["A"], False)
        self.assertEqual(calls, [("A", "settings put system accelerometer_rotation 1")])

    def test_failed_phone_is_reported(self):
        ctrl, _ = fake_controller(fail={"B"})
        result = Controller.set_rotation_lock(ctrl, ["A", "B"], True)
        self.assertEqual(result["A"], "")
        self.assertTrue(result["B"].startswith("error:"))


if __name__ == "__main__":
    unittest.main()
