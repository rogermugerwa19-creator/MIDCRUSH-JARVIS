"""Evidence-based diagnostics for JERVIS, Windows apps and browser surfaces.

This tool is read-only. It never clicks, types, changes settings, restarts
processes, reads protected fields, or exposes credential/configuration values.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import platform
import shutil
import sys
import time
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
    "application has stopped working",
    "is not responding",
    "not responding",
    "fatal error",
    "unhandled exception",
    "unexpected error",
    "failed to load",
    "cannot open",
    "could not open",
    "access is denied",
    "out of memory",
    "the application was unable to start",
    "side-by-side configuration is incorrect",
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


def _screen_diagnostics(
    max_controls: int = 24, target_app: str = ""
) -> tuple[list[str], object | None]:
    try:
        from core import screenview
        view = None
        if target_app:
            # App approval identifies an executable, not a window-title substring.
            # Titles are user-controlled text and can contain another app's name;
            # substring matching can therefore inspect the wrong process.
            wanted = (
                str(target_app).strip().replace(chr(92), "/")
                .rsplit("/", 1)[-1].casefold()
            )
            for pid, process, title in screenview.front_windows(80):
                process_exe = (
                    str(process or "").strip().replace(chr(92), "/")
                    .rsplit("/", 1)[-1].casefold()
                )
                if wanted and process_exe == wanted:
                    view = screenview.look(
                        budget_s=3.5, allow_ocr=True,
                        target_pid=int(pid), target_title=str(title or ""),
                    )
                    break
            if view is None:
                return [
                    f"Screen inspection refused: no visible window for the approved executable '{wanted}'.",
                    "Window titles and similarly named executables were not treated as approval.",
                    "No other application's content was inspected.",
                ], None
        else:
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
        f"Inspected app: {view.app or 'unknown'}; title={str(view.title or 'unknown')[:160]}; "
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
                "The current browser window exposes little accessible text. Native "
                "Windows UI Automation and screen inspection remain the default; "
                "deep DOM, JavaScript-console and network-request details are a "
                "separate optional capability."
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
    if target_app:
        approved_name = str(target_app).strip().casefold()
        windows = [
            (process, title) for process, title in windows
            if str(process or "").strip().casefold() == approved_name
        ]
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
        if not state.get("running"):
            started, start_message = bridge.start()
            state = bridge.status()
            if not started:
                return [
                    "Optional Chrome DevTools bridge could not start: "
                    + str(start_message)[:260],
                    "Native browser diagnostics will continue; no browser control "
                    "action was performed."
                ]
        # An already-installed extension retries while the local bridge is offline.
        # Give it a short window to reconnect; never install or enable it here.
        deadline = time.monotonic() + 3.0
        while not state.get("connected") and time.monotonic() < deadline:
            time.sleep(0.15)
            state = bridge.status()
    except Exception as exc:
        return ["Chrome bridge status unavailable: " + str(exc)]

    if not state.get("running"):
        reason = str(state.get("error") or "not started")
        return [
            "Optional Chrome DevTools bridge: unavailable (" + reason + ").",
            "Continuing with native Windows screen capture and accessibility diagnostics; "
            "no browser extension is required for ordinary browser control or visible-page checks.",
            "Deep JavaScript-console and network-request details are unavailable without an "
            "explicit browser debugging connection."
        ]
    if not state.get("connected"):
        return [
            "Optional Chrome DevTools bridge: not connected; this is not a control failure.",
            "Continuing with native Windows screen capture and accessibility diagnostics; "
            "do not ask the user to install an extension just to control or inspect visible browser content.",
            "Deep JavaScript-console and network-request details require a separate, explicitly "
            "authorized browser debugging connection."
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


_BROWSER_PROCESS_NAMES = {
    "chrome": {"chrome.exe", "chrome"},
    "edge": {"msedge.exe", "msedge"},
    "firefox": {"firefox.exe", "firefox", "waterfox.exe", "librewolf.exe", "zen.exe", "floorp.exe"},
    "brave": {"brave.exe", "brave"},
    "opera": {"opera.exe", "opera"},
    "vivaldi": {"vivaldi.exe", "vivaldi"},
    "chromium": {"chromium.exe", "chromium"},
}


def _browser_process_report() -> list[str]:
    """Summarise browser processes without exposing command lines or secrets."""
    try:
        import psutil
        wanted = {
            name.lower()
            for names in _BROWSER_PROCESS_NAMES.values()
            for name in names
        }
        grouped: dict[str, list[tuple[int, str]]] = {}
        for proc in psutil.process_iter(["pid", "name", "status"]):
            try:
                info = proc.info
                name = str(info.get("name") or "").lower()
                if name not in wanted:
                    continue
                family = next(
                    (family for family, names in _BROWSER_PROCESS_NAMES.items()
                     if name in names),
                    "browser",
                )
                grouped.setdefault(family, []).append((
                    int(info.get("pid") or 0),
                    str(info.get("status") or "unknown"),
                ))
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
            except Exception:
                continue
        if not grouped:
            return ["Browser processes: none of the supported browser processes are running."]
        rows = ["Running browser processes (process inventory; no focus change performed):"]
        for family in sorted(grouped):
            entries = grouped[family]
            pids = [str(pid) for pid, _status in entries[:8] if pid]
            rows.append(
                f"  {family}: {len(entries)} process(es); "
                f"PIDs={', '.join(pids) if pids else 'unavailable'}"
            )
        return rows
    except Exception as exc:
        return [
            "Browser process inventory unavailable: "
            f"{type(exc).__name__}: {exc}"
        ]


def _browser_window_report(
    current_view=None, max_windows: int = 4, allowed_process: str = ""
) -> list[str]:
    """Inspect browser accessibility trees by HWND while leaving focus untouched."""
    try:
        from core import screenview
        if getattr(screenview, "_OS", "") != "windows":
            return [
                "Background browser-window UI Automation is currently Windows-only.",
                "Foreground accessibility and screen diagnostics remain available on this platform."
            ]
        candidates = []
        for pid, process, title in screenview.front_windows(80):
            process_name = str(process or "").lower()
            title_name = str(title or "").lower()
            family = next(
                (name for name in _BROWSER_PROCESS_NAMES
                 if process_name in _BROWSER_PROCESS_NAMES[name]
                 or name in process_name),
                None,
            )
            if family is None and not any(
                marker in title_name for marker in
                ("google chrome", "microsoft edge", "mozilla firefox",
                 "brave", "opera", "vivaldi")
            ):
                continue
            candidates.append((int(pid), str(process or "browser"), str(title or ""), family or "browser"))

        if allowed_process:
            approved = str(allowed_process).strip().casefold()
            candidates = [
                item for item in candidates
                if str(item[1] or "").strip().casefold() == approved
            ]

        if not candidates:
            return [
                "Browser windows: no visible, non-minimised browser window for the approved app was found.",
                "JERVIS did not change focus. A minimised or closed window is not inspected."
            ]

        lines = [
            "Background-capable browser inspection: visible browser windows are queried "
            "through Windows UI Automation without activating them."
        ]
        for pid, process, title, family in candidates[:max(1, min(int(max_windows), 8))]:
            try:
                if (current_view is not None
                        and int(getattr(current_view, "pid", 0) or 0) == pid
                        and str(getattr(current_view, "title", "") or "") == title):
                    view = current_view
                else:
                    view = screenview.look(
                        budget_s=2.5, allow_ocr=False,
                        target_pid=pid, target_title=title,
                    )
                elements = [
                    el for el in (getattr(view, "elements", []) or [])
                    if not getattr(el, "protected", False)
                ]
                roles = Counter(str(getattr(el, "role", "unknown")) for el in elements)
                page_text = []
                for el in elements:
                    if str(getattr(el, "role", "")).lower() not in {"text", "button", "link", "window", "dialog"}:
                        continue
                    value = str(getattr(el, "name", "") or "").strip()
                    if value and value not in page_text:
                        page_text.append(value[:180])
                joined = " | ".join(page_text).lower()
                markers = [marker for marker in _ERROR_MARKERS if marker in joined]
                prefix = f"{family} window (pid={pid})"
                lines.append(
                    f"{prefix}: title={title[:140]!r}; source={getattr(view, 'source', 'none')}; "
                    f"degraded={bool(getattr(view, 'degraded', True))}; "
                    f"accessible_elements={len(elements)}; roles={dict(roles)}"
                )
                if markers:
                    lines.append("  Visible page error indicators: " + ", ".join(markers[:8]))
                elif page_text:
                    lines.append("  Visible accessible text: " + " | ".join(page_text[:10]))
                elif getattr(view, "reason", ""):
                    lines.append("  Inspection limitation: " + str(view.reason)[:260])
                else:
                    lines.append(
                        "  No readable page text was exposed by this window's accessibility tree."
                    )
            except Exception as exc:
                lines.append(
                    f"{family} window (pid={pid}) inspection failed: "
                    f"{type(exc).__name__}: {exc}"
                )
        return lines
    except Exception as exc:
        return ["Browser window inspection unavailable: " + f"{type(exc).__name__}: {exc}"]


def _application_process_ids(approved_app: str, limit: int = 8) -> tuple[list[int], int]:
    """Find only processes whose executable name matches the approved app."""
    target = str(approved_app or "").replace("\\", "/").rsplit("/", 1)[-1].strip().casefold()
    if not target:
        return [], 0
    try:
        from core import appidentity
        if not getattr(appidentity, "_PSUTIL", False):
            return [], 0
        matches = []
        for proc in appidentity.psutil.process_iter(["pid", "name"]):
            try:
                name = str((proc.info or {}).get("name") or "").casefold()
                if name == target:
                    matches.append(int((proc.info or {}).get("pid") or proc.pid))
            except (appidentity.psutil.NoSuchProcess, appidentity.psutil.AccessDenied):
                continue
            except Exception:
                continue
        return matches[:max(1, min(int(limit), 16))], len(matches)
    except Exception:
        return [], 0


def _application_process_health(pids: list[int]) -> list[str]:
    """Read resource and lifecycle metadata for the approved app's visible PIDs."""
    unique = list(dict.fromkeys(int(pid) for pid in pids if int(pid or 0) > 0))[:8]
    if not unique:
        return ["Process health: no visible process IDs were available."]
    try:
        from core import appidentity
        if not getattr(appidentity, "_PSUTIL", False):
            return ["Process health: psutil unavailable; process lifecycle metrics were skipped."]
        rows = []
        for pid in unique:
            try:
                proc = appidentity.psutil.Process(pid)
                with proc.oneshot():
                    name = proc.name()
                    status = proc.status()
                    memory = proc.memory_info().rss / (1024 * 1024)
                    threads = proc.num_threads()
                    created = time.strftime(
                        "%Y-%m-%d %H:%M:%S",
                        time.localtime(proc.create_time()),
                    )
                rows.append(
                    f"Process health ({name}, pid={pid}): status={status}; "
                    f"memory={memory:.1f} MB; threads={threads}; started={created}"
                )
            except Exception as exc:
                rows.append(
                    f"Process health (pid={pid}) unavailable: "
                    f"{type(exc).__name__}: {exc}"
                )
        return rows
    except Exception as exc:
        return ["Process health unavailable: " + f"{type(exc).__name__}: {exc}"]


def _application_window_responsiveness(pid: int, title: str = "") -> str:
    """Send harmless WM_NULL with a hard timeout; never activates or inputs."""
    try:
        from core import screenview
        if getattr(screenview, "_OS", "") != "windows":
            return "window responsiveness: Windows-only probe unavailable"
        hwnd, _selected_title = screenview._window_for_pid_windows(
            int(pid), str(title or "")
        )
        if not hwnd:
            return "window responsiveness: visible window handle unavailable"
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        result = ctypes.c_size_t()
        user32.SendMessageTimeoutW.argtypes = (
            wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
            wintypes.LPARAM, wintypes.UINT, wintypes.UINT,
            ctypes.POINTER(ctypes.c_size_t),
        )
        user32.SendMessageTimeoutW.restype = wintypes.LPARAM
        # WM_NULL (0) is a no-op. SMTO_ABORTIFHUNG bounds the wait to 900 ms.
        delivered = user32.SendMessageTimeoutW(
            wintypes.HWND(int(hwnd)), 0, 0, 0, 0x0002, 900,
            ctypes.byref(result),
        )
        if delivered:
            return "window responsiveness: responding to WM_NULL"
        return (
            "window responsiveness: Windows did not receive a response within "
            "900 ms (possible hang; confirm with Event Viewer evidence)"
        )
    except Exception as exc:
        return "window responsiveness probe unavailable: " + f"{type(exc).__name__}: {exc}"


def _application_event_log_report(approved_app: str) -> list[str]:
    """Read recent Windows Application crash/hang records for one approved EXE."""
    try:
        from core import screenview
        if getattr(screenview, "_OS", "") != "windows":
            return ["Windows Application event log: available only on Windows."]
        target_exe = str(approved_app or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
        if not target_exe or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", target_exe):
            return ["Windows Application event log: skipped; target executable was not safely identified."]
        script = (
            "$targetExe = $env:JERVIS_DIAG_TARGET; "
            "$events = Get-WinEvent -FilterHashtable @{LogName='Application'; "
            "Id=@(1000,1001,1002,33); StartTime=(Get-Date).AddDays(-7)} "
            "-MaxEvents 150 -ErrorAction SilentlyContinue | "
            "Where-Object { $_.Message -and "
            "$_.Message.IndexOf($targetExe, [StringComparison]::OrdinalIgnoreCase) -ge 0 } | "
            "Select-Object -First 8 TimeCreated,Id,ProviderName,LevelDisplayName,Message; "
            "if ($events) { $events | ConvertTo-Json -Depth 3 -Compress }"
        )
        env = os.environ.copy()
        env["JERVIS_DIAG_TARGET"] = target_exe
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        completed = subprocess.run(
            ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive",
             "-Command", script],
            capture_output=True, text=True, timeout=7, check=False,
            env=env, creationflags=flags,
        )
        if completed.returncode != 0:
            detail = (completed.stderr or "").strip().splitlines()
            return [
                "Windows Application event log query was unavailable: "
                + (detail[-1][:240] if detail else f"PowerShell exit {completed.returncode}")
            ]
        raw = (completed.stdout or "").strip()
        if not raw:
            return [
                f"Windows Application event log: no matching crash/hang records "
                f"for {target_exe} in the last 7 days."
            ]
        parsed = json.loads(raw)
        records = parsed if isinstance(parsed, list) else [parsed]
        rows = [f"Windows Application event log: {len(records)} matching record(s) for {target_exe} in the last 7 days."]
        for record in records[:8]:
            message = re.sub(r"\s+", " ", str(record.get("Message", "") or "")).strip()
            rows.append(
                f"  Event {record.get('Id', '?')} | {record.get('TimeCreated', '?')} | "
                f"{record.get('ProviderName', 'Windows')}: {message[:650]}"
            )
        return rows
    except subprocess.TimeoutExpired:
        return ["Windows Application event log query timed out after 7 seconds; no changes were made."]
    except FileNotFoundError:
        return ["Windows Application event log unavailable: PowerShell was not found."]
    except Exception as exc:
        return ["Windows Application event log unavailable: " + f"{type(exc).__name__}: {exc}"]


def _application_window_report(
    current_view=None, max_windows: int = 6, allowed_process: str = ""
) -> list[str]:
    """Inspect visible desktop-app windows through native UI Automation only."""
    try:
        from core import screenview
        if getattr(screenview, "_OS", "") != "windows":
            return [
                "Background application-window inspection is currently Windows-only.",
                "Foreground accessibility and screen diagnostics remain available on this platform.",
            ]
        approved = str(allowed_process or "").strip().casefold()
        approved_name = approved.replace("\\", "/").rsplit("/", 1)[-1] if approved else ""
        approved_process = approved_name
        if not approved_name:
            return [
                "App diagnostics stopped: JERVIS could not establish the approved app identity.",
                "No application windows, processes or event logs were inspected.",
            ]
        candidates = []
        for pid, process, title in screenview.front_windows(100):
            process_name = str(process or "").strip()
            if not process_name or screenview.is_own_pid(int(pid or 0)):
                continue
            process_exe = process_name.replace(chr(92), "/").rsplit("/", 1)[-1].casefold()
            if approved_name and process_exe != approved_name:
                # App-scoped approval must match the executable basename exactly.
                # Substring matching could expose a similarly named, unapproved app.
                continue
            candidates.append((int(pid), process_name, str(title or "")))
        lines = [
            "Native app inspection: visible windows are queried through Windows UI Automation without activating them."
        ]
        if not candidates:
            lines.append("Application windows: no visible window was found for the approved app.")
            lines.append("No other application's content was inspected and no focus was changed.")
        for pid, process, title in candidates[:max(1, min(int(max_windows), 8))]:
            try:
                if (
                    current_view is not None
                    and int(getattr(current_view, "pid", 0) or 0) == pid
                    and str(getattr(current_view, "title", "") or "") == title
                ):
                    view = current_view
                else:
                    view = screenview.look(
                        budget_s=2.2, allow_ocr=False,
                        target_pid=pid, target_title=title,
                    )
                elements = [
                    el for el in (getattr(view, "elements", []) or [])
                    if not getattr(el, "protected", False)
                ]
                roles = Counter(str(getattr(el, "role", "unknown")) for el in elements)
                actionable = [
                    el for el in elements
                    if getattr(el, "enabled", False)
                    and getattr(el, "interactable", False)
                ]
                focused = [el for el in elements if getattr(el, "focused", False)]
                visible_text = []
                for el in elements:
                    value = str(
                        getattr(el, "name", "") or getattr(el, "value", "") or ""
                    ).strip()
                    if value and value not in visible_text:
                        visible_text.append(value[:160])
                joined = " | ".join(visible_text).casefold()
                markers = [m for m in _ERROR_MARKERS if m in joined]
                lines.append(
                    f"App window ({process}, pid={pid}): title={title[:140]!r}; "
                    f"backend={getattr(view, 'source', 'none')}; "
                    f"degraded={bool(getattr(view, 'degraded', True))}; "
                    f"controls={len(elements)}; actionable={len(actionable)}; "
                    f"focused={len(focused)}; roles={dict(roles)}"
                )
                lines.append("  " + _application_window_responsiveness(pid, title))
                if markers:
                    lines.append("  Visible application error indicators: " + ", ".join(markers[:8]))
                if visible_text:
                    lines.append("  Visible control/text sample: " + " | ".join(visible_text[:10]))
                if not elements and getattr(view, "reason", ""):
                    lines.append("  Inspection limitation: " + str(view.reason)[:240])
                if focused:
                    labels = [
                        str(getattr(el, "name", "") or getattr(el, "value", "") or el.role)[:70]
                        for el in focused[:4]
                    ]
                    lines.append("  Focused controls: " + ", ".join(labels))
            except Exception as exc:
                lines.append(
                    f"App window ({process}, pid={pid}) inspection failed: "
                    f"{type(exc).__name__}: {exc}"
                )
        process_ids, process_count = _application_process_ids(
            approved_process or (candidates[0][1] if candidates else "")
        )
        lines.append(
            f"Approved app process inventory: {process_count} matching process(es); "
            f"inspected {len(process_ids)}."
        )
        lines.extend(_application_process_health(process_ids))
        lines.extend(_application_event_log_report(
            approved_process or (candidates[0][1] if candidates else "")
        ))
        return lines
    except Exception as exc:
        return ["Native application-window inspection unavailable: " + f"{type(exc).__name__}: {exc}"]



def _windows_privilege_report() -> list[str]:
    """Report current token elevation; do not elevate the whole assistant."""
    if platform.system() != "Windows":
        return ["Windows elevation: not applicable on this operating system."]
    try:
        import ctypes
        elevated = bool(ctypes.windll.shell32.IsUserAnAdmin())
        if elevated:
            return [
                "Windows privilege: JERVIS is running elevated (administrator token).",
                "Security note: browser page permissions and protected application boundaries still apply."
            ]
        return [
            "Windows privilege: standard (not elevated) token.",
            "This is appropriate for normal mouse, keyboard, UI Automation and visible browser diagnostics.",
            "Request elevation only for a specific operation that returns a verified access-denied error; "
            "administrator mode does not grant browser DOM or DevTools access."
        ]
    except Exception as exc:
        return ["Windows privilege state unavailable: " + f"{type(exc).__name__}: {exc}"]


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

    lines.extend(_windows_privilege_report())
    lines.extend(_browser_process_report())

    try:
        from core.browser_bridge import BrowserBridge
        bridge = BrowserBridge.shared().status()
        state = "connected" if bridge.get("connected") else (
            "optional bridge ready but not connected" if bridge.get("running")
            else "optional bridge not running"
        )
        lines.append("Optional Chrome DevTools bridge: " + state)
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


def _diagnostics_unchecked(
    parameters: dict | None = None,
    response=None,
    player=None,
    session_memory=None,
    approved_app: str = "",
) -> str:
    """Build a report after the relevant desktop app has been approved."""
    params = parameters or {}
    mode = str(params.get("mode", "full") or "full").strip().lower()
    if mode not in {"full", "screen", "browser", "browser_debug", "app_debug", "dependencies", "runtime"}:
        return outcome.failed(
            "diagnostics",
            "mode must be full, screen, browser, browser_debug, app_debug, dependencies or runtime",
        )

    try:
        lines = ["JERVIS DIAGNOSTIC REPORT (read-only)"]
        if mode in {"full", "runtime"}:
            lines.extend(_runtime_report(player))
        if mode in {"full", "dependencies"}:
            lines.append("Dependency health:")
            lines.extend(_dependencies())
        if mode in {"full", "screen", "browser", "browser_debug", "app_debug"}:
            screen_lines, view = _screen_diagnostics(
                max_controls=max(8, min(int(params.get("max_controls", 24)), 60)),
                target_app=approved_app,
            )
            lines.extend(screen_lines)
            if view is not None:
                lines.extend(_process_details(int(getattr(view, "pid", 0) or 0)))

            # Native browser diagnostics inventory every visible browser window
            # and inspect its Windows UIA tree by HWND. This does not steal focus.
            if mode in {"browser", "browser_debug"}:
                if mode == "browser_debug":
                    lines.append("Explicit browser-debug command: read-only inspection; no clicks, typing, navigation or settings changes were performed.")
                lines.extend(_browser_process_report())
                lines.extend(_browser_window_report(
                    current_view=view, allowed_process=approved_app
                ))
                lines.append(
                    "Browser diagnosis is native-only: Windows process inventory, "
                    "visible-window inspection and UI Automation. No browser extension "
                    "or extension bridge was contacted."
                )
            elif mode == "app_debug":
                lines.append(
                    "Explicit app-debug command: read-only native inspection; no clicks, typing, app restarts or settings changes were performed."
                )
                lines.extend(_application_window_report(
                    current_view=view,
                    allowed_process=approved_app or str(getattr(view, "app", "") or ""),
                ))
                lines.append(
                    "App diagnosis uses native Windows process/window inspection and UI Automation. "
                    "No browser extension or extension bridge was contacted."
                )
            elif (mode == "full" and view is not None and _is_browser_view(view)):
                lines.append(
                    "Browser surface detected. Native Windows accessibility and "
                    "screen diagnostics are available; no extension was contacted."
                )
        return "\n".join(lines)
    except Exception as exc:
        return outcome.failed(
            "diagnostics",
            f"diagnostic run failed: {type(exc).__name__}: {exc}",
            mode=mode,
        )



def diagnostics(
    parameters: dict | None = None,
    response=None,
    player=None,
    session_memory=None,
) -> str:
    """Read-only diagnostics; explicit browser_debug is user-authorized by the command itself."""
    params = parameters or {}
    mode = str(params.get("mode", "full") or "full").strip().lower()
    if mode not in {"full", "screen", "browser", "browser_debug", "app_debug", "dependencies", "runtime"}:
        return _diagnostics_unchecked(
            parameters, response=response, player=player,
            session_memory=session_memory,
        )

    if mode in {"full", "screen", "browser", "app_debug"}:
        from core import computer_use
        requested_app = str(params.get("target_app") or "").strip()
        _app_key, _label, executable = computer_use._resolve_app(requested_app)
        if not executable:
            return computer_use.with_app_permission(
                action="diagnose", target_app=requested_app, player=player,
                run=lambda: _diagnostics_unchecked(
                    parameters, response=response, player=player,
                    session_memory=session_memory, approved_app="",
                ),
            )
        return computer_use.with_app_permission(
            action="diagnose", target_app=executable, player=player,
            run=lambda: _diagnostics_unchecked(
                parameters, response=response, player=player,
                session_memory=session_memory, approved_app=executable,
            ),
        )

    # "Debug browser" is the user's explicit instruction to inspect browser
    # surfaces. Keep this mode read-only and do not interrupt with a second
    # per-app approval prompt.
    if mode == "browser_debug":
        return _diagnostics_unchecked(
            parameters, response=response, player=player,
            session_memory=session_memory, approved_app="",
        )

    return _diagnostics_unchecked(
        parameters, response=response, player=player,
        session_memory=session_memory,
    )


TOOL = {
    "name": "diagnostics",
    "description": (
        "Read-only deep diagnostics for JERVIS, any visible Windows desktop app, and browser surfaces without relying on browser extensions. "
        "Modes full, screen and browser request on-screen approval before reading the selected app's content; browser_debug is the user-invoked read-only browser inspection command and does not ask again; "
        "app_debug inspects the approved desktop app through native UI Automation, a bounded WM_NULL responsiveness probe, process health and recent Windows crash/hang event records; it is read-only. dependencies and runtime inspect system metadata only. "
        "Use mode='full' after an unexpected failure; mode='browser' to inventory "
        "running browsers and inspect visible browser windows without changing focus; "
        "mode='screen' for focus, UI Automation and desktop input problems; mode='app_debug' for read-only app/window/control/error diagnosis; "
        "mode='dependencies' for missing packages; mode='runtime' for registered "
        "tools, Windows elevation state and system resources. Reports evidence and likely fault "
        "areas. It never clicks, types, restarts, changes settings or reads protected fields."
    ),
    "brief": "Read-only diagnostics for JERVIS, apps, browsers, screen accessibility and dependencies.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "mode": {
                "type": "STRING",
                "description": "full | browser | browser_debug | app_debug | screen | dependencies | runtime (default full)"
            },
            "max_controls": {
                "type": "INTEGER",
                "description": "Maximum visible screen controls to inspect (8-60, default 24)"
            },
            "target_app": {
                "type": "STRING",
                "description": "Optional application name. App content is inspected only after this app's on-screen permission is approved."
            },
        },
        "required": [],
    },
    "handler": diagnostics,
}
