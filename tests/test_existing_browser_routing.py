import unittest
from unittest.mock import patch

from actions import browser_control


class ExistingBrowserRoutingTests(unittest.TestCase):
    def test_publish_click_uses_native_permission_gate(self):
        with patch.object(browser_control._registry, "has", return_value=False), \
             patch.object(browser_control._registry, "get") as get_session, \
             patch.object(browser_control, "_native_desktop_action",
                           return_value="native publish click delivered") as native, \
             patch.object(browser_control, "_request_browser_confirmation",
                           return_value="confirmation pending") as gate:
            result = browser_control.browser_control(
                parameters={
                    "action": "smart_click",
                    "browser": "chrome",
                    "description": "Publish",
                }
            )

        self.assertEqual(result, "confirmation pending")
        gate.assert_called_once()
        native.assert_not_called()
        get_session.assert_not_called()
        self.assertIn("Publish", gate.call_args.kwargs["detail"])
        approved_callback = gate.call_args.kwargs["run"]
        with patch.object(browser_control, "_native_desktop_action",
                          return_value="native publish click delivered") as approved_native:
            approved_result = approved_callback()
        self.assertEqual(approved_result, "native publish click delivered")
        approved_native.assert_called_once()

    def test_interactive_browser_action_uses_desktop_when_no_automation_session(self):
        with patch.object(browser_control._registry, "has", return_value=False), \
             patch.object(browser_control._registry, "get") as get_session, \
             patch.object(browser_control, "_native_desktop_action",
                           return_value="native desktop action") as native:
            result = browser_control.browser_control(
                parameters={
                    "action": "smart_click",
                    "browser": "chrome",
                    "description": "Search",
                }
            )

        self.assertEqual(result, "native desktop action")
        native.assert_called_once()
        get_session.assert_not_called()


if __name__ == "__main__":
    unittest.main()
