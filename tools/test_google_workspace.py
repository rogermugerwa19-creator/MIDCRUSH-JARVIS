"""Offline tests for the Google Workspace connector; no account or network needed."""
import base64
import importlib.util
import sys
import types
from email import message_from_bytes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "google_workspace_tested", ROOT / "plugins" / "google_workspace.py"
)
PLUGIN = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PLUGIN)


class _Request:
    def __init__(self, value):
        self.value = value

    def execute(self):
        return self.value


class _Drafts:
    def __init__(self):
        self.body = None

    def create(self, userId, body):
        self.body = body
        return _Request({"id": "draft-test-123"})


class _Users:
    def __init__(self, drafts):
        self._drafts = drafts

    def drafts(self):
        return self._drafts


class _Gmail:
    def __init__(self):
        self.drafts_api = _Drafts()

    def users(self):
        return _Users(self.drafts_api)


def test_gmail_draft_is_created_not_sent():
    api = _Gmail()
    original = PLUGIN._service
    PLUGIN._service = lambda name: api
    try:
        result = PLUGIN._gmail_draft({
            "to": "student@example.com",
            "subject": "Project update",
            "body": "The project draft is ready for review.",
        })
    finally:
        PLUGIN._service = original
    assert "draft-test-123" in result
    assert "NOT been sent" in result
    raw = api.drafts_api.body["message"]["raw"]
    decoded = base64.urlsafe_b64decode(raw.encode("ascii"))
    message = message_from_bytes(decoded)
    assert message["To"] == "student@example.com"
    assert message["Subject"] == "Project update"
    assert "ready for review" in message.get_payload(decode=True).decode()


def test_draft_requires_complete_fields():
    assert "needs a valid recipient" in PLUGIN._gmail_draft({
        "to": "not-an-email", "subject": "", "body": ""
    })


def test_google_api_versions_are_correct():
    calls = []
    fake_build = lambda name, version, **kwargs: calls.append((name, version)) or object()
    googleapiclient = types.ModuleType("googleapiclient")
    discovery = types.ModuleType("googleapiclient.discovery")
    discovery.build = fake_build
    googleapiclient.discovery = discovery
    old_package = sys.modules.get("googleapiclient")
    old_discovery = sys.modules.get("googleapiclient.discovery")
    sys.modules["googleapiclient"] = googleapiclient
    sys.modules["googleapiclient.discovery"] = discovery
    original = PLUGIN._load_credentials
    PLUGIN._load_credentials = lambda: object()
    try:
        for name in ("gmail", "calendar", "drive", "sheets", "youtube"):
            PLUGIN._service(name)
    finally:
        PLUGIN._load_credentials = original
        if old_package is None:
            sys.modules.pop("googleapiclient", None)
        else:
            sys.modules["googleapiclient"] = old_package
        if old_discovery is None:
            sys.modules.pop("googleapiclient.discovery", None)
        else:
            sys.modules["googleapiclient.discovery"] = old_discovery
    assert calls == [
        ("gmail", "v1"), ("calendar", "v3"), ("drive", "v3"),
        ("sheets", "v4"), ("youtube", "v3"),
    ]


def test_plugin_exposes_connect_button_and_read_only_scopes():
    assert callable(PLUGIN.PLUGIN_SETTINGS["action"]["run"])
    assert "https://www.googleapis.com/auth/spreadsheets.readonly" in PLUGIN._SCOPES
    assert not any(scope.endswith("/spreadsheets") for scope in PLUGIN._SCOPES)
    assert not any(scope.endswith("/gmail.send") for scope in PLUGIN._SCOPES)


if __name__ == "__main__":
    tests = [
        test_gmail_draft_is_created_not_sent,
        test_draft_requires_complete_fields,
        test_google_api_versions_are_correct,
        test_plugin_exposes_connect_button_and_read_only_scopes,
    ]
    for test_fn in tests:
        test_fn()
        print(f"PASS {test_fn.__name__}")
    print(f"All {len(tests)} Google Workspace tests passed.")
