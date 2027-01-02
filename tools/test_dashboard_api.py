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
        self.interrupted = []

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
        self.server.set_interrupt_callback(self._interrupt)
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

    def _interrupt(self):
        self.interrupted.append(True)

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

    def test_dashboard_endpoints_reject_expired_bearer_tokens(self):
        expired = "expired-dashboard-token"
        self.server._tokens[expired] = (
            time.time() - dashboard_server._TOKEN_TTL_SECONDS - 1
        )
        headers = {"Authorization": f"Bearer {expired}"}
        for method, path, kwargs in (
            ("get", "/api/overview", {}),
            ("get", "/api/integrations", {}),
            ("get", "/api/workflows", {}),
            ("post", "/api/workflows", {"json": {"task": "Read my inbox"}}),
            ("post", "/api/workflows/wf-active/pause", {}),
        ):
            with self.subTest(method=method, path=path):
                response = getattr(self.client, method)(path, headers=headers, **kwargs)
                self.assertEqual(response.status_code, 401)
        self.assertEqual(self.started, [])
        self.assertEqual(self.controlled, [])

    def test_missing_optional_callbacks_return_service_unavailable(self):
        self.server.set_dashboard_callbacks()
        self.assertEqual(
            self.client.get("/api/overview", headers=self.headers).status_code, 503
        )
        self.assertEqual(
            self.client.get("/api/integrations", headers=self.headers).status_code, 503
        )
        self.assertEqual(
            self.client.get("/api/workflows", headers=self.headers).status_code, 503
        )
        self.assertEqual(
            self.client.post(
                "/api/workflows", headers=self.headers, json={"task": "Read inbox"}
            ).status_code,
            503,
        )
        self.assertEqual(
            self.client.post(
                "/api/workflows/wf-active/cancel", headers=self.headers
            ).status_code,
            503,
        )

    def test_overview_reads_integration_and_workflow_snapshots_once(self):
        calls = {"integrations": 0, "workflows": 0}

        def integrations():
            calls["integrations"] += 1
            return [{"name": "google_workspace", "enabled": True,
                     "valid": True, "connection_status": "CONNECTED"}]

        def workflows():
            calls["workflows"] += 1
            return []

        self.server.set_dashboard_callbacks(
            integrations=integrations,
            workflows=workflows,
        )
        response = self.client.get("/api/overview", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(calls, {"integrations": 1, "workflows": 1})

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

    def test_revoke_devices_keeps_current_browser_and_ends_other_sessions(self):
        other_live = "other-live-session"
        self.server._tokens[other_live] = time.time()
        self.server._token_keys[self.token] = "current-key"
        self.server._token_keys[other_live] = "other-key"
        self.server._aes_cache["current-key"] = b"current-session"
        self.server._aes_cache["other-key"] = b"revoked-session"
        self.server._device_sessions["current-device"] = {
            "session_key": "current-key"
        }
        self.server._device_sessions["remembered-device"] = {
            "session_key": "remembered-key"
        }

        class FakeSocket:
            def __init__(self):
                self.closed = None

            async def close(self, code=1000, reason=None):
                self.closed = (code, reason)

        other_command_socket = FakeSocket()
        other_audio_socket = FakeSocket()
        current_socket = FakeSocket()
        self.server._session_sockets[other_command_socket] = other_live
        self.server._session_sockets[other_audio_socket] = other_live
        self.server._session_sockets[current_socket] = self.token
        self.server._clients.add(other_command_socket)
        self.server._clients.add(current_socket)

        denied = self.client.post("/api/revoke-devices")
        self.assertEqual(denied.status_code, 401)
        self.assertIn(other_live, self.server._tokens)
        self.assertIn("remembered-device", self.server._device_sessions)
        self.assertIn("current-device", self.server._device_sessions)
        self.assertIsNone(other_command_socket.closed)
        self.assertIsNone(other_audio_socket.closed)
        self.assertIn(other_command_socket, self.server._session_sockets)
        self.assertIn("other-key", self.server._aes_cache)

        response = self.client.post("/api/revoke-devices", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "ok": True, "revoked": 1, "sessions_ended": 1
        })
        self.assertIn(self.token, self.server._tokens)
        self.assertNotIn(other_live, self.server._tokens)
        self.assertNotIn("remembered-device", self.server._device_sessions)
        self.assertEqual(
            self.server._device_sessions,
            {"current-device": {"session_key": "current-key"}},
        )
        self.assertEqual(self.server._token_keys, {self.token: "current-key"})
        self.assertEqual(self.server._aes_cache, {"current-key": b"current-session"})
        self.assertEqual(other_command_socket.closed[0], 4001)
        self.assertEqual(other_audio_socket.closed[0], 4001)
        self.assertIsNone(current_socket.closed)
        self.assertNotIn(other_command_socket, self.server._session_sockets)
        self.assertNotIn(other_audio_socket, self.server._session_sockets)
        self.assertIn(current_socket, self.server._session_sockets)
        self.assertNotIn(other_command_socket, self.server._clients)
        self.assertIn(current_socket, self.server._clients)

    def test_remote_interrupt_requires_auth_and_invokes_local_callback(self):
        denied = self.client.post("/api/interrupt")
        self.assertEqual(denied.status_code, 401)
        self.assertEqual(self.interrupted, [])

        response = self.client.post("/api/interrupt", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"ok": True})
        self.assertEqual(self.interrupted, [True])

        self.server.set_interrupt_callback(None)
        unavailable = self.client.post("/api/interrupt", headers=self.headers)
        self.assertEqual(unavailable.status_code, 503)
        self.assertEqual(self.interrupted, [True])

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
