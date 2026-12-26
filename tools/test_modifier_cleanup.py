"""Modifier cleanup regression tests for desktop clicks."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import screenact


class ModifierCleanupTests(unittest.TestCase):
    def test_releases_first_modifier_if_second_keydown_fails(self):
        with patch.object(screenact, "_OS", "windows"), patch.object(
            screenact.pyautogui, "keyDown", side_effect=[None, RuntimeError("injection failed")]
        ) as down, patch.object(screenact.pyautogui, "keyUp") as up:
            with self.assertRaisesRegex(RuntimeError, "injection failed"):
                screenact._hold_keys(["ctrl", "shift"])

        self.assertEqual(down.call_args_list, [call("ctrl"), call("shift")])
        up.assert_called_once_with("ctrl")

    def test_no_release_needed_when_first_modifier_fails(self):
        with patch.object(screenact, "_OS", "windows"), patch.object(
            screenact.pyautogui, "keyDown", side_effect=RuntimeError("blocked")
        ), patch.object(screenact.pyautogui, "keyUp") as up:
            with self.assertRaisesRegex(RuntimeError, "blocked"):
                screenact._hold_keys(["ctrl", "shift"])
        up.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
