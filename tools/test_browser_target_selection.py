"""Unit tests for safe browser target selection; no browser is launched."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions.browser_control import _unique_actionable


class FakeElement:
    def __init__(self, visible=True, enabled=True):
        self.visible = visible
        self.enabled = enabled

    async def is_visible(self):
        return self.visible

    async def is_enabled(self):
        return self.enabled


class FakeLocator:
    def __init__(self, elements):
        self.elements = elements

    async def count(self):
        return len(self.elements)

    def nth(self, index):
        return self.elements[index]


class UniqueActionableTests(unittest.IsolatedAsyncioTestCase):
    async def test_one_visible_enabled_match_is_returned(self):
        expected = FakeElement()
        locator = FakeLocator([FakeElement(visible=False), expected])
        target, state, count = await _unique_actionable(locator)
        self.assertIs(target, expected)
        self.assertEqual((state, count), ("one", 1))

    async def test_multiple_actionable_matches_are_ambiguous(self):
        locator = FakeLocator([FakeElement(), FakeElement()])
        target, state, count = await _unique_actionable(locator)
        self.assertIsNone(target)
        self.assertEqual(state, "ambiguous")
        self.assertEqual(count, 2)

    async def test_hidden_and_disabled_matches_are_not_actionable(self):
        locator = FakeLocator([
            FakeElement(visible=False),
            FakeElement(enabled=False),
        ])
        target, state, count = await _unique_actionable(locator)
        self.assertIsNone(target)
        self.assertEqual((state, count), ("none", 0))

    async def test_empty_locator_returns_none(self):
        target, state, count = await _unique_actionable(FakeLocator([]))
        self.assertIsNone(target)
        self.assertEqual((state, count), ("none", 0))


if __name__ == "__main__":
    unittest.main()
