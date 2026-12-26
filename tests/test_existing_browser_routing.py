import unittest
from unittest.mock import patch

from actions import browser_control


class ExistingBrowserRoutingTests(unittest.TestCase):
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
