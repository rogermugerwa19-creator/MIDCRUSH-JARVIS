"""Live Chrome bridge routing and inspect/act/verify regression tests."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import browser_control


class BrowserBridgeControlTests(unittest.TestCase):
    def _bridge(self, responses):
        bridge = Mock()
        bridge.status.return_value = {"running": True, "connected": True}
        bridge.request.side_effect = responses
        return bridge

    def _page(self, title="Search", url="https://example.com/"):
        return {
            "ok": True, "title": title, "url": url, "page_text": "Example page",
            "scroll": {"x": 0, "y": 0}, "controls": [], "alerts": [],
        }

    def test_chrome_click_inspects_before_and_after_and_does_not_double_click(self):
        bridge = self._bridge([
            self._page(),
            {"ok": True, "clicked": "Search"},
            self._page(title="Search results", url="https://example.com/results"),
        ])
        with patch("core.browser_bridge.BrowserBridge.shared", return_value=bridge), \
             patch.object(browser_control, "_detect_foreground_browser", return_value="chrome"), \
             patch.object(browser_control.time, "sleep"):
            result = browser_control._browser_bridge_action(
                "smart_click", {"description": "Search"}, player=None
            )

        self.assertIn("status=done", result)
        self.assertEqual(
            [call.args[0] for call in bridge.request.call_args_list],
            ["inspect", "click", "inspect"],
        )
        self.assertEqual(bridge.request.call_count, 3)

    def test_submit_control_prompts_then_retries_only_after_confirmation(self):
        bridge = self._bridge([
            self._page(),
            {"ok": False, "needs_confirmation": True, "error": "POST form"},
            {"ok": True, "clicked": "Continue"},
            self._page(title="Next page", url="https://example.com/next"),
        ])
        def approve(**kwargs):
            return kwargs["run"]()

        with patch("core.browser_bridge.BrowserBridge.shared", return_value=bridge), \
             patch.object(browser_control, "_detect_foreground_browser", return_value="chrome"), \
             patch.object(browser_control, "_request_browser_confirmation", side_effect=approve) as gate, \
             patch.object(browser_control.time, "sleep"):
            result = browser_control._browser_bridge_action(
                "smart_click", {"description": "Continue"}, player=None
            )

        self.assertIn("status=done", result)
        gate.assert_called_once()
        click_calls = [
            call for call in bridge.request.call_args_list if call.args[0] == "click"
        ]
        self.assertEqual(len(click_calls), 2)
        self.assertNotIn("confirmed", click_calls[0].args[1])
        self.assertTrue(click_calls[1].args[1]["confirmed"])

    def test_text_input_requires_verified_field_readback(self):
        bridge = self._bridge([
            self._page(),
            {"ok": True, "verified": True, "field": "Search", "chars": 6},
            self._page(),
        ])
        with patch("core.browser_bridge.BrowserBridge.shared", return_value=bridge), \
             patch.object(browser_control, "_detect_foreground_browser", return_value="chrome"), \
             patch.object(browser_control.time, "sleep"):
            result = browser_control._browser_bridge_action(
                "smart_type",
                {"description": "Search", "text": "movies", "clear_first": True},
                player=None,
            )

        self.assertIn("status=done", result)
        self.assertEqual(bridge.request.call_args_list[1].args[0], "type")
        self.assertTrue(bridge.request.call_args_list[1].args[1]["clear_first"])

    def test_chrome_keypress_falls_back_when_another_debugger_is_attached(self):
        bridge = self._bridge([
            self._page(),
            {"ok": False, "error": "Another debugger is already attached to the tab."},
            self._page(title="Search", url="https://example.com/"),
        ])
        native = "status=done action=computer_control operation=press verification=keyboard_focus_changed"
        with patch("core.browser_bridge.BrowserBridge.shared", return_value=bridge), \
             patch.object(browser_control, "_detect_foreground_browser", return_value="chrome"), \
             patch.object(browser_control, "_native_desktop_action", return_value=native) as fallback, \
             patch.object(browser_control.time, "sleep"):
            result = browser_control._browser_bridge_action(
                "press", {"key": "Tab", "browser": "chrome"}, player=None
            )
        self.assertIn("status=unverified", result)
        fallback.assert_called_once()
        self.assertEqual(fallback.call_args.args[:3], ("press", {"key": "Tab", "browser": "chrome"}, "chrome"))
        self.assertIn("native_fallback=true", result)

    def test_debugger_busy_does_not_fall_back_for_unrelated_browser_actions(self):
        bridge = self._bridge([
            self._page(),
            {"ok": False, "error": "Another debugger is already attached to the tab."},
        ])
        with patch("core.browser_bridge.BrowserBridge.shared", return_value=bridge), \
             patch.object(browser_control, "_detect_foreground_browser", return_value="chrome"), \
             patch.object(browser_control, "_native_desktop_action") as fallback:
            result = browser_control._browser_bridge_action(
                "smart_click", {"description": "Search", "browser": "chrome"}, player=None
            )
        self.assertIn("status=failed", result)
        fallback.assert_not_called()

    def test_extension_debug_keeps_page_inspection_when_cdp_is_busy(self):
        source = (ROOT / "browser_extension" / "service_worker.js").read_text(
            encoding="utf-8"
        )
        debug_branch = source.split('if (operation === "debug")', 1)[1].split(
            "async function runCommand", 1
        )[0]
        self.assertIn("let debuggerUnavailable = \"\"", debug_branch)
        self.assertIn("catch (error)", debug_branch)
        self.assertIn("available: !debuggerUnavailable", debug_branch)
        self.assertIn("another debugger may own this tab", debug_branch)
        self.assertIn("JERVIS did not detach or interfere with it", debug_branch)

    def test_extension_searches_embedded_frames_for_editor_controls(self):
        source = (ROOT / "browser_extension" / "service_worker.js").read_text(
            encoding="utf-8"
        )
        helper = source.split("async function runPageOperation", 1)[1].split(
            "const debugEvents", 1
        )[0]
        self.assertIn("allFrames: true", helper)
        self.assertIn("more than one frame", helper)
        self.assertIn("images: Array.from(document.images)", source)
        self.assertIn("images: entries.flatMap", helper)
        self.assertIn('if (operation === "page_info")', helper)
        self.assertIn('if (operation === "scroll")', helper)

    def test_bridge_disconnected_uses_existing_native_fallback(self):
        bridge = Mock()
        bridge.status.return_value = {"running": True, "connected": False}
        with patch("core.browser_bridge.BrowserBridge.shared", return_value=bridge), \
             patch.object(browser_control, "_detect_foreground_browser", return_value="chrome"), \
             patch.object(browser_control.time, "sleep"):
            result = browser_control._browser_bridge_action(
                "smart_click", {"description": "Search"}, player=None
            )
        self.assertIsNone(result)
        bridge.request.assert_not_called()

    def test_non_chrome_browser_keeps_native_controller(self):
        with patch.object(browser_control, "_detect_foreground_browser", return_value="firefox"), \
             patch("core.browser_bridge.BrowserBridge.shared") as shared:
            result = browser_control._browser_bridge_action(
                "smart_click", {"description": "Search"}, player=None
            )
        self.assertIsNone(result)
        shared.assert_not_called()


if __name__ == "__main__":
    unittest.main()
