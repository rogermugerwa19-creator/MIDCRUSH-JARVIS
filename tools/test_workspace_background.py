"""Tests for safe, research-only Workspace background task helpers."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from core.tasks import desktop


class FakeEngine:
    def __init__(self, tasks=None, researcher=True):
        self.tasks = tasks or []
        self.researcher = researcher
        self.started = None
        self.cancelled = []

    def agents(self, reload=False):
        return {"researcher": object()} if self.researcher else {"general": object()}

    def start(self, *args, **kwargs):
        self.started = (args, kwargs)
        return {"id": "ws-task-1", "status": "queued", "origin": "workspace"}

    def list(self, limit=20):
        return self.tasks[:limit]

    def cancel(self, task_id):
        self.cancelled.append(task_id)
        return True


def test_workspace_research_is_researcher_only_and_bounded(monkeypatch):
    engine = FakeEngine()
    monkeypatch.setattr(desktop, "ensure", lambda player=None: engine)
    task = desktop.start_workspace_research("Compare three official sources.", minutes=999)
    assert task["id"] == "ws-task-1"
    args, kwargs = engine.started
    assert args == ("Compare three official sources.",)
    assert kwargs["agent"] == "researcher"
    assert kwargs["minutes"] == 60
    assert kwargs["deliver"] == "panel"
    assert kwargs["origin"] == "workspace"


def test_workspace_research_rejects_missing_agent_and_empty_task(monkeypatch):
    engine = FakeEngine(researcher=False)
    monkeypatch.setattr(desktop, "ensure", lambda player=None: engine)
    for value in ("", "   ", "x" * 8001):
        try:
            desktop.start_workspace_research(value)
        except ValueError:
            continue
        raise AssertionError("invalid task should have been rejected")
    try:
        desktop.start_workspace_research("A valid research request.")
    except ValueError as exc:
        assert "researcher agent" in str(exc)
    else:
        raise AssertionError("missing researcher agent should be rejected")


def test_workspace_task_listing_filters_out_non_workspace_tasks(monkeypatch):
    engine = FakeEngine(tasks=[
        {"id": "a", "origin": "workspace", "status": "running"},
        {"id": "b", "origin": "chat", "status": "done"},
    ])
    monkeypatch.setattr(desktop, "ensure", lambda player=None: engine)
    assert [x["id"] for x in desktop.workspace_tasks()] == ["a"]


def test_cancel_targets_newest_active_workspace_task(monkeypatch):
    engine = FakeEngine(tasks=[
        {"id": "new", "origin": "workspace", "status": "running"},
        {"id": "old", "origin": "workspace", "status": "queued"},
        {"id": "other", "origin": "chat", "status": "running"},
    ])
    monkeypatch.setattr(desktop, "ensure", lambda player=None: engine)
    assert desktop.cancel_latest_workspace_task() == "new"
    assert engine.cancelled == ["new"]


if __name__ == "__main__":
    tests = (
        test_workspace_research_is_researcher_only_and_bounded,
        test_workspace_research_rejects_missing_agent_and_empty_task,
        test_workspace_task_listing_filters_out_non_workspace_tasks,
        test_cancel_targets_newest_active_workspace_task,
    )
    for fn in tests:
        fn()
        print("PASS", fn.__name__)
    print("All Workspace background tests passed.")
