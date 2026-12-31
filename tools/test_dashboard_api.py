"""Authenticated API contract tests for the paired JARVIS browser dashboard."""
from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dashboard import server as dashboard_server

from fastapi.testclient import TestClient


class DashboardApiTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(
            dashboard_server._DEPS_OK,
            "The dashboard API tests require FastAPI and Uvicorn; CI installs them explicitly.",
        )
        self.temp = tempfile.TemporaryDirectory()
        self.uploads = Path(self.temp.name) / "uploads"
        self.uploads.mkdir()
        self.server = dashboard_server.DashboardServer()
        self.server._uploads_dir = self.uploads
        self.token = "dashboard-test-token"
        self.server._tokens[self.token] = time.time()
        self.started = []
        self.controlled = []

        integrations = [
            {
                "name": "google_workspace",
                "description": "Google Workspace account.",
                "valid": True,
                "enabled": True,
                "builtin": False,
                "connection_status": "CONNECTED",
                "connection_detail": "Connection verified.",
                "settings": {"client_secret": "must-not-leak"},
                "client_secret": "must-not-leak",
            },
            {
                "name": "github",
                "description": "GitHub account.",
                "valid": True,
                "enabled": False,
                "builtin": False,
                "connection_status": "DISABLED",
                "connection_detail": "This plugin is switched off.",
            },
        ]
        workflows = [
            {
                "job_id": "wf-active",
                "title": "Inbox brief",
                "status": "running",
                "created": 100.0,
                "updated": 200.0,
                "current_step": 1,
                "step_count": 2,
                "current_tool": "google_workspace",
                "report": "A safe report summary.",
                "task": "Private task prompt should not be returned.",
                "steps": [
                    {
                        "step": 1,
                        "tool": "google_workspace",
                        "purpose": "Read selected messages.",
                        "state": "completed",
                        "result": "Read two messages.",
                        "arguments": {
                            "operation": "gmail_search",
                            "body": "private-message-body",
                            "to": "private-recipient@example.com",
                        },
                    },
                    {
                        "step": 2,
                        "tool": "google_workspace",
                        "purpose": "Prepare a summary.",
                        "state": "planned",
                        "result": "",
                        "arguments": {"private": "private-step-argument"},
                    },
                ],
            }
        ]
        self.server.set_dashboard_callbacks(
            integrations=lambda: integrations,
            workflows=lambda: workflows,
            start_workflow=self._start_workflow,
            control_workflow=self._control_workflow,
        )
        self.server._history.extend([
            {"type": "log", "speaker": "jarvis", "text": "Remote session is ready."},
            {"type": "sys", "text": "One upload received."},
        ])
        self.client = TestClient(self.server.app)
        self.headers = {"Authorization": f"Bearer {self.token}"}

    def tearDown(self):
        self.client.close()
        self.temp.cleanup()

    def _start_workflow(self, task):
        self.started.append(task)
        return "wf-created"

    def _control_workflow(self, job_id, operation):
        self.controlled.append((job_id, operation))
        return operation != "resume" or job_id != "wf-invalid"

    def test_dashboard_data_endpoints_require_bearer_auth(self):
        for method, path, kwargs in (
            ("get", "/api/overview", {}),
            ("get", "/api/integrations", {}),
            ("get", "/api/workflows", {}),
            ("post", "/api/workflows", {"json": {"task": "Summarize my inbox"}}),
            ("post", "/api/workflows/wf-active/pause", {}),
        ):
            with self.subTest(method=method, path=path):
                response = getattr(self.client, method)(path, **kwargs)
                self.assertEqual(response.status_code, 401)

    def test_integrations_response_uses_allowlist_and_omits_secrets(self):
        response = self.client.get("/api/integrations", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        payload = response.json()["integrations"]
        self.assertEqual(len(payload), 2)
        self.assertEqual(payload[0]["name"], "google_workspace")
        self.assertEqual(payload[0]["connection_status"], "CONNECTED")
        self.assertNotIn("settings", payload[0])
        self.assertNotIn("client_secret", payload[0])
        self.assertEqual(set(payload[0]), {
            "name", "description", "valid", "enabled", "builtin",
            "connection_status", "connection_detail",
        })

    def test_workflow_response_omits_connector_arguments_and_raw_task(self):
        response = self.client.get("/api/workflows", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        job = response.json()["workflows"][0]
        self.assertEqual(job["job_id"], "wf-active")
        self.assertEqual(job["current_step"], 1)
        self.assertEqual(job["step_count"], 2)
        self.assertNotIn("task", job)
        self.assertNotIn("arguments", job["steps"][0])
        self.assertNotIn("private-message-body", response.text)
        self.assertNotIn("private-recipient@example.com", response.text)
        self.assertNotIn("private-step-argument", response.text)

    def test_overview_reports_real_callback_counts_and_activity(self):
        response = self.client.get("/api/overview", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["integrations_total"], 2)
        self.assertEqual(payload["integrations_enabled"], 1)
        self.assertEqual(payload["workflows_active"], 1)
        self.assertEqual(payload["files_total"], 0)
        self.assertGreaterEqual(payload["activity_total"], 2)
        # Recent activity is intentionally newest-first.
        self.assertEqual(payload["recent_activity"][0]["text"], "One upload received.")
        self.assertEqual(payload["recent_activity"][1]["text"], "Remote session is ready.")

    def test_start_workflow_rejects_empty_or_oversized_task(self):
        empty = self.client.post(
            "/api/workflows", headers=self.headers, json={"task": "   "}
        )
        large = self.client.post(
            "/api/workflows", headers=self.headers, json={"task": "x" * 4001}
        )
        self.assertEqual(empty.status_code, 400)
        self.assertEqual(large.status_code, 413)
        self.assertEqual(self.started, [])

    def test_start_workflow_invokes_callback_for_valid_task(self):
        task = "Summarize my recent inbox and upcoming calendar events."
        response = self.client.post(
            "/api/workflows", headers=self.headers, json={"task": task}
        )
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json(), {"ok": True, "job_id": "wf-created"})
        self.assertEqual(self.started, [task])

    def test_workflow_control_allows_only_pause_resume_cancel(self):
        for operation in ("pause", "resume", "cancel"):
            response = self.client.post(
                f"/api/workflows/wf-active/{operation}", headers=self.headers
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["operation"], operation)
        self.assertEqual(
            self.controlled,
            [
                ("wf-active", "pause"),
                ("wf-active", "resume"),
                ("wf-active", "cancel"),
            ],
        )
        unsupported = self.client.post(
            "/api/workflows/wf-active/confirm", headers=self.headers
        )
        self.assertEqual(unsupported.status_code, 400)
        self.assertEqual(len(self.controlled), 3)

    def test_workflow_control_requires_auth_and_reports_invalid_state(self):
        denied = self.client.post("/api/workflows/wf-active/pause")
        self.assertEqual(denied.status_code, 401)
        invalid = self.client.post(
            "/api/workflows/wf-invalid/resume", headers=self.headers
        )
        self.assertEqual(invalid.status_code, 409)

    def test_file_listing_stays_inside_uploads_directory(self):
        (self.uploads / "safe-report.txt").write_text("safe", encoding="utf-8")
        outside = Path(self.temp.name) / "outside.txt"
        outside.write_text("not in uploads", encoding="utf-8")
        response = self.client.get("/api/files", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        files = response.json()["files"]
        self.assertEqual([item["name"] for item in files], ["safe-report.txt"])
        self.assertGreater(files[0]["size"], 0)
        self.assertIn("modified", files[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
