"""Offline safety tests for the WhatsApp Personal browser driver."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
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
        return self.visible[index]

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
    test_multiple_search_fields_are_not_guessed()
    print("PASS test_multiple_search_fields_are_not_guessed")
    print("All WhatsApp Personal safety tests passed.")
