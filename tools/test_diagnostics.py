"""Read-only diagnostics action regression tests."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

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
        with patch("core.computer_use.with_app_permission",
                   side_effect=lambda **kwargs: kwargs["run"]()), \
             patch("core.screenview.front_windows",
                   return_value=[(1234, "chrome.exe", "Google Chrome")]), \
             patch("core.screenview.look", return_value=view), \
             patch.object(diagnostics, "_process_details", return_value=["process ok"]):
            result = diagnostics.diagnostics({
                "mode": "browser", "target_app": "chrome.exe"
            })
        self.assertIn("Visible browser error indicators", result)
        self.assertIn("Inspected app: chrome.exe", result)


    def test_browser_debug_is_native_only_even_when_jervis_is_foreground(self):
        view = SimpleNamespace(
            app="python.exe", title="JERVIS", pid=99, source="uia",
            degraded=False, scan_ms=10.0, window_rect=(0, 0, 800, 600),
            bounds=(0, 0, 800, 600), reason="", elements=[], windows=[],
        )
        with patch("core.computer_use.with_app_permission",
                   side_effect=lambda **kwargs: kwargs["run"]()), \
             patch.object(diagnostics, "_screen_diagnostics",
                          return_value=(["Foreground: python.exe"], view)), \
             patch.object(diagnostics, "_process_details",
                          return_value=["process ok"]), \
             patch.object(diagnostics, "_browser_bridge_report") as bridge:
            result = diagnostics.diagnostics({"mode": "browser_debug"})
        bridge.assert_not_called()
        self.assertIn("Explicit browser-debug command", result)
        self.assertIn("No browser extension or extension bridge was contacted", result)
        self.assertNotIn("Bring Chrome", result)


    def test_explicit_browser_debug_mode_runs_without_app_permission_prompt(self):
        with patch.object(diagnostics, "_diagnostics_unchecked",
                          return_value="browser debug report") as build, \
             patch("core.computer_use.with_app_permission") as gate:
            result = diagnostics.diagnostics({"mode": "browser_debug"})
        self.assertEqual(result, "browser debug report")
        gate.assert_not_called()
        self.assertEqual(build.call_args.kwargs["approved_app"], "")

    def test_browser_debug_inspects_browser_windows_without_extension(self):
        view = SimpleNamespace(
            app="python.exe", title="JERVIS", pid=99, source="self",
            degraded=False, scan_ms=1.0, window_rect=(0, 0, 800, 600),
            bounds=(0, 0, 800, 600), reason="", elements=[], windows=[],
        )
        with patch.object(diagnostics, "_screen_diagnostics",
                          return_value=(["Foreground: python.exe"], view)), \
             patch.object(diagnostics, "_process_details", return_value=["process ok"]), \
             patch.object(diagnostics, "_browser_process_report",
                          return_value=["chrome: 2 process(es)"]), \
             patch.object(diagnostics, "_browser_window_report",
                          return_value=["Chrome window inspected without focus change"]), \
             patch.object(diagnostics, "_browser_bridge_report") as bridge:
            result = diagnostics._diagnostics_unchecked({"mode": "browser_debug"})
        bridge.assert_not_called()
        self.assertIn("Explicit browser-debug command", result)
        self.assertIn("Chrome window inspected without focus change", result)
        self.assertIn("No browser extension or extension bridge was contacted", result)
        self.assertIn("no clicks, typing, navigation", result)


    def test_app_debug_reports_generic_desktop_errors_without_extension(self):
        view = SimpleNamespace(
            app="notepad.exe", title="Untitled - Notepad", pid=222,
            source="uia", degraded=False, scan_ms=12.0,
            window_rect=(0, 0, 900, 700), bounds=(0, 0, 1920, 1080),
            reason="", elements=[
                SimpleNamespace(role="text", name="The application is not responding",
                                 value="", focused=False, protected=False,
                                 enabled=True, interactable=False),
                SimpleNamespace(role="button", name="Wait for the program to respond",
                                 value="", focused=True, protected=False,
                                 enabled=True, interactable=True),
            ], windows=[("notepad.exe", "Untitled - Notepad")],
        )
        with patch("core.computer_use.with_app_permission",
                   side_effect=lambda **kwargs: kwargs["run"]()), \
             patch.object(diagnostics, "_screen_diagnostics",
                          return_value=(["Inspected app: notepad.exe"], view)), \
             patch.object(diagnostics, "_process_details", return_value=["process ok"]), \
             patch.object(diagnostics, "_application_window_report",
                          return_value=["App window (notepad.exe): controls=2",
                                        "Visible application error indicators: is not responding"]) as report, \
             patch.object(diagnostics, "_browser_bridge_report") as bridge:
            result = diagnostics.diagnostics({"mode": "app_debug", "target_app": "notepad.exe"})
        report.assert_called_once()
        bridge.assert_not_called()
        self.assertIn("Explicit app-debug command", result)
        self.assertIn("Visible application error indicators", result)
        self.assertIn("No browser extension or extension bridge was contacted", result)

    def test_app_debug_inspects_native_windows_without_focus_change(self):
        view = SimpleNamespace(
            app="notepad.exe", title="Untitled - Notepad", pid=222,
            source="uia", degraded=False, reason="", elements=[],
        )
        with patch("core.screenview.front_windows",
                   return_value=[(222, "notepad.exe", "Untitled - Notepad")]), \
             patch("core.screenview.is_own_pid", return_value=False), \
             patch("core.screenview.look", return_value=view) as inspect_window, \
             patch.object(diagnostics, "_application_window_responsiveness",
                          return_value="window responsiveness: responding"), \
             patch.object(diagnostics, "_application_process_ids",
                          return_value=([222], 1)), \
             patch.object(diagnostics, "_application_process_health",
                          return_value=["process health ok"]), \
             patch.object(diagnostics, "_application_event_log_report",
                          return_value=["event log clean"]):
            rows = diagnostics._application_window_report(
                current_view=None, allowed_process="notepad.exe"
            )
        inspect_window.assert_called_once_with(
            budget_s=2.2, allow_ocr=False, target_pid=222,
            target_title="Untitled - Notepad"
        )
        self.assertIn("without activating them", rows[0])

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
        with patch("core.computer_use.with_app_permission",
                   side_effect=lambda **kwargs: kwargs["run"]()), \
             patch.object(diagnostics, "_screen_diagnostics",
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

    def test_browser_control_debug_action_routes_to_explicit_browser_debug_mode(self):
        from actions import browser_control
        with patch("actions.diagnostics.diagnostics",
                   return_value="read-only browser debug report") as run:
            result = browser_control.browser_control(
                {"action": "debug"}, player=None
            )
        self.assertEqual(result, "read-only browser debug report")
        run.assert_called_once_with({"mode": "browser_debug"}, player=None)

    def test_browser_control_keeps_native_fallback_for_screenshot(self):
        from actions import browser_control
        self.assertIsNone(browser_control._browser_bridge_action(
            "screenshot", {}, player=None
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
        with patch("core.computer_use.with_app_permission",
                   side_effect=lambda **kwargs: kwargs["run"]()), \
             patch.object(diagnostics, "_runtime_report",
                          return_value=["Registered tools: 2; browser_control, computer_control"]), \
             patch.object(diagnostics, "_dependencies", return_value=["Mouse: READY"]), \
             patch.object(diagnostics, "_screen_diagnostics",
                          return_value=(["Screen backend: uia"], None)):
            result = diagnostics.diagnostics({"mode": "full"}, player=player)
        self.assertIn("Registered tools: 2", result)
        self.assertIn("Screen backend: uia", result)


if __name__ == "__main__":
    unittest.main()
