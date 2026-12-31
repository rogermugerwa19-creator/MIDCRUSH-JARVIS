"""Tests for one-shot ownership callbacks on the non-forgeable HUD gate."""
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import confirm


class WorkflowConfirmationTests(unittest.TestCase):
    def setUp(self):
        with confirm._lock:
            confirm._pending = None
        self.shown = []
        self.hidden = []
        confirm.bind(
            lambda title, detail: self.shown.append((title, detail)),
            lambda: self.hidden.append(True),
            lambda message: None,
        )

    def tearDown(self):
        with confirm._lock:
            confirm._pending = None
        confirm.bind(None, None, None)

    def test_confirm_runs_action_then_notifies_owning_workflow_once(self):
        action_calls = []
        notifications = []
        done = threading.Event()

        def resolved(result, accepted):
            notifications.append((result, accepted))
            done.set()

        with confirm.workflow_context("wf-confirm", resolved):
            pending_text = confirm.request(
                key="workflow-gmail-send",
                title="Send test email",
                detail="Exact message",
                run=lambda: action_calls.append("sent") or "Message accepted.",
            )

        self.assertIn("[CONFIRMATION_PENDING]", pending_text)
        self.assertEqual(action_calls, [])
        self.assertEqual(len(self.shown), 1)
        confirm.resolve(True)
        self.assertTrue(done.wait(2), "workflow callback was not delivered")
        self.assertEqual(action_calls, ["sent"])
        self.assertEqual(notifications, [("Message accepted.", True)])

    def test_cancel_and_expiry_notify_workflow_without_running_action(self):
        action_calls = []
        cancelled = []
        cancel_done = threading.Event()

        with confirm.workflow_context(
            "wf-cancel",
            lambda result, accepted: (cancelled.append((result, accepted)),
                                      cancel_done.set()),
        ):
            confirm.request(
                key="workflow-cancel",
                title="Send message",
                detail="",
                run=lambda: action_calls.append("cancelled-send") or "sent",
            )
        confirm.resolve(False)
        self.assertTrue(cancel_done.wait(2))
        self.assertEqual(action_calls, [])
        self.assertEqual(cancelled, [("cancelled", False)])

        expired = []
        expire_done = threading.Event()
        with confirm.workflow_context(
            "wf-expire",
            lambda result, accepted: (expired.append((result, accepted)),
                                      expire_done.set()),
        ):
            confirm.request(
                key="workflow-expire",
                title="Create event",
                detail="",
                run=lambda: action_calls.append("expired-write") or "created",
            )
        with confirm._lock:
            confirm._pending.at = time.monotonic() - confirm.TIMEOUT_SECONDS - 1
        confirm.resolve(True)
        self.assertTrue(expire_done.wait(2))
        self.assertEqual(action_calls, [])
        self.assertEqual(expired, [("expired", False)])

    def test_withdraw_workflow_only_withdraws_its_own_pending_confirmation(self):
        events = []
        done = threading.Event()
        with confirm.workflow_context(
            "wf-owner",
            lambda result, accepted: (events.append((result, accepted)),
                                      done.set()),
        ):
            confirm.request(
                key="workflow-owned",
                title="Delete calendar event",
                detail="",
                run=lambda: events.append(("action-ran", True)) or "deleted",
            )

        self.assertFalse(confirm.withdraw_workflow("wf-other"))
        self.assertEqual(confirm.pending_title(), "Delete calendar event")
        self.assertTrue(confirm.withdraw_workflow("wf-owner"))
        self.assertTrue(done.wait(1))
        self.assertEqual(events, [("workflow cancelled", False)])
        self.assertEqual(confirm.pending_title(), "")

    def test_second_pending_confirmation_does_not_overwrite_first(self):
        first = []
        second = []
        second_done = threading.Event()
        first_done = threading.Event()

        with confirm.workflow_context(
            "wf-first",
            lambda result, accepted: (first.append((result, accepted)),
                                      first_done.set()),
        ):
            confirm.request(
                key="workflow-first",
                title="First action",
                detail="",
                run=lambda: "first completed",
            )

        with confirm.workflow_context(
            "wf-second",
            lambda result, accepted: (second.append((result, accepted)),
                                      second_done.set()),
        ):
            rejected = confirm.request(
                key="workflow-second",
                title="Second action",
                detail="",
                run=lambda: "second completed",
            )

        self.assertIn("already awaiting confirmation", rejected.lower())
        self.assertTrue(second_done.wait(1))
        self.assertEqual(second, [("another confirmation is already pending", False)])
        self.assertEqual(confirm.pending_title(), "First action")
        confirm.resolve(True)
        self.assertTrue(first_done.wait(2))
        self.assertEqual(first, [("first completed", True)])

    def test_confirmation_without_bound_ui_fails_closed_and_notifies_workflow(self):
        confirm.bind(None, None, None)
        action_calls = []
        notifications = []
        with confirm.workflow_context(
            "wf-no-ui",
            lambda result, accepted: notifications.append((result, accepted)),
        ):
            result = confirm.request(
                key="workflow-no-ui",
                title="Send email",
                detail="",
                run=lambda: action_calls.append("sent") or "sent",
            )

        self.assertIn("interface is not available", result)
        self.assertEqual(action_calls, [])
        self.assertEqual(len(notifications), 1)
        self.assertFalse(notifications[0][1])


if __name__ == "__main__":
    unittest.main(verbosity=2)
