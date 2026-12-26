"""Offline safety tests for the WhatsApp Personal browser driver."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SPEC = importlib.util.spec_from_file_location(
    "whatsapp_core_tested", ROOT / "plugins" / "_whatsapp_core.py"
)
WA = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(WA)


class Locator:
    def __init__(self, visible=()):
        self.visible = list(visible)

    def count(self):
        return len(self.visible)

    @property
    def first(self):
        return self.nth(0)

    def nth(self, index):
        return self

    def is_visible(self):
        return True


class Page:
    def __init__(self, mapping):
        self.mapping = mapping

    def locator(self, selector):
        return self.mapping.get(selector, Locator())


def test_not_logged_in_fails_before_typing():
    transport = WA.WhatsAppPersonalTransport.__new__(WA.WhatsAppPersonalTransport)
    transport._page = Page({})
    ok, message = transport.send_message_to("Alex", "Hello")
    assert not ok
    assert "not linked" in message.lower()


def test_clean_normalizes_whitespace_and_case():
    assert WA.WhatsAppPersonalTransport._clean("  Alex   SMITH ") == "alex smith"


def test_recipient_header_requires_exact_line_or_phone_match():
    match = WA.WhatsAppPersonalTransport._matches_recipient
    assert match("Sam", "Sam\nonline")
    assert not match("Sam", "Samantha\nonline")
    assert match("+256 700 123456", " +256700123456\nlast seen recently")
    assert not match("+256 700 123456", "+256700123457")


def test_multiple_search_fields_are_not_guessed():
    transport = WA.WhatsAppPersonalTransport.__new__(WA.WhatsAppPersonalTransport)
    visible = object()
    transport._page = Page({
        '[data-testid="chat-list"]': Locator([visible]),
        '[data-testid="chat-list-search"]': Locator([visible, visible]),
    })
    assert transport._logged_in()
    assert transport._one_visible(('[data-testid="chat-list-search"]',)) is None


if __name__ == "__main__":
    test_not_logged_in_fails_before_typing()
    print("PASS test_not_logged_in_fails_before_typing")
    test_clean_normalizes_whitespace_and_case()
    print("PASS test_clean_normalizes_whitespace_and_case")
    test_recipient_header_requires_exact_line_or_phone_match()
    print("PASS test_recipient_header_requires_exact_line_or_phone_match")
    test_multiple_search_fields_are_not_guessed()
    print("PASS test_multiple_search_fields_are_not_guessed")
    print("All WhatsApp Personal safety tests passed.")
