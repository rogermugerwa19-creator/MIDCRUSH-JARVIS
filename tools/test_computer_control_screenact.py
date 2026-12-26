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

    def test_clipboard_paste_uses_unicode_screenact_input(self):
        with patch.object(screenact, "type_text", return_value=ok("type")) as send:
            result = computer_control._clipboard_paste("Luganda – café 世界")
        send.assert_called_once_with("Luganda – café 世界")
        self.assertIn("Pasted:", result)

    def test_clear_field_refuses_when_no_text_field_is_focused(self):
        from core import screen_agent
        with patch.object(screen_agent, "look", return_value=SimpleNamespace(elements=[])), patch.object(
            screenact, "type_text"
        ) as send:
            result = computer_control._clear_field()
        send.assert_not_called()
        self.assertIn("no contents were changed", result)

    def test_clear_field_targets_only_the_focused_edit_field(self):
        from core import screen_agent, screenview
        field = SimpleNamespace(focused=True, enabled=True, role=screenview.ROLE_EDIT)
        with patch.object(screen_agent, "look", return_value=SimpleNamespace(elements=[field])), patch.object(
            screenact, "type_text", return_value=ok("type")
        ) as send:
            result = computer_control._clear_field()
        send.assert_called_once_with("", target=field, clear_first=True)
        self.assertEqual(result, "Field cleared")

    def test_tool_schema_declares_drag_coordinates_and_duration(self):
        properties = computer_control.TOOL["parameters"]["properties"]
        for key in ("x1", "y1", "x2", "y2", "duration"):
            self.assertIn(key, properties)
        self.assertIn("drag", properties["action"]["description"])

    def test_drag_refuses_missing_coordinates_instead_of_using_origin(self):
        with patch.object(computer_control, "_drag") as drag:
            result = computer_control.computer_control({
                "action": "drag", "x1": 1, "y1": 2, "x2": 30,
            })
        drag.assert_not_called()
        self.assertIn("missing coordinates y2", result)

    def test_drag_duration_is_capped(self):
        with patch.object(computer_control, "_drag", return_value="dragged") as drag:
            computer_control.computer_control({
                "action": "drag", "x1": 1, "y1": 2, "x2": 30, "y2": 40,
                "duration": 1000,
            })
        self.assertEqual(drag.call_args.kwargs, {"duration": 10.0})

    def test_move_refuses_missing_coordinates(self):
        with patch.object(computer_control, "_move") as move:
            result = computer_control.computer_control({"action": "move", "x": 50})
        move.assert_not_called()
        self.assertIn("both x and y", result)

    def test_drag_dispatch_passes_requested_duration(self):
        with patch.object(computer_control, "_drag", return_value="dragged") as drag:
            result = computer_control.computer_control({
                "action": "drag", "x1": 1, "y1": 2, "x2": 30, "y2": 40,
                "duration": 0.8,
            })
        self.assertEqual(result, "dragged")
        self.assertEqual(drag.call_args.args, (1, 2, 30, 40))
        self.assertEqual(drag.call_args.kwargs, {"duration": 0.8})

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
        press.assert_called_once_with("page down", presses=1)

    def test_press_action_exposes_repeat_count(self):
        with patch.object(screenact, "press", return_value=ok("press")) as press:
            result = computer_control.computer_control({
                "action": "press", "key": "tab", "presses": 4,
            })
        press.assert_called_once_with("tab", presses=4)
        self.assertIn("Pressed:", result)
        self.assertIn("presses", computer_control.TOOL["parameters"]["properties"])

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
