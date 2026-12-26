"""Read-only diagnostics action regression tests."""
from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from actions import diagnostics


class DiagnosticsTests(unittest.TestCase):
    def test_browser_report_flags_visible_network_error(self):
        view = SimpleNamespace(
            app="chrome.exe",
            title="Google Chrome",
            pid=1234,
            source="uia",
            degraded=False,
            scan_ms=120.0,
            window_rect=(0, 0, 1280, 720),
            bounds=(0, 0, 1280, 720),
            reason="",
            elements=[
                SimpleNamespace(role="text", name="This site can't be reached",
                                 value="", focused=False, protected=False,
                                 enabled=True, interactable=False),
                SimpleNamespace(role="button", name="Reload", value="",
                                 focused=True, protected=False,
                                 enabled=True, interactable=True),
            ],
            windows=[("chrome.exe", "Google Chrome")],
        )
        with patch.object(diagnostics, "_screen_diagnostics",
                          return_value=(["Browser surface: detected",
                                         "Visible browser error indicators: this site can't be reached"], view)), \
             patch.object(diagnostics, "_process_details", return_value=["process ok"]):
            result = diagnostics.diagnostics({"mode": "browser"})
        self.assertIn("Visible browser error indicators", result)
        self.assertIn("Foreground: chrome.exe", result)

    def test_dependency_mode_does_not_scan_desktop(self):
        with patch.object(diagnostics, "_dependencies", return_value=["Mouse: READY"]), \
             patch.object(diagnostics, "_screen_diagnostics") as scan:
            result = diagnostics.diagnostics({"mode": "dependencies"})
        scan.assert_not_called()
        self.assertIn("Mouse: READY", result)

    def test_invalid_mode_is_rejected(self):
        result = diagnostics.diagnostics({"mode": "repair_everything"})
        self.assertIn("status=failed", result)
        self.assertIn("mode must be", result)

    def test_full_report_includes_registered_tool_count(self):
        player = SimpleNamespace(tool_catalog=lambda: [
            {"name": "computer_control"}, {"name": "browser_control"}
        ])
        with patch.object(diagnostics, "_runtime_report",
                          return_value=["Registered tools: 2; browser_control, computer_control"]), \
             patch.object(diagnostics, "_dependencies", return_value=["Mouse: READY"]), \
             patch.object(diagnostics, "_screen_diagnostics",
                          return_value=(["Screen backend: uia"], None)):
            result = diagnostics.diagnostics({"mode": "full"}, player=player)
        self.assertIn("Registered tools: 2", result)
        self.assertIn("Screen backend: uia", result)


if __name__ == "__main__":
    unittest.main()
