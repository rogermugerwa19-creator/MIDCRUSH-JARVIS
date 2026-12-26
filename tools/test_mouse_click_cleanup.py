"""Mouse click cleanup tests: every press gets a mouse-up attempt."""
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import screenact


class ClickCleanupTests(unittest.TestCase):
    def setUp(self):
        fake = types.ModuleType("pyautogui")
        fake.mouseDown = Mock()
        fake.mouseUp = Mock()
        self.fake = fake
        patcher = patch.dict(sys.modules, {"pyautogui": fake})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_mouse_up_is_attempted_when_mouse_down_raises(self):
        self.fake.mouseDown.side_effect = RuntimeError("input blocked")
        with self.assertRaisesRegex(RuntimeError, "input blocked"):
            screenact._deliver_click("left")
        self.fake.mouseUp.assert_called_once_with(button="left")

    def test_each_click_has_a_matching_release(self):
        with patch.object(screenact.time, "sleep"):
            screenact._deliver_click("right", clicks=3)
        self.assertEqual(self.fake.mouseDown.call_args_list, [
            call(button="right"), call(button="right"), call(button="right")
        ])
        self.assertEqual(self.fake.mouseUp.call_args_list, [
            call(button="right"), call(button="right"), call(button="right")
        ])


if __name__ == "__main__":
    unittest.main(verbosity=2)
