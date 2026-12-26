"""Modifier cleanup regression tests for desktop clicks."""
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import screenact


class ModifierCleanupTests(unittest.TestCase):
    def setUp(self):
        # screenact intentionally lazy-loads pyautogui. Keep these unit tests
        # isolated from optional desktop packages on the hosted CI runner.
        fake = types.ModuleType("pyautogui")
        fake.keyDown = Mock()
        fake.keyUp = Mock()
        self.fake_pyautogui = fake
        self.modules_patch = patch.dict(sys.modules, {"pyautogui": fake})
        self.modules_patch.start()
        self.addCleanup(self.modules_patch.stop)

    def test_releases_first_modifier_if_second_keydown_fails(self):
        self.fake_pyautogui.keyDown.side_effect = [None, RuntimeError("injection failed")]
        with patch.object(screenact, "_OS", "windows"):
            with self.assertRaisesRegex(RuntimeError, "injection failed"):
                screenact._hold_keys(["ctrl", "shift"])

        self.assertEqual(
            self.fake_pyautogui.keyDown.call_args_list,
            [call("ctrl"), call("shift")],
        )
        self.fake_pyautogui.keyUp.assert_called_once_with("ctrl")

    def test_no_release_needed_when_first_modifier_fails(self):
        self.fake_pyautogui.keyDown.side_effect = RuntimeError("blocked")
        with patch.object(screenact, "_OS", "windows"):
            with self.assertRaisesRegex(RuntimeError, "blocked"):
                screenact._hold_keys(["ctrl", "shift"])
        self.fake_pyautogui.keyUp.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
