"""Static browser contract tests for the video-style JARVIS dashboard."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "dashboard" / "static" / "app.html"


class BrowserDashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = APP.read_text(encoding="utf-8")

    def test_dashboard_navigation_has_all_five_pages(self):
        for page in ("overview", "apps", "workflows", "files", "command"):
            with self.subTest(page=page):
                self.assertIn(f'data-page="{page}"', self.source)
                self.assertIn(f'id="page-{page}"', self.source)

    def test_existing_command_voice_and_crypto_hooks_remain(self):
        static_ids = re.findall(r'\bid=["\']([^"\']+)["\']', self.source)
        for element_id in (
            "toast", "pill", "st", "enc", "feed", "inp",
            "file-inp", "mic-btn", "wake",
        ):
            with self.subTest(element_id=element_id):
                self.assertEqual(static_ids.count(element_id), 1)
        for marker in (
            "AES-GCM", "PBKDF2", "_KDF_ROUNDS = 200000",
            "/api/command", "/api/wake", "/ws?token=",
            "/ws/phone-audio?token=",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.source)

    def test_dashboard_uses_authenticated_data_apis(self):
        for endpoint in (
            "/api/overview", "/api/integrations", "/api/workflows", "/api/files",
        ):
            with self.subTest(endpoint=endpoint):
                self.assertIn(endpoint, self.source)
        self.assertIn("_authFetch(", self.source)
        self.assertIn("setInterval(", self.source)

    def test_workflow_templates_require_verified_integrations(self):
        self.assertIn("connection_status", self.source)
        self.assertIn("'CONNECTED'", self.source)
        self.assertIn("google_workspace", self.source)
        self.assertIn("repository_hub", self.source)
        self.assertIn("github", self.source)

    def test_workflow_controls_expose_no_phone_approval(self):
        self.assertIn("/api/workflows/", self.source)
        for operation in ("pause", "resume", "cancel"):
            with self.subTest(operation=operation):
                self.assertIn(operation, self.source)
        self.assertNotIn("/api/workflows/confirm", self.source)
        self.assertNotIn("operation: 'confirm'", self.source)

    def test_dashboard_renders_untrusted_values_as_text(self):
        start = self.source.index("function _dashText")
        end = self.source.index("function _renderDashboard", start)
        renderer = self.source[start:end]
        self.assertIn("textContent", renderer)
        self.assertIn("createTextNode", renderer)
        self.assertNotIn("innerHTML", renderer)

    def test_files_page_reuses_existing_upload_and_download(self):
        self.assertIn("file-inp", self.source)
        self.assertIn("_uploadFile", self.source)
        self.assertIn("/uploads/", self.source)
        self.assertIn("encodeURIComponent", self.source)
        self.assertIn("modified", self.source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
