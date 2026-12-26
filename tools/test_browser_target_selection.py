"""Regression tests for visible-control routing in the user's existing browser."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import browser_control


class ExistingBrowserRoutingTests(unittest.TestCase):
    def test_smart_click_uses_visible_label_through_shared_screen_agent(self):
        with patch("core.screenact.focus_app", return_value=SimpleNamespace(ok=True, error="")), patch(
            "actions.computer_control.computer_control", return_value="status=done action=screen_click"
        ) as desktop:
            result = browser_control._native_desktop_action(
                "smart_click", {"description": "New Post"}, "chrome"
            )
        self.assertIn("status=done", result)
        self.assertEqual(
            desktop.call_args.kwargs["parameters"],
            {"action": "screen_click", "target_app": "chrome", "description": "New Post"},
        )

    def test_css_selector_is_refused_for_the_users_ordinary_browser(self):
        with patch("core.screenact.focus_app", return_value=SimpleNamespace(ok=True, error="")), patch(
            "actions.computer_control.computer_control"
        ) as desktop:
            result = browser_control._native_desktop_action(
                "click", {"selector": "#publish", "description": "Publish"}, "chrome"
            )
        desktop.assert_not_called()
        self.assertIn("CSS selectors cannot target", result)

    def test_smart_type_requires_a_visible_field_description(self):
        with patch("core.screenact.focus_app", return_value=SimpleNamespace(ok=True, error="")), patch(
            "actions.computer_control.computer_control"
        ) as desktop:
            result = browser_control._native_desktop_action(
                "smart_type", {"text": "hello"}, "chrome"
            )
        desktop.assert_not_called()
        self.assertIn("supply the visible field label", result)

    def test_smart_type_clicks_named_field_before_typing(self):
        calls = []
        def desktop(**kwargs):
            calls.append(kwargs["parameters"])
            return "status=done action=screen_click" if len(calls) == 1 else "status=done action=smart_type"

        with patch("core.screenact.focus_app", return_value=SimpleNamespace(ok=True, error="")), patch(
            "actions.computer_control.computer_control", side_effect=desktop
        ):
            result = browser_control._native_desktop_action(
                "smart_type",
                {"description": "Search", "text": "Central Cee", "clear_first": True},
                "chrome",
            )
        self.assertIn("status=done", result)
        self.assertEqual(calls[0]["action"], "screen_click")
        self.assertEqual(calls[0]["description"], "Search")
        self.assertEqual(calls[1]["action"], "smart_type")
        self.assertEqual(calls[1]["text"], "Central Cee")
        self.assertTrue(calls[1]["clear_first"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
