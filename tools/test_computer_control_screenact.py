"""The public computer_control input actions must use the shared screen layer."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import computer_control
from core import screenact


def ok(action="test"):
    return SimpleNamespace(ok=True, action=action, warnings=[], error="")


class ComputerControlScreenactTests(unittest.TestCase):
    def test_type_uses_unicode_screenact_typing(self):
        with patch.object(screenact, "type_text", return_value=ok("type")) as send:
            result = computer_control._type("Hello 世界")
        send.assert_called_once_with("Hello 世界")
        self.assertIn("Typed:", result)

    def test_smart_type_does_not_clear_an_unnamed_window(self):
        from core import screen_agent
        with patch.object(screen_agent, "look", return_value=SimpleNamespace(elements=[])), patch.object(
            screenact, "type_text", return_value=ok("type")
        ) as send:
            result = computer_control._smart_type("replace me", clear_first=True)
        send.assert_called_once_with("replace me", target=None, clear_first=False)
        self.assertIn("left intact", result)

    def test_smart_type_clears_only_an_identified_focused_field(self):
        from core import screen_agent, screenview
        field = SimpleNamespace(
            focused=True, enabled=True, role=screenview.ROLE_EDIT,
        )
        view = SimpleNamespace(elements=[field])
        with patch.object(screen_agent, "look", return_value=view), patch.object(
            screenact, "type_text", return_value=ok("type")
        ) as send:
            result = computer_control._smart_type("replacement", clear_first=True)
        send.assert_called_once_with("replacement", target=field, clear_first=True)
        self.assertIn("Smart-typed:", result)

    def test_click_uses_guarded_coordinate_target(self):
        with patch.object(screenact, "click", return_value=ok("click")) as click:
            result = computer_control._click(120, 240, "right", 2)
        target = click.call_args.args[0]
        self.assertIsInstance(target, screenact.Point)
        self.assertEqual((target.x, target.y), (120, 240))
        self.assertEqual(click.call_args.kwargs, {"button": "right", "clicks": 2})
        self.assertIn("Double-clicked", result)

    def test_hotkey_uses_shared_chord_dispatch(self):
        with patch.object(screenact, "press", return_value=ok("press")) as press:
            computer_control._hotkey("ctrl", "shift", "n")
        press.assert_called_once_with("ctrl+shift+n")

    def test_press_uses_shared_keyboard_dispatch(self):
        with patch.object(screenact, "press", return_value=ok("press")) as press:
            computer_control._press("page down")
        press.assert_called_once_with("page down")

    def test_scroll_uses_platform_correct_wheel(self):
        with patch.object(screenact, "scroll", return_value=ok("scroll")) as scroll:
            computer_control._scroll("right", 5)
        scroll.assert_called_once_with(direction="right", amount=5)

    def test_move_uses_guarded_hover(self):
        with patch.object(screenact, "hover", return_value=ok("hover")) as hover:
            computer_control._move(20, 30)
        target = hover.call_args.args[0]
        self.assertEqual((target.x, target.y), (20, 30))

    def test_drag_uses_release_safe_screenact_path(self):
        with patch.object(screenact, "drag", return_value=ok("drag")) as drag:
            computer_control._drag(1, 2, 30, 40, duration=0.7)
        start, end = drag.call_args.args
        self.assertEqual((start.x, start.y), (1, 2))
        self.assertEqual((end.x, end.y), (30, 40))
        self.assertEqual(drag.call_args.kwargs, {"duration": 0.7})


if __name__ == "__main__":
    unittest.main(verbosity=2)
