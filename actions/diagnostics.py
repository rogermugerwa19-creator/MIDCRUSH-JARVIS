"""Evidence-based diagnostics for JERVIS, Windows apps and browser surfaces.

This tool is read-only. It never clicks, types, changes settings, restarts
processes, reads protected fields, or exposes credential/configuration values.
"""
from __future__ import annotations

import importlib.util
import platform
import shutil
import sys
from collections import Counter
from pathlib import Path

from core import outcome

_DEPENDENCIES = {
    "Windows UI Automation": ("pywinauto",),
    "Mouse and keyboard input": ("pyautogui",),
    "Clipboard fallback": ("pyperclip",),
    "Browser automation": ("playwright",),
    "Process inspection": ("psutil",),
    "Voice audio": ("sounddevice", "numpy"),
    "Gemini SDK": ("google.genai",),
    "JERVIS interface": ("PySide6",),
    "Screen image processing": ("PIL",),
    "Optional OCR": ("pytesseract",),
    "Wake word runtime": ("onnxruntime",),
}

_BROWSER_NAMES = {
    "chrome", "msedge", "edge", "firefox", "brave", "opera",
    "operagx", "vivaldi", "safari", "chromium",
}
_ERROR_MARKERS = (
    "this site can't be reached",
    "this site can’t be reached",
    "err_name_not_resolved",
    "err_connection_refused",
    "err_connection_reset",
    "err_timed_out",
    "err_ssl_protocol_error",
    "err_cert_",
    "aw, snap",
    "page isn't responding",
    "page is not responding",
    "application error",
    "internal server error",
    "502 bad gateway",
    "503 service unavailable",
    "404 not found",
)


def _module_available(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ModuleNotFoundError, ValueError):
        return False


def _dependencies() -> list[str]:
    rows = []
    for label, modules in _DEPENDENCIES.items():
        missing = [module for module in modules if not _module_available(module)]
        rows.append(
            f"{label}: " + (
                "READY" if not missing else "MISSING " + ", ".join(missing)
            )
        )
    return rows


def _process_details(pid: int) -> list[str]:
    if not pid:
        return ["Process details: no foreground PID was reported."]
    try:
        from core import appidentity
        if not getattr(appidentity, "_PSUTIL", False):
            return ["Process details: psutil is not installed; process metrics unavailable."]
        proc = appidentity.psutil.Process(int(pid))
        name = proc.name()
        exe = proc.exe()
        status = proc.status()
        memory = proc.memory_info().rss / (1024 * 1024)
        threads = proc.num_threads()
        return [
            f"Foreground process: {name}; pid={pid}; status={status}; "
            f"memory={memory:.1f} MB; threads={threads}",
            f"Executable: {exe}",
        ]
    except Exception as exc:
        return [f"Process details unavailable: {type(exc).__name__}: {exc}"]


def _screen_diagnostics(max_controls: int = 24) -> tuple[list[str], object | None]:
    try:
        from core import screenview
        view = screenview.look(budget_s=3.5, allow_ocr=True)
    except Exception as exc:
        return [
            f"Screen inspection FAILED: {type(exc).__name__}: {exc}",
            "Likely fault area: screen capture or accessibility backend.",
        ], None

    elements = list(getattr(view, "elements", []) or [])
    roles = Counter(str(getattr(el, "role", "unknown")) for el in elements)
    focused = [
        el for el in elements
        if getattr(el, "focused", False) and not getattr(el, "protected", False)
    ]
    browser_name = str(getattr(view, "app", "") or "").lower()
    browser = any(
        token in browser_name
        for token in _BROWSER_NAMES
    ) or any(token in str(getattr(view, "title", "")).lower()
             for token in (" - google chrome", " - microsoft edge", " - firefox"))

    lines = [
        f"Foreground: {view.app or 'unknown'}; title={str(view.title or 'unknown')[:160]}; "
        f"pid={view.pid or 0}",
        f"Screen backend: {view.source}; degraded={bool(view.degraded)}; "
        f"scan={float(getattr(view, 'scan_ms', 0.0)):.0f} ms",
        f"Window bounds: {getattr(view, 'window_rect', None)}; "
        f"virtual desktop={getattr(view, 'bounds', None)}",
        f"Accessibility controls: {len(elements)}; roles={dict(roles)}; "
        f"focused controls={len(focused)}",
        f"Screen-reader warning: {view.reason or 'none'}",
    ]

    if browser:
        lines.append("Browser surface: detected from foreground process/window title.")
        visible_text = []
        for el in elements:
            if getattr(el, "protected", False):
                continue
            value = str(
                getattr(el, "name", "") or getattr(el, "value", "") or ""
            ).strip()
            if value and value not in visible_text:
                visible_text.append(value[:180])
        visible_text = visible_text[:max(1, min(int(max_controls), 60))]
        joined = " | ".join(visible_text).lower()
        markers = [marker for marker in _ERROR_MARKERS if marker in joined]
        if markers:
            lines.append("Visible browser error indicators: " + ", ".join(markers[:8]))
            lines.append(
                "Likely fault area: page/network/server/certificate; inspect the "
                "visible error text and address before retrying."
            )
        elif len(visible_text) <= 2:
            lines.append(
                "Browser page text is not exposed through the current accessibility "
                "surface. DOM, console and network diagnostics require the browser "
                "bridge; do not claim the page was fully inspected."
            )
        else:
            lines.append("Visible page/control text sample: " + " | ".join(visible_text[:12]))

    if not elements:
        lines.append(
            "Likely fault area: accessibility provider unavailable, app is rendering "
            "a custom surface, or the wrong window has focus."
        )
    elif view.degraded:
        lines.append(
            "Likely fault area: partial accessibility scan or OCR fallback; avoid "
            "blind coordinate clicks until the target is visually verified."
        )
    if focused:
        names = [
            str(getattr(el, "name", "") or getattr(el, "value", "") or el.role)[:80]
            for el in focused[:5]
        ]
        lines.append("Focused control names: " + ", ".join(names))

    windows = list(getattr(view, "windows", []) or [])
    if windows:
        lines.append(
            "Visible windows: " + "; ".join(
                f"{proc}: {str(title)[:100]}" for proc, title in windows[:18]
            )
        )
    return lines, view



def _is_browser_view(view) -> bool:
    app = str(getattr(view, "app", "") or "").lower()
    title = str(getattr(view, "title", "") or "").lower()
    return any(name in app for name in _BROWSER_NAMES) or any(
        marker in title for marker in ("google chrome", "microsoft edge", "firefox", "brave")
    )


def _browser_bridge_report() -> list[str]:
    """Ask the authenticated extension for DOM and DevTools evidence when present."""
    try:
        from core.browser_bridge import BrowserBridge
        bridge = BrowserBridge.shared()
        state = bridge.status()
    except Exception as exc:
        return ["Chrome bridge status unavailable: " + str(exc)]

    if not state.get("running"):
        reason = str(state.get("error") or "not started")
        return [
            "Chrome extension bridge: server not running (" + reason + ").",
            "Full DOM/console/network diagnostics need the JERVIS Chrome extension."
        ]
    if not state.get("connected"):
        return [
            "Chrome extension bridge: server running, extension not connected.",
            "Load the repository browser_extension folder in chrome://extensions and grant its permissions."
        ]

    result = bridge.request("debug", timeout=20.0)
    if not result.get("ok"):
        return ["Chrome DevTools inspection failed: " + str(result.get("error") or "unknown error")]

    page = result.get("page") or {}
    devtools = result.get("devtools") or {}
    events = list(devtools.get("events") or [])
    lines = [
        "Chrome extension bridge: CONNECTED; DOM inspection completed.",
        "Page title=" + str(page.get("title") or "")[:140]
        + "; url=" + str(page.get("url") or "")[:240]
        + "; ready_state=" + str(page.get("ready_state") or "unknown")
        + "; visible_controls=" + str(len(page.get("controls") or []))
    ]
    alerts = [str(item)[:260] for item in (page.get("alerts") or [])[:10]]
    if alerts:
        lines.append(outcome.untrusted("Chrome page alerts/errors", " | ".join(alerts)))
    if events:
        event_lines = []
        for event in events[-35:]:
            kind = str(event.get("kind") or "event")
            details = " ".join(
                key + "=" + str(event.get(key))[:180]
                for key in ("status", "error", "message", "resource", "url", "line")
                if event.get(key) is not None
            )
            event_lines.append(kind + ": " + (details or "event recorded"))
        lines.append(outcome.untrusted("Chrome DevTools events", "\n".join(event_lines)))
    else:
        lines.append("No console/network errors were observed during this short capture window.")
    if page.get("page_text"):
        lines.append(outcome.untrusted("Chrome page text", str(page.get("page_text"))[:1800]))
    return lines


def _runtime_report(player=None) -> list[str]:
    lines = [
        f"JERVIS runtime: Python {sys.version.split()[0]}; "
        f"OS={platform.platform()}; architecture={platform.machine()}",
        f"Executable: {sys.executable}",
    ]
    try:
        catalog = player.tool_catalog() if player and callable(
            getattr(player, "tool_catalog", None)
        ) else []
        names = sorted({
            str(item.get("name", ""))
            for item in catalog
            if isinstance(item, dict) and item.get("name")
        })
        lines.append(
            f"Registered tools: {len(names)}" +
            (("; " + ", ".join(names[:45])) if names else "")
        )
    except Exception as exc:
        lines.append(f"Tool registry inspection unavailable: {type(exc).__name__}: {exc}")

    try:
        plugin_rows = player.get_plugins() if player and callable(
            getattr(player, "get_plugins", None)
        ) else []
        valid_plugins = [row for row in plugin_rows if isinstance(row, dict) and row.get("valid")]
        enabled_plugins = [row for row in valid_plugins if row.get("enabled")]
        invalid_plugins = [row for row in plugin_rows if isinstance(row, dict) and not row.get("valid")]
        lines.append(
            f"Plugins: {len(valid_plugins)} valid; {len(enabled_plugins)} enabled; "
            f"{len(invalid_plugins)} failed to load"
        )
        for row in invalid_plugins[:12]:
            lines.append(
                "Plugin load failure: " + str(row.get("name") or row.get("file") or "unknown")
                + " - " + str(row.get("error") or "no error detail")[:240]
            )
    except Exception as exc:
        lines.append(f"Plugin registry inspection unavailable: {type(exc).__name__}: {exc}")

    try:
        from core.browser_bridge import BrowserBridge
        bridge = BrowserBridge.shared().status()
        state = "connected" if bridge.get("connected") else (
            "server ready, extension not connected" if bridge.get("running")
            else "server not running"
        )
        lines.append("Chrome bridge: " + state)
        if bridge.get("error"):
            lines.append("Chrome bridge startup error: " + str(bridge.get("error"))[:300])
    except Exception as exc:
        lines.append("Chrome bridge status unavailable: " + str(exc))

    try:
        import psutil
        memory = psutil.virtual_memory()
        lines.append(
            f"System memory: {memory.percent:.0f}% used; "
            f"{memory.available / (1024**3):.1f} GB available"
        )
        root = Path.home().anchor or str(Path.home())
        disk = psutil.disk_usage(root)
        lines.append(
            f"System disk: {disk.percent:.0f}% used; "
            f"{disk.free / (1024**3):.1f} GB free"
        )
    except Exception as exc:
        lines.append(f"System resource metrics unavailable: {type(exc).__name__}: {exc}")

    for command in ("chrome", "msedge", "firefox", "git"):
        found = shutil.which(command)
        if found:
            lines.append(f"Executable lookup {command}: {found}")
    return lines


def diagnostics(
    parameters: dict | None = None,
    response=None,
    player=None,
    session_memory=None,
) -> str:
    """Read-only system, app, screen, browser and dependency diagnostics."""
    params = parameters or {}
    mode = str(params.get("mode", "full") or "full").strip().lower()
    if mode not in {"full", "screen", "browser", "dependencies", "runtime"}:
        return outcome.failed(
            "diagnostics",
            "mode must be full, screen, browser, dependencies or runtime",
        )

    try:
        lines = ["JERVIS DIAGNOSTIC REPORT (read-only)"]
        if mode in {"full", "runtime"}:
            lines.extend(_runtime_report(player))
        if mode in {"full", "dependencies"}:
            lines.append("Dependency health:")
            lines.extend(_dependencies())
        if mode in {"full", "screen", "browser"}:
            screen_lines, view = _screen_diagnostics(
                max_controls=max(8, min(int(params.get("max_controls", 24)), 60))
            )
            if mode == "browser" and view is not None:
                app = str(getattr(view, "app", "") or "").lower()
                title = str(getattr(view, "title", "") or "").lower()
                if not any(name in app or name in title for name in _BROWSER_NAMES):
                    lines.append(
                        "Browser target warning: the foreground window does not "
                        "look like a supported browser. Bring Chrome/your browser "
                        "forward before browser diagnostics."
                    )
            lines.extend(screen_lines)
            if view is not None:
                lines.extend(_process_details(int(getattr(view, "pid", 0) or 0)))
                if mode == "browser" or (mode == "full" and _is_browser_view(view)):
                    try:
                        from actions.browser_control import _detect_foreground_browser
                        active_browser = _detect_foreground_browser()
                    except Exception:
                        active_browser = None
                    if active_browser and active_browser != "chrome":
                        lines.append(
                            "Chrome DevTools bridge not used: the detected foreground browser is "
                            + active_browser + ". No other browser was inspected."
                        )
                    elif active_browser == "chrome" or "chrome" in str(getattr(view, "app", "")).lower() or (
                        mode == "browser" and not _is_browser_view(view)
                    ):
                        lines.extend(_browser_bridge_report())
                    else:
                        lines.append("Chrome DevTools bridge not used: no Chrome foreground window was identified.")
        return "\n".join(lines)
    except Exception as exc:
        return outcome.failed(
            "diagnostics",
            f"diagnostic run failed: {type(exc).__name__}: {exc}",
            mode=mode,
        )


TOOL = {
    "name": "diagnostics",
    "description": (
        "Read-only deep diagnostics for JERVIS, Windows apps and browser surfaces. "
        "Use mode='full' after an unexpected failure; mode='browser' for Chrome or "
        "browser issues; mode='screen' for focus, UI Automation and desktop input "
        "problems; mode='dependencies' for missing packages; mode='runtime' for "
        "registered tools and system resources. Reports evidence and likely fault "
        "areas. It never clicks, types, restarts, changes settings or reads protected fields."
    ),
    "brief": "Read-only diagnostics for JERVIS, apps, browsers, screen accessibility and dependencies.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "mode": {
                "type": "STRING",
                "description": "full | browser | screen | dependencies | runtime (default full)"
            },
            "max_controls": {
                "type": "INTEGER",
                "description": "Maximum visible screen controls to inspect (8-60, default 24)"
            },
        },
        "required": [],
    },
    "handler": diagnostics,
}
