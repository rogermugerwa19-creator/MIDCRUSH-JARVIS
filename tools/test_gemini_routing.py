"""Tests proving workflow calls can be restricted to the configured Gemini key."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import gemini


class GeminiRoutingTests(unittest.TestCase):
    def test_gemini_only_skips_configured_provider_rungs(self):
        with patch.object(gemini, "_provider_rungs",
                          side_effect=AssertionError("Gemini-only calls must not inspect provider rungs")), \
             patch.object(gemini, "_provider_call",
                          side_effect=AssertionError("Gemini-only calls must not use a provider")), \
             patch.object(gemini, "api_key", return_value="gemini-key"), \
             patch.object(gemini, "usable_rungs", side_effect=lambda ladder: list(ladder)[:1]), \
             patch.object(gemini, "_live_call", return_value=gemini._Reply("Gemini answer")):
            answer = gemini.call("workflow prompt", gemini_only=True, provider="external-sidecar")

        self.assertEqual(answer.text, "Gemini answer")

    def test_default_call_keeps_existing_provider_fallback(self):
        with patch.object(gemini, "_provider_settings", return_value=("external-sidecar", True)), \
             patch.object(gemini, "api_key", return_value="gemini-key"), \
             patch.object(gemini, "_provider_call",
                          return_value=gemini._Reply("sidecar answer")) as use_provider, \
             patch.object(gemini, "usable_rungs",
                          side_effect=lambda ladder: list(ladder)[:1]):
            answer = gemini.call("ordinary app prompt")

        self.assertEqual(answer.text, "sidecar answer")
        use_provider.assert_called_once()

    def test_text_and_as_json_forward_gemini_only(self):
        with patch.object(gemini, "call", return_value=gemini._Reply("  Gemini text  ")) as call:
            self.assertEqual(
                gemini.text("prompt", gemini_only=True),
                "Gemini text",
            )
        self.assertTrue(call.call_args.kwargs["gemini_only"])

        with patch.object(gemini, "call", return_value=gemini._Reply('{"ok": true}')) as call:
            self.assertEqual(
                gemini.as_json("prompt", gemini_only=True),
                {"ok": True},
            )
        self.assertTrue(call.call_args.kwargs["gemini_only"])

    def test_gemini_only_ignores_provider_prefix_passed_as_tier(self):
        with patch.object(gemini, "_provider_call",
                          side_effect=AssertionError("Gemini-only calls must not call a provider")), \
             patch.object(gemini, "api_key", return_value="gemini-key"), \
             patch.object(gemini, "usable_rungs", side_effect=lambda ladder: list(ladder)[:1]), \
             patch.object(gemini, "_live_call", return_value=gemini._Reply("Gemini answer")):
            answer = gemini.call(
                "workflow prompt",
                tier=gemini.PROVIDER_PREFIX + "external-sidecar",
                gemini_only=True,
            )

        self.assertEqual(answer.text, "Gemini answer")

    def test_gemini_only_without_gemini_key_fails_closed(self):
        with patch.object(gemini, "_provider_rungs",
                          side_effect=AssertionError("must not inspect providers")), \
             patch.object(gemini, "_provider_call",
                          side_effect=AssertionError("must not fall back to a provider")), \
             patch.object(gemini, "api_key", return_value=""):
            answer = gemini.call("workflow prompt", gemini_only=True)

        self.assertIsNone(answer)


if __name__ == "__main__":
    unittest.main(verbosity=2)
