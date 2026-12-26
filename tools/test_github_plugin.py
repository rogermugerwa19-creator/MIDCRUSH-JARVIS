"""Offline tests for the read-only GitHub connector."""
import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "github_plugin_tested", ROOT / "plugins" / "github.py"
)
PLUGIN = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PLUGIN)


class Response:
    def __init__(self, data, status=200):
        self._data = data
        self.status_code = status
        self.text = "mock response"

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def test_repository_list_filters_results():
    calls = []
    fake_requests = types.ModuleType("requests")
    fake_requests.get = lambda url, **kwargs: (
        calls.append((url, kwargs)) or Response([
            {"full_name": "owner/MIDCRUSH-JARVIS", "name": "MIDCRUSH-JARVIS",
             "description": "Desktop assistant", "private": True,
             "updated_at": "2026-12-26", "html_url": "https://github.com/owner/MIDCRUSH-JARVIS"},
            {"full_name": "owner/notes", "name": "notes", "description": "Personal notes",
             "private": False, "updated_at": "2026-12-25", "html_url": "https://github.com/owner/notes"},
        ])
    )
    old = sys.modules.get("requests")
    sys.modules["requests"] = fake_requests
    original = PLUGIN._token
    PLUGIN._token = lambda: "test-token"
    try:
        result = PLUGIN._list_repositories("assistant")
    finally:
        PLUGIN._token = original
        if old is None:
            sys.modules.pop("requests", None)
        else:
            sys.modules["requests"] = old
    assert "owner/MIDCRUSH-JARVIS" in result
    assert "owner/notes" not in result
    assert calls[0][1]["headers"]["Authorization"] == "Bearer test-token"


def test_pull_requests_are_read_only():
    fake_requests = types.ModuleType("requests")
    fake_requests.get = lambda url, **kwargs: Response([
        {"number": 4, "title": "Improve desktop controls", "state": "open",
         "html_url": "https://github.com/owner/repo/pull/4"}
    ])
    old = sys.modules.get("requests")
    sys.modules["requests"] = fake_requests
    original = PLUGIN._token
    PLUGIN._token = lambda: "test-token"
    try:
        result = PLUGIN._list_pull_requests("owner", "repo", "open")
    finally:
        PLUGIN._token = original
        if old is None:
            sys.modules.pop("requests", None)
        else:
            sys.modules["requests"] = old
    assert "#4 Improve desktop controls" in result
    assert not hasattr(PLUGIN, "_post")


def test_no_write_operations_are_exposed():
    operations = PLUGIN.PLUGIN["parameters"]["properties"]["operation"]["enum"]
    assert operations == [
        "list_repositories", "list_issues", "list_pull_requests", "repo_summary"
    ]
    assert "create_issue" not in operations
    assert "merge_pull_request" not in operations


def test_token_field_is_marked_secure():
    token_field = PLUGIN.PLUGIN_SETTINGS["fields"][0]
    assert token_field["key"] == "token"
    assert token_field["secure"] is True
    assert callable(PLUGIN.PLUGIN_SETTINGS["action"]["run"])


if __name__ == "__main__":
    for test_fn in (
        test_repository_list_filters_results,
        test_pull_requests_are_read_only,
        test_no_write_operations_are_exposed,
        test_token_field_is_marked_secure,
    ):
        test_fn()
        print(f"PASS {test_fn.__name__}")
    print("All GitHub connector tests passed.")
