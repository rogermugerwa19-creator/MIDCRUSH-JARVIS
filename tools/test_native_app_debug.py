"""Native desktop-app diagnostics and failure inspection regression tests."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import computer_control


class NativeAppDebugTests(unittest.TestCase):
    def test_diagnose_action_routes_to_app_debug(self):
        with patch("actions.diagnostics.diagnostics",
                   return_value="native app debug report") as run:
            result = computer_control._computer_control_impl(
                {"action": "diagnose", "target_app": "Notepad"}
            )
        self.assertEqual(result, "native app debug report")
        run.assert_called_once_with(
            {"mode": "app_debug", "target_app": "Notepad"}, player=None
        )

    def test_problem_action_gets_read_only_diagnostics_without_retry(self):
        with patch.object(
            computer_control, "_computer_control_impl",
            return_value="status=failed operation=screen_click input_delivered=false"
        ) as action, patch(
            "actions.diagnostics._diagnostics_unchecked",
            return_value="JERVIS DIAGNOSTIC REPORT (read-only)"
        ) as debug:
            result = computer_control._run_with_app_diagnostics(
                {"action": "screen_click", "target_app": "notepad.exe"},
                response=None, player=None, session_memory=None,
                approved_app="notepad.exe",
            )
        action.assert_called_once()
        debug.assert_called_once()
        self.assertIn("Native app diagnostics after failed desktop action", result)
        self.assertIn("JERVIS DIAGNOSTIC REPORT", result)

    def test_unverified_action_is_diagnosed_but_never_repeated(self):
        calls = []

        def fail_once(*args, **kwargs):
            calls.append("action")
            return "status=unverified operation=screen_click input_delivered=true"

        with patch.object(computer_control, "_computer_control_impl",
                          side_effect=fail_once), patch(
            "actions.diagnostics._diagnostics_unchecked",
            return_value="read-only report"
        ) as debug:
            result = computer_control._run_with_app_diagnostics(
                {"action": "screen_click", "target_app": "notepad.exe"},
                response=None, player=None, session_memory=None,
                approved_app="notepad.exe",
            )
        self.assertEqual(calls, ["action"])
        debug.assert_called_once()
        self.assertIn("read-only report", result)

    def test_successful_action_does_not_run_diagnostics(self):
        with patch.object(computer_control, "_computer_control_impl",
                          return_value="status=done operation=screen_click") as action, patch(
            "actions.diagnostics._diagnostics_unchecked"
        ) as debug:
            result = computer_control._run_with_app_diagnostics(
                {"action": "screen_click", "target_app": "notepad.exe"},
                response=None, player=None, session_memory=None,
                approved_app="notepad.exe",
            )
        self.assertIn("status=done", result)
        debug.assert_not_called()


if __name__ == "__main__":
    unittest.main()
