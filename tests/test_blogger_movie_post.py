import unittest
from unittest.mock import MagicMock, patch

from actions import blogger_movie_post as blogger


class SourcePage:
    def __init__(self, data):
        self.data = data

    def evaluate(self, _script):
        return self.data


class BloggerMoviePostTests(unittest.TestCase):
    def test_movie_title_prefers_current_page_h1(self):
        page = SourcePage({
            "title": "Episode details | StreamSite",
            "h1": "The Last Journey (2025)",
            "og": "The Last Journey",
        })
        self.assertEqual(
            blogger._source_movie_title(page),
            "The Last Journey (2025)",
        )

    def test_movie_title_removes_site_suffix(self):
        page = SourcePage({
            "title": "Night Runner - Full Movie | Example",
            "h1": "",
            "og": "",
        })
        self.assertEqual(blogger._source_movie_title(page), "Night Runner - Full Movie")

    @patch("actions.blogger_movie_post.urllib.request.urlopen")
    def test_rejects_html_search_page_as_image(self, mocked_open):
        response = MagicMock()
        response.status = 200
        response.headers = {"Content-Type": "text/html; charset=utf-8"}
        response.read.return_value = b"<html>search results</html>"
        manager = MagicMock()
        manager.__enter__.return_value = response
        manager.__exit__.return_value = False
        mocked_open.return_value = manager

        self.assertFalse(blogger._valid_image_url("javascript:alert(1)"))
        self.assertFalse(blogger._valid_image_url("https://example.com/search?q=poster"))

    @patch("actions.blogger_movie_post.urllib.request.urlopen")
    def test_accepts_direct_image_response(self, mocked_open):
        response = MagicMock()
        response.status = 200
        response.headers = {"Content-Type": "image/jpeg"}
        response.read.return_value = b"\xff\xd8\xff" + (b"\x00" * 29)
        manager = MagicMock()
        manager.__enter__.return_value = response
        manager.__exit__.return_value = False
        mocked_open.return_value = manager

        self.assertTrue(blogger._valid_image_url("https://cdn.example/poster.jpg"))

    def test_tool_is_draft_only_and_exposes_two_steps(self):
        self.assertEqual(blogger.TOOL["name"], "blogger_movie_post")
        description = blogger.TOOL["description"].lower()
        self.assertIn("never publishes", description)
        self.assertIn("prepare", description)
        self.assertIn("create_draft", description)
        self.assertNotIn("pyautogui", description)


if __name__ == "__main__":
    unittest.main()
