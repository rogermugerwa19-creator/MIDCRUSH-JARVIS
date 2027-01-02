from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "dashboard" / "static"


class RemoteDashboardUITests(unittest.TestCase):
    def test_dashboard_keeps_javascript_dom_hooks(self):
        source = (STATIC / "app.html").read_text(encoding="utf-8")
        static_ids = re.findall(r'\bid=["\']([^"\']+)["\']', source)
        for element_id in (
            "toast", "pill", "st", "enc", "feed", "inp",
            "file-inp", "mic-btn", "wake",
        ):
            with self.subTest(element_id=element_id):
                self.assertEqual(
                    static_ids.count(element_id),
                    1,
                    f"JavaScript hook #{element_id} must exist exactly once",
                )

    def test_dashboard_keeps_secure_remote_protocol_hooks(self):
        source = (STATIC / "app.html").read_text(encoding="utf-8")
        for marker in (
            "AES-GCM",
            "PBKDF2",
            "/api/command",
            "/api/upload",
            "/api/wake",
            "/ws?token=",
            "/ws/phone-audio?token=",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, source)
        self.assertRegex(source, r"_KDF_ROUNDS\s*=\s*200000")

    def test_dashboard_has_responsive_hud_visuals(self):
        source = (STATIC / "app.html").read_text(encoding="utf-8")
        for marker in (
            "#00d4ff",
            "#00060a",
            ".hud-rail",
            "@media",
            "prefers-reduced-motion",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, source)

    def test_pairing_page_keeps_existing_login_contract(self):
        source = (STATIC / "login.html").read_text(encoding="utf-8")
        self.assertIn('maxlength="6"', source)
        self.assertIn("api/device-login", source)
        self.assertIn("fetch('/login'", source)


    def test_pairing_page_uses_matching_hud_visuals(self):
        source = (STATIC / "login.html").read_text(encoding="utf-8")
        for marker in ("#00d4ff", "#00060a", "prefers-reduced-motion", ":focus-visible"):
            with self.subTest(marker=marker):
                self.assertIn(marker, source)


    def test_remote_command_dock_exposes_interrupt_control(self):
        source = (STATIC / "app.html").read_text(encoding="utf-8")
        self.assertEqual(source.count('id="interrupt-btn"'), 1)
        self.assertIn("/api/interrupt", source)
        self.assertIn("function doInterrupt()", source)

    def test_remote_voice_status_is_visible_and_accessible(self):
        source = (STATIC / "app.html").read_text(encoding="utf-8")
        self.assertEqual(source.count('id="voice-status"'), 1)
        self.assertIn('aria-live="polite"', source)
        self.assertIn("VOICE CHANNEL", source)
        self.assertIn("classList.add('recording')", source)
        self.assertGreater(source.index('id="voice-status"'), source.index("</nav>"))
        self.assertLess(source.index('id="voice-status"'), source.index('<div class="dash-pages">'))

    def test_remote_interrupt_is_authenticated_and_wired_to_voice_engine(self):
        server = (ROOT / "dashboard" / "server.py").read_text(encoding="utf-8")
        main = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn('@app.post("/api/interrupt")', server)
        self.assertIn('if not _auth(req):', server[server.index('@app.post("/api/interrupt")'):])
        self.assertIn("set_interrupt_callback", server)
        self.assertIn("set_interrupt_callback(self.interrupt)", main)

    def test_phone_microphone_capture_uses_silent_audio_output(self):
        source = (STATIC / "app.html").read_text(encoding="utf-8")
        self.assertIn("function _connectSilentAudioNode(node, ctx)", source)
        self.assertIn("mute.gain.value = 0", source)
        self.assertIn("_connectSilentAudioNode(nd, ctx)", source)
        self.assertIn("_connectSilentAudioNode(sp, ctx)", source)
        self.assertIn("if (_audioMute)", source)

    def test_remote_command_reports_delivery_errors(self):
        source = (STATIC / "app.html").read_text(encoding="utf-8")
        do_send = source[source.index("async function doSend()"):source.index("function doWake()")]
        self.assertIn("await _authFetch('/api/command'", do_send)
        self.assertIn("if (!response.ok)", do_send)
        self.assertIn("Command not delivered:", do_send)
        self.assertIn("Command delivered to the local JARVIS session.", do_send)

    def test_websocket_ignores_malformed_events_without_crashing(self):
        source = (STATIC / "app.html").read_text(encoding="utf-8")
        handler = source[source.index("ws.onmessage ="):source.index("function setStatus")]
        self.assertIn("try { m = JSON.parse(e.data); }", handler)
        self.assertIn("Ignored an unreadable dashboard event.", handler)

    def test_remote_dashboard_settings_can_revoke_other_devices(self):
        source = (STATIC / "app.html").read_text(encoding="utf-8")
        self.assertIn('data-page="settings"', source)
        self.assertIn('id="page-settings"', source)
        self.assertIn('id="devices-revoke"', source)
        self.assertIn("window.confirm(", source)
        self.assertIn("'/api/revoke-devices'", source)
        self.assertIn("This browser will remain connected.", source)
        self.assertIn("'settings'].includes(name)", source)

if __name__ == "__main__":
    unittest.main()
