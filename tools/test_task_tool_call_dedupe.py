"""Regression tests for per-response background task tool-call deduplication."""
import copy
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.tasks.engine import TaskEngine


class FakeStore:
    def __init__(self):
        self.task = {
            "id": "task-1",
            "agent": "general",
            "title": "Tool call cache test",
            "task": "Test repeated tool calls.",
            "status": "queued",
            "started": 0.0,
            "created": 1.0,
            "files": [],
            "notes_in": [],
            "wrap_up": False,
            "budget": {"minutes": 5, "rounds": 8},
            "used": {"seconds": 0.0, "rounds": 0},
        }
        self.turns = []

    def get(self, task_id):
        return copy.deepcopy(self.task) if task_id == self.task["id"] else None

    def mutate(self, task_id, fn):
        if task_id != self.task["id"]:
            return None
        fn(self.task)
        return copy.deepcopy(self.task)

    def load_turns(self, task_id):
        return copy.deepcopy(self.turns)

    def save_turns(self, task_id, turns):
        self.turns = copy.deepcopy(turns)


class FakeTools:
    def __init__(self):
        self.calls = []

    def declarations(self):
        return [{"name": "notes"}]

    def execute(self, name, args):
        self.calls.append((name, copy.deepcopy(args)))
        return f"fresh-result-{len(self.calls)}"


def run_engine(replies):
    store = FakeStore()
    tools = FakeTools()
    profile = SimpleNamespace(
        name="general", mode="", title="General", instructions="", tools=[]
    )
    engine = TaskEngine.__new__(TaskEngine)
    engine.store = store
    engine._flags = {"task-1": {"halt": False, "cancel": False, "pause": False, "finish": False}}
    engine._ask = lambda *args: replies.pop(0)
    engine._tools_factory = lambda task, selected_profile: tools
    engine.agents = lambda: {"general": profile}
    engine._system_prompt = lambda *args: "system"
    engine._clock = lambda: 10.0
    engine._notify = lambda *args: None
    engine._event = lambda *args: None
    engine._account = lambda *args: None
    engine._complete = lambda task_id, result: None
    engine._finish = lambda *args, **kwargs: None
    engine._park_paused = lambda *args: None
    engine._arg_hint = TaskEngine._arg_hint
    engine._run("task-1")
    return store, tools


def read_notes_call(call_id):
    return {"id": call_id, "name": "notes", "args": {"action": "read"}}


def test_identical_call_in_later_round_fetches_fresh_result():
    store, tools = run_engine([
        {"text": "", "calls": [read_notes_call("call-1")]},
        {"text": "", "calls": [read_notes_call("call-2")]},
        {"text": "Finished.", "calls": []},
    ])
    tool_turns = [turn for turn in store.turns if turn.get("role") == "tool"]
    assert len(tools.calls) == 2, "a later model round must execute the request again"
    assert [turn["results"][0]["result"] for turn in tool_turns] == [
        "fresh-result-1", "fresh-result-2"
    ]


def test_duplicate_calls_inside_one_response_execute_only_once():
    store, tools = run_engine([
        {"text": "", "calls": [read_notes_call("call-1"), read_notes_call("call-2")]},
        {"text": "Finished.", "calls": []},
    ])
    tool_turns = [turn for turn in store.turns if turn.get("role") == "tool"]
    assert len(tools.calls) == 1, "duplicate calls in one batch should share one result"
    assert len(tool_turns) == 1
    assert [item["result"] for item in tool_turns[0]["results"]] == [
        "fresh-result-1", "fresh-result-1"
    ]


if __name__ == "__main__":
    test_identical_call_in_later_round_fetches_fresh_result()
    print("PASS test_identical_call_in_later_round_fetches_fresh_result")
    test_duplicate_calls_inside_one_response_execute_only_once()
    print("PASS test_duplicate_calls_inside_one_response_execute_only_once")
    print("All task tool-call deduplication tests passed.")
