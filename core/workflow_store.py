"""Persistent, atomic storage for JARVIS connected-app workflows.

Workflow records are intentionally separate from the research-task store: they
have different execution and restart semantics, especially around external
writes whose outcome may be uncertain after a crash.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import threading
import time
from pathlib import Path
from typing import Any

_FINISHED = {"completed", "partial", "failed", "cancelled", "needs_review"}
_ACTIVE = {"queued", "planning", "running", "awaiting_confirmation", "paused"}
_JOB_ID = re.compile(r"^[A-Za-z0-9_-]{1,48}$")


def default_workflow_root() -> Path:
    """Resolve a writable data path consistently for source and frozen builds."""
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
    else:
        base = Path(__file__).resolve().parent.parent
    return base / "memory" / "workflows"


def _copy(value: dict) -> dict:
    return json.loads(json.dumps(value, ensure_ascii=False))


def _read(path: Path) -> dict | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    return value if isinstance(value, dict) else None


class WorkflowStore:
    """One JSON file per workflow, serialized by a re-entrant process lock."""

    def __init__(self, root: Path | None = None, keep_finished: int = 25):
        self.root = Path(root) if root is not None else default_workflow_root()
        self.keep_finished = max(1, int(keep_finished))
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._jobs: dict[str, dict] = {}
        for path in self.root.glob("*.json"):
            data = _read(path)
            if not isinstance(data, dict):
                continue
            job_id = str(data.get("job_id") or "")
            if _JOB_ID.fullmatch(job_id) and path.stem == job_id:
                self._jobs[job_id] = data
        with self._lock:
            self._prune_locked()

    def _path(self, job_id: str) -> Path:
        value = str(job_id or "")
        if not _JOB_ID.fullmatch(value):
            raise ValueError("Workflow job_id must contain 1–48 letters, numbers, underscores or hyphens.")
        return self.root / f"{value}.json"

    def _write_locked(self, job_id: str, data: dict) -> None:
        path = self._path(job_id)
        temp = path.with_name(path.name + ".tmp")
        temp.write_text(
            json.dumps(data, ensure_ascii=False, indent=1),
            encoding="utf-8",
        )
        try:
            for attempt in range(5):
                try:
                    os.replace(temp, path)
                    return
                except PermissionError:
                    if attempt == 4:
                        raise
                    time.sleep(0.05 * (attempt + 1))
        finally:
            # A failed replace must not damage the last committed record.
            try:
                temp.unlink()
            except OSError:
                pass

    def create(self, job: dict) -> dict:
        if not isinstance(job, dict):
            raise TypeError("Workflow job must be a dictionary.")
        record = _copy(job)
        job_id = str(record.get("job_id") or "")
        self._path(job_id)
        record["job_id"] = job_id
        with self._lock:
            if job_id in self._jobs:
                raise ValueError(f"Workflow job {job_id} already exists.")
            self._write_locked(job_id, record)
            self._jobs[job_id] = record
            self._prune_locked()
            return _copy(record)

    def get(self, job_id: str) -> dict | None:
        with self._lock:
            record = self._jobs.get(str(job_id or ""))
            return _copy(record) if record is not None else None

    def update(self, job_id: str, **fields) -> dict | None:
        key = str(job_id or "")
        with self._lock:
            current = self._jobs.get(key)
            if current is None:
                return None
            updated = _copy(current)
            updated.update(fields)
            updated["job_id"] = key
            # Persist first. If the atomic replacement fails, leave both the
            # in-memory snapshot and the previous on-disk JSON untouched.
            self._write_locked(key, updated)
            self._jobs[key] = updated
            self._prune_locked()
            return _copy(updated)

    def all(self, limit: int | None = None) -> list[dict]:
        with self._lock:
            records = sorted(
                self._jobs.values(),
                key=lambda item: (float(item.get("updated") or item.get("created") or 0), 
                                  str(item.get("job_id") or "")),
                reverse=True,
            )
            if limit is not None:
                records = records[:max(0, int(limit))]
            return [_copy(record) for record in records]

    def recover_interrupted(self) -> list[dict]:
        """Mark every nonterminal execution as review-required; never replay it."""
        recovered = []
        with self._lock:
            for job_id, current in list(self._jobs.items()):
                status = str(current.get("status") or "").lower()
                if status not in _ACTIVE:
                    continue
                updated = _copy(current)
                updated["recovered_from_status"] = status
                updated["status"] = "needs_review"
                updated["interrupted_at"] = time.time()
                updated["updated"] = updated["interrupted_at"]
                if not str(updated.get("report") or "").strip():
                    if status in {"running", "awaiting_confirmation"}:
                        updated["report"] = (
                            "JARVIS restarted while a connector step was running or waiting "
                            "for HUD approval. The uncertain action was not retried. Review "
                            "the current step and check the external app before requesting "
                            "any repeat action."
                        )
                    else:
                        updated["report"] = (
                            "JARVIS restarted before this workflow finished. It was marked "
                            "for review and was not resumed automatically. Review the saved "
                            "steps before continuing."
                        )
                steps = updated.get("steps")
                if isinstance(steps, list):
                    index = updated.get("current_step")
                    try:
                        index = int(index) - 1
                    except (TypeError, ValueError):
                        index = -1
                    if 0 <= index < len(steps) and isinstance(steps[index], dict):
                        if steps[index].get("state") in {"running", "awaiting_confirmation"}:
                            steps[index]["state"] = "needs_review"
                            steps[index]["note"] = (
                                "JARVIS restarted before the external action outcome was known. "
                                "It was not retried."
                            )
                self._write_locked(job_id, updated)
                self._jobs[job_id] = updated
                recovered.append(_copy(updated))
        return recovered

    def _prune_locked(self) -> None:
        finished = sorted(
            (item for item in self._jobs.values()
             if str(item.get("status") or "").lower() in _FINISHED),
            key=lambda item: (float(item.get("updated") or item.get("created") or 0),
                              str(item.get("job_id") or "")),
        )
        for old in finished[:-self.keep_finished]:
            job_id = str(old.get("job_id") or "")
            self._jobs.pop(job_id, None)
            try:
                self._path(job_id).unlink()
            except OSError:
                pass
            shutil.rmtree(self.root / job_id, ignore_errors=True)
