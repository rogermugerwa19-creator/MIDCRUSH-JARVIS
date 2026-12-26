"""Authenticated loopback bridge between JERVIS and its installed Chrome extension.

The server binds only to 127.0.0.1. The extension has a fixed manifest key and
is the only accepted Origin. A random bearer token is persisted outside the
repository under the user's JERVIS profile directory.
"""
from __future__ import annotations

import json
import os
import queue
import secrets
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

EXTENSION_ID = "pnmkoiiafbiamnnhadlmefecjhkdbhmg"
HOST = "127.0.0.1"
PORT = 8765
POLL_TIMEOUT = 5.0
COMMAND_TIMEOUT = 18.0


class BrowserBridge:
    _shared = None
    _shared_lock = threading.Lock()

    @classmethod
    def shared(cls) -> "BrowserBridge":
        with cls._shared_lock:
            if cls._shared is None:
                cls._shared = cls()
            return cls._shared

    def __init__(self):
        self._lock = threading.RLock()
        self._queue: queue.Queue = queue.Queue()
        self._pending: dict[str, tuple[threading.Event, dict]] = {}
        self._server = None
        self._thread = None
        self._last_poll = 0.0
        self._last_error = ""
        self._token = self._load_token()

    @staticmethod
    def _token_path() -> Path:
        root = Path.home() / ".jarvis_profiles"
        root.mkdir(parents=True, exist_ok=True)
        return root / "browser_bridge.token"

    def _load_token(self) -> str:
        path = self._token_path()
        try:
            token = path.read_text(encoding="utf-8").strip()
            if len(token) >= 48:
                return token
        except OSError:
            pass
        token = secrets.token_urlsafe(48)
        temp = path.with_suffix(".tmp")
        temp.write_text(token, encoding="utf-8")
        try:
            os.chmod(temp, 0o600)
        except OSError:
            pass
        temp.replace(path)
        return token

    def start(self) -> tuple[bool, str]:
        with self._lock:
            if self._server is not None:
                return True, "already running"
            bridge = self

            class Handler(BaseHTTPRequestHandler):
                server_version = "JERVISBrowserBridge/1"
                sys_version = ""

                def log_message(self, *_args):
                    return

                def _origin_ok(self) -> bool:
                    return self.headers.get("Origin", "") == (
                        "chrome-extension://" + EXTENSION_ID
                    )

                def _send(self, status: int, payload: dict | None = None):
                    body = json.dumps(payload or {}).encode("utf-8")
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Access-Control-Allow-Origin",
                                     "chrome-extension://" + EXTENSION_ID)
                    self.send_header("Vary", "Origin")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    if body:
                        self.wfile.write(body)

                def _authorized(self) -> bool:
                    return (
                        self._origin_ok()
                        and secrets.compare_digest(
                            self.headers.get("Authorization", ""),
                            "Bearer " + bridge._token,
                        )
                    )

                def do_OPTIONS(self):
                    if not self._origin_ok():
                        self._send(403, {"error": "origin refused"})
                        return
                    self.send_response(204)
                    self.send_header("Access-Control-Allow-Origin",
                                     "chrome-extension://" + EXTENSION_ID)
                    self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                    self.send_header("Access-Control-Allow-Headers",
                                     "Authorization, Content-Type")
                    self.send_header("Access-Control-Max-Age", "600")
                    self.end_headers()

                def do_GET(self):
                    path = urlparse(self.path).path
                    if not self._origin_ok():
                        self._send(403, {"error": "origin refused"})
                        return
                    if path == "/bootstrap":
                        self._send(200, {"token": bridge._token, "extension_id": EXTENSION_ID})
                        return
                    if not self._authorized():
                        self._send(401, {"error": "unauthorized"})
                        return
                    if path == "/health":
                        connected = time.monotonic() - bridge._last_poll < 12.0
                        self._send(200, {
                            "ok": True, "connected": connected,
                            "last_seen_seconds": (
                                round(time.monotonic() - bridge._last_poll, 1)
                                if bridge._last_poll else None
                            ),
                        })
                        return
                    if path == "/poll":
                        bridge._last_poll = time.monotonic()
                        try:
                            command = bridge._queue.get(timeout=POLL_TIMEOUT)
                            self._send(200, command)
                        except queue.Empty:
                            self._send(200, {"idle": True})
                        return
                    self._send(404, {"error": "not found"})

                def do_POST(self):
                    if not self._origin_ok() or not self._authorized():
                        self._send(401, {"error": "unauthorized"})
                        return
                    if urlparse(self.path).path != "/result":
                        self._send(404, {"error": "not found"})
                        return
                    try:
                        size = int(self.headers.get("Content-Length", "0"))
                        if size < 2 or size > 2_000_000:
                            raise ValueError("invalid payload size")
                        data = json.loads(self.rfile.read(size).decode("utf-8"))
                        command_id = str(data.get("id", ""))
                        result = data.get("result")
                        if not command_id or not isinstance(result, dict):
                            raise ValueError("invalid result payload")
                    except Exception as exc:
                        self._send(400, {"error": str(exc)})
                        return
                    with bridge._lock:
                        pending = bridge._pending.get(command_id)
                        if pending:
                            event, slot = pending
                            slot.update(result)
                            event.set()
                    self._send(200, {"accepted": bool(pending)})

            try:
                self._server = ThreadingHTTPServer((HOST, PORT), Handler)
                self._server.daemon_threads = True
                self._server.timeout = 0.5
                self._thread = threading.Thread(
                    target=self._server.serve_forever,
                    name="JERVIS-BrowserBridge",
                    daemon=True,
                )
                self._thread.start()
                self._last_error = ""
                return True, f"listening on http://{HOST}:{PORT}"
            except OSError as exc:
                self._server = None
                self._last_error = f"{type(exc).__name__}: {exc}"
                return False, self._last_error

    @property
    def connected(self) -> bool:
        return bool(self._server and self._last_poll
                    and time.monotonic() - self._last_poll < 12.0)

    def status(self) -> dict:
        return {
            "running": self._server is not None,
            "connected": self.connected,
            "host": HOST,
            "port": PORT,
            "extension_id": EXTENSION_ID,
            "last_seen_seconds": (
                round(time.monotonic() - self._last_poll, 1)
                if self._last_poll else None
            ),
            "error": self._last_error,
        }

    def request(self, operation: str, arguments: dict | None = None,
                timeout: float = COMMAND_TIMEOUT) -> dict:
        if not self._server:
            return {"ok": False, "error": "The local browser bridge server is not running."}
        if not self.connected:
            return {"ok": False, "error": "The Chrome extension is not connected."}
        command_id = uuid.uuid4().hex
        event = threading.Event()
        slot: dict = {}
        with self._lock:
            self._pending[command_id] = (event, slot)
        command = {
            "id": command_id,
            "operation": str(operation),
            "arguments": arguments or {},
            "issued_at": time.time(),
        }
        try:
            self._queue.put(command, timeout=1.0)
            if not event.wait(max(1.0, min(float(timeout), 45.0))):
                return {
                    "ok": False,
                    "error": f"Browser extension timed out during {operation}.",
                    "timeout": True,
                }
            return slot
        except Exception as exc:
            return {"ok": False, "error": f"Bridge request failed: {exc}"}
        finally:
            with self._lock:
                self._pending.pop(command_id, None)

    def stop(self) -> None:
        with self._lock:
            server, self._server = self._server, None
            if server is not None:
                try:
                    server.shutdown()
                    server.server_close()
                except Exception:
                    pass
            for event, slot in self._pending.values():
                slot.update({"ok": False, "error": "JERVIS is shutting down."})
                event.set()
            self._pending.clear()
            while True:
                try:
                    self._queue.get_nowait()
                except queue.Empty:
                    break


def start() -> tuple[bool, str]:
    return BrowserBridge.shared().start()


def status() -> dict:
    return BrowserBridge.shared().status()


def request(operation: str, arguments: dict | None = None,
            timeout: float = COMMAND_TIMEOUT) -> dict:
    return BrowserBridge.shared().request(operation, arguments, timeout)
