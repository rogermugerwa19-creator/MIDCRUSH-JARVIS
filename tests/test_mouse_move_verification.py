import unittest
from types import SimpleNamespace
from unittest.mock import patch

from actions import computer_control


class MouseMoveVerificationTests(unittest.TestCase):
    def test_successful_windows_pointer_readback_is_reported_done(self):
        with patch("core.screenact.move_pointer", return_value=SimpleNamespace(ok=True)):
            result = computer_control._move(420, 260)

        self.assertIn("status=done", result)
        self.assertIn("operation=mouse_move", result)
        self.assertIn("verification=", result)

    def test_failed_pointer_actuation_is_not_reported_done(self):
        with patch("core.screenact.move_pointer", return_value=SimpleNamespace(ok=False, error="off target")):
            result = computer_control._move(420, 260)

        self.assertIn("status=failed", result)
        self.assertNotIn("status=done", result)


if __name__ == "__main__":
    unittest.main()
