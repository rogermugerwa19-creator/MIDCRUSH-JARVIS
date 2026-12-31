"""Offline tests for durable connected-app workflow records."""
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.workflow_store import WorkflowStore


def job(job_id, status="queued", created=1.0):
    return {
        "job_id": job_id,
        "status": status,
        "title": "Workflow " + job_id,
        "created": created,
        "updated": created,
        "steps": [],
        "report": "",
    }


class WorkflowStoreTests(unittest.TestCase):
    def test_create_get_and_update_round_trip(self):
        with TemporaryDirectory() as directory:
            store = WorkflowStore(Path(directory))
            store.create(job("wf-round-trip"))
            stored = store.get("wf-round-trip")
            self.assertEqual(stored["status"], "queued")
            self.assertEqual(stored["title"], "Workflow wf-round-trip")

            store.update("wf-round-trip", status="running", current_step=2)
            reloaded = WorkflowStore(Path(directory))
            self.assertEqual(reloaded.get("wf-round-trip")["status"], "running")
            self.assertEqual(reloaded.get("wf-round-trip")["current_step"], 2)

    def test_failed_atomic_replace_keeps_previous_record(self):
        with TemporaryDirectory() as directory:
            store = WorkflowStore(Path(directory))
            store.create(job("wf-atomic"))
            with patch("core.workflow_store.os.replace",
                       side_effect=PermissionError("target temporarily locked")):
                with self.assertRaises(PermissionError):
                    store.update("wf-atomic", status="completed")

            self.assertEqual(store.get("wf-atomic")["status"], "queued")
            reloaded = WorkflowStore(Path(directory))
            self.assertEqual(reloaded.get("wf-atomic")["status"], "queued")

    def test_recover_interrupted_marks_active_jobs_needs_review(self):
        with TemporaryDirectory() as directory:
            store = WorkflowStore(Path(directory))
            for status in ("queued", "planning", "running", "awaiting_confirmation",
                           "paused", "completed", "failed", "cancelled"):
                store.create(job("wf-" + status, status=status))
            recovered = store.recover_interrupted()
            by_id = {item["job_id"]: item for item in recovered}

            for status in ("queued", "planning", "running", "awaiting_confirmation", "paused"):
                self.assertEqual(by_id["wf-" + status]["status"], "needs_review")
                self.assertIn("review", by_id["wf-" + status]["report"].lower())
            self.assertIn("not retried", by_id["wf-running"]["report"].lower())
            for status in ("completed", "failed", "cancelled"):
                self.assertEqual(store.get("wf-" + status)["status"], status)

    def test_retention_prunes_oldest_finished_jobs_only(self):
        with TemporaryDirectory() as directory:
            store = WorkflowStore(Path(directory), keep_finished=25)
            for index in range(26):
                store.create(job(f"wf-done-{index:02d}", status="completed",
                                 created=float(index + 1)))
            store.create(job("wf-active", status="running", created=100.0))

            rows = store.all()
            ids = {row["job_id"] for row in rows}
            self.assertEqual(len([row for row in rows
                                  if row["status"] == "completed"]), 25)
            self.assertIn("wf-done-25", ids)
            self.assertNotIn("wf-done-00", ids)
            self.assertIn("wf-active", ids)

    def test_retention_bounds_needs_review_jobs_without_pruning_active_jobs(self):
        with TemporaryDirectory() as directory:
            store = WorkflowStore(Path(directory), keep_finished=25)
            for index in range(26):
                store.create(job(
                    f"wf-review-{index:02d}", status="needs_review",
                    created=float(index + 1),
                ))
            store.create(job("wf-still-running", status="running", created=100.0))

            rows = store.all()
            review_ids = {
                row["job_id"] for row in rows if row["status"] == "needs_review"
            }
            self.assertEqual(len(review_ids), 25)
            self.assertIn("wf-review-25", review_ids)
            self.assertNotIn("wf-review-00", review_ids)
            self.assertIsNotNone(store.get("wf-still-running"))

    def test_store_returns_detached_copies(self):
        with TemporaryDirectory() as directory:
            store = WorkflowStore(Path(directory))
            store.create(job("wf-copy"))
            detached = store.get("wf-copy")
            detached["status"] = "cancelled"
            detached["steps"].append({"result": "mutated"})
            self.assertEqual(store.get("wf-copy")["status"], "queued")
            self.assertEqual(store.get("wf-copy")["steps"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
