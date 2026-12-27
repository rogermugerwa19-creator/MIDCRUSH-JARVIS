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
        with patch("core.screenview.look", return_value=view), \
             patch.object(diagnostics, "_process_details", return_value=["process ok"]):
            result = diagnostics.diagnostics({"mode": "browser"})
        self.assertIn("Visible browser error indicators", result)
        self.assertIn("Foreground: chrome.exe", result)


    def test_browser_mode_checks_extension_even_when_another_app_is_foreground(self):
        view = SimpleNamespace(
            app="python.exe", title="JERVIS", pid=99, source="uia",
            degraded=False, scan_ms=10.0, window_rect=(0, 0, 800, 600),
            bounds=(0, 0, 800, 600), reason="", elements=[], windows=[],
        )
        with patch.object(diagnostics, "_screen_diagnostics",
                          return_value=(["Foreground: python.exe"], view)), \
             patch.object(diagnostics, "_process_details",
                          return_value=["process ok"]), \
             patch.object(diagnostics, "_browser_bridge_report",
                          return_value=["Chrome extension bridge: CONNECTED"]) as bridge:
            result = diagnostics.diagnostics({"mode": "browser"})
        bridge.assert_called_once_with()
        self.assertIn("independently of desktop foreground focus", result)
        self.assertIn("Chrome extension bridge: CONNECTED", result)
        self.assertNotIn("Bring Chrome", result)


    def test_missing_extension_is_optional_and_native_diagnostics_continue(self):
        with patch("core.browser_bridge.BrowserBridge.shared") as shared:
            shared.return_value.status.return_value = {
                "running": True, "connected": False, "error": ""
            }
            rows = diagnostics._browser_bridge_report()
        joined = "\n".join(rows)
        self.assertIn("not a control failure", joined)
        self.assertIn("native Windows screen capture", joined)
        self.assertNotIn("Load the repository browser_extension folder", joined)


    def test_browser_mode_inspects_background_browser_window_without_focus_change(self):
        foreground = SimpleNamespace(
            app="python.exe", title="JERVIS", pid=99, source="self",
            degraded=True, scan_ms=1.0, window_rect=(0, 0, 800, 600),
            bounds=(0, 0, 800, 600), reason="assistant window is in front",
            elements=[], windows=[("chrome.exe", "Browser error - Google Chrome")],
        )
        browser_view = SimpleNamespace(
            app="chrome.exe", title="Browser error - Google Chrome", pid=123,
            source="uia", degraded=False, reason="",
            elements=[
                SimpleNamespace(role="text", name="This site can't be reached",
                                 value="", protected=False),
                SimpleNamespace(role="button", name="Reload", value="",
                                 protected=False),
            ],
        )
        with patch.object(diagnostics, "_screen_diagnostics",
                          return_value=(["Foreground: python.exe"], foreground)), \
             patch.object(diagnostics, "_process_details", return_value=["process ok"]), \
             patch.object(diagnostics, "_browser_process_report",
                          return_value=["chrome: 3 process(es)"]), \
             patch("core.screenview.front_windows",
                   return_value=[(123, "chrome.exe", "Browser error - Google Chrome")]), \
             patch("core.screenview.look", return_value=browser_view) as inspect_window, \
             patch.object(diagnostics, "_browser_bridge_report",
                          return_value=["Optional Chrome DevTools bridge: not connected"]):
            result = diagnostics.diagnostics({"mode": "browser"})
        inspect_window.assert_called_once_with(
            budget_s=2.5, allow_ocr=False, target_pid=123,
            target_title="Browser error - Google Chrome"
        )
        self.assertIn("Visible page error indicators", result)
        self.assertIn("without activating them", result)
        self.assertIn("chrome: 3 process(es)", result)

    def test_browser_control_does_not_use_extension_for_actions(self):
        from actions import browser_control
        self.assertIsNone(browser_control._browser_bridge_action(
            "smart_click", {"description": "Search"}, player=None
        ))

    def test_standard_windows_token_is_reported_as_appropriate_for_normal_control(self):
        import ctypes
        fake_shell32 = SimpleNamespace(IsUserAnAdmin=lambda: 0)
        fake_windll = SimpleNamespace(shell32=fake_shell32)
        with patch.object(diagnostics.platform, "system", return_value="Windows"), \
             patch.object(ctypes, "windll", fake_windll, create=True):
            result = "\n".join(diagnostics._windows_privilege_report())
        self.assertIn("standard (not elevated) token", result)
        self.assertIn("appropriate for normal mouse", result)
        self.assertIn("does not grant browser DOM", result)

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
