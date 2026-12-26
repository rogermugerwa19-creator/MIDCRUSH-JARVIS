"""Offline tests for the secure JARVIS Phone Companion connector."""
import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "phone_companion_tested", ROOT / "plugins" / "phone_companion.py"
)
PLUGIN = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PLUGIN)


class FakeClient:
    calls = []
    responses = {}

    @classmethod
    def from_code(cls, code):
        assert code.startswith("jarvis-cloud://")
        return cls()

    def request(self, method, route, payload):
        self.calls.append((method, route, payload))
        value = self.responses.get(route, {})
        if isinstance(value, Exception):
            raise value
        return value


def install_fake_cloud(monkeypatch_code="jarvis-cloud://host:7443/secret#fingerprint"):
    FakeClient.calls = []
    FakeClient.responses = {
        "hello": {"server": "jarvis-cloud", "name": "JARVIS", "desktop_online": True,
                  "telegram_configured": True},
        "diag": {"desktop": {"host": "DESKTOP"}, "jobs_running": 2},
        "jobs": {"jobs": [{"id": "j1", "status": "running", "title": "Research"}]},
        "schedule": {"result": "Reminder scheduled."},
        "briefing": {"ok": True},
    }
    cloud = types.ModuleType("core.cloud")
    cloud.Client = FakeClient
    sys.modules["core.cloud"] = cloud
    secure = types.ModuleType("plugins._secure_store")
    secure.load_secret = lambda _name: monkeypatch_code
    secure.save_secret = lambda _name, _value: None
    sys.modules["plugins._secure_store"] = secure


def test_status_reads_cloud_and_desktop_state():
    install_fake_cloud()
    result = PLUGIN.run({"operation": "status"})
    assert "Cloud: connected" in result
    assert "Desktop online: yes" in result
    assert "Background jobs running: 2" in result
    assert [c[1] for c in FakeClient.calls] == ["hello", "diag"]


def test_jobs_lists_recent_cloud_jobs():
    install_fake_cloud()
    result = PLUGIN.run({"operation": "jobs"})
    assert "j1 [running] Research" in result


def test_schedule_reminder_validates_before_network_call():
    install_fake_cloud()
    result = PLUGIN.run({"operation": "schedule_reminder", "reminder": "Call home",
                         "date": "not-a-date", "time": "25:90"})
    assert "Use date YYYY-MM-DD" in result
    assert FakeClient.calls == []


def test_schedule_reminder_uses_cloud_schedule_route():
    install_fake_cloud()
    import datetime
    future = datetime.datetime.now() + datetime.timedelta(days=2)
    result = PLUGIN.run({"operation": "schedule_reminder", "reminder": "Call home",
                         "date": future.strftime("%Y-%m-%d"), "time": "18:30"})
    assert result == "Reminder scheduled."
    assert FakeClient.calls[-1][1] == "schedule"
    assert FakeClient.calls[-1][2]["reminder"] == "Call home"
    assert FakeClient.calls[-1][2]["at"].endswith("18:30")
    assert "time" not in FakeClient.calls[-1][2]


def test_briefing_is_requested_from_cloud():
    install_fake_cloud()
    assert PLUGIN.run({"operation": "briefing"}) == "Phone briefing requested from JARVIS Cloud."
    assert FakeClient.calls[-1][1] == "briefing"


if __name__ == "__main__":
    for fn in (
        test_status_reads_cloud_and_desktop_state,
        test_jobs_lists_recent_cloud_jobs,
        test_schedule_reminder_validates_before_network_call,
        test_schedule_reminder_uses_cloud_schedule_route,
        test_briefing_is_requested_from_cloud,
    ):
        fn()
        print(f"PASS {fn.__name__}")
    print("All Phone Companion tests passed.")
