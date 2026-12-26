import unittest
from types import SimpleNamespace
from unittest.mock import patch

from actions import computer_control


class DesktopDiagnosticsTests(unittest.TestCase):
    def test_reports_foreground_accessibility_and_window_health(self):
        view = SimpleNamespace(
            os_name="windows",
            app="chrome.exe",
            title="ChatGPT - Google Chrome",
            pid=123,
            source="uia",
            degraded=False,
            reason="",
            elements=[
                SimpleNamespace(role="button", enabled=True, focused=False),
                SimpleNamespace(role="edit", enabled=True, focused=True),
                SimpleNamespace(role="text", enabled=True, focused=False),
            ],
            windows=[("chrome.exe", "ChatGPT - Google Chrome"),
                     ("notepad.exe", "Notes")],
        )
        with patch("core.screenview.look", return_value=view):
            result = computer_control._desktop_diagnostics()
        self.assertIn("foreground=chrome.exe", result)
        self.assertIn("screen_reader=uia", result)
        self.assertIn("controls=3", result)
        self.assertIn("actionable_controls=2", result)
        self.assertIn("focused_controls=1", result)
        self.assertIn("notepad.exe: Notes", result)

    def test_reports_screen_reader_degradation_reason(self):
        view = SimpleNamespace(
            os_name="windows", app="notepad.exe", title="Notes", pid=456,
            source="none", degraded=True, reason="UI Automation timed out",
            elements=[], windows=[],
        )
        with patch("core.screenview.look", return_value=view):
            result = computer_control._desktop_diagnostics()
        self.assertIn("degraded=True", result)
        self.assertIn("UI Automation timed out", result)


if __name__ == "__main__":
    unittest.main()
