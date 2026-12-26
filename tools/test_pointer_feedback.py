"""Tests for the optional, thread-safe GUI pointer-feedback bridge."""
import unittest
import sys
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import pointer_feedback


class PointerFeedbackTests(unittest.TestCase):
    def tearDown(self):
        pointer_feedback.set_dispatcher(None)

    def test_notify_forwards_action_and_details(self):
        dispatch = Mock()
        pointer_feedback.set_dispatcher(dispatch)
        pointer_feedback.notify("target", x=120, y=240, label="Search")
        dispatch.assert_called_once_with(
            "target", {"x": 120, "y": 240, "label": "Search"}
        )

    def test_screenact_mouse_feedback_uses_same_dispatcher(self):
        from core import screenact
        dispatch = Mock()
        pointer_feedback.set_dispatcher(dispatch)
        screenact._pointer_feedback("target", 321, 654, "Browser button")
        dispatch.assert_called_once_with(
            "target", {"x": 321, "y": 654, "label": "Browser button"}
        )

    def test_drag_loop_publishes_intermediate_pointer_positions(self):
        from core import screenact
        import inspect
        source = inspect.getsource(screenact.drag)
        self.assertIn('_pointer_feedback("target", move_x, move_y', source)
        self.assertIn('i % max(1, steps // 8)', source)

    def test_main_window_declares_and_imports_pointer_overlay(self):
        import ast
        window_source = (ROOT / "gui" / "window.py").read_text(encoding="utf-8")
        tree = ast.parse(window_source)
        imported = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "gui.overlays"
            and any(alias.name == "PointerOverlay" for alias in node.names)
            for node in ast.walk(tree)
        )
        self.assertTrue(imported, "MainWindow must import PointerOverlay")
        declared_signal = any(
            isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "_pointer_feedback_sig"
                    for target in node.targets)
            for node in ast.walk(tree)
        )
        self.assertTrue(declared_signal, "MainWindow must declare the Qt feedback signal")

    def test_notify_is_safe_when_window_is_not_registered(self):
        pointer_feedback.set_dispatcher(None)
        pointer_feedback.notify("clear")

    def test_notify_does_not_break_actions_when_window_is_closing(self):
        def closing(*_args):
            raise RuntimeError("wrapped C++ object has been deleted")
        pointer_feedback.set_dispatcher(closing)
        pointer_feedback.notify("click", x=1, y=2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
