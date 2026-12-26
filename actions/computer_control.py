#computer_control.py
import io
import json
import platform
import re
import string
import subprocess
import sys

if platform.system() == "Windows":
    _WIN_HIDE: dict = {"creationflags": subprocess.CREATE_NO_WINDOW}
else:
    _WIN_HIDE: dict = {}
import time
import random
from pathlib import Path

from core import appidentity, outcome
from core.lazyimport import LazyModule, installed

# pyautogui and pyperclip are imported on first USE, not at launch — see
# core/lazyimport.py for why and for what stays the same. The flags still mean
# "is it installed?" and still answer without importing anything.
_PYAUTOGUI = installed("pyautogui")
_PYPERCLIP = installed("pyperclip")


def _configure_pyautogui(module) -> None:
    """Settings that used to sit beside the import, run once when it happens."""
    module.FAILSAFE = True
    module.PAUSE    = 0.05


pyautogui = LazyModule("pyautogui", _configure_pyautogui)
pyperclip = LazyModule("pyperclip")

def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


_BASE         = _base_dir()
_CONFIG_PATH  = _BASE / "config" / "api_keys.json"
_MEMORY_PATH  = _BASE / "memory" / "long_term.json"

def _load_config() -> dict:
    try:
        return json.loads(_CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}

def _platform_os() -> str:
    return {"Windows": "windows", "Darwin": "mac", "Linux": "linux"}.get(
        platform.system(), "linux"
    )

def _get_os() -> str:
    return _load_config().get("os_system", _platform_os()).lower()


def _get_api_key() -> str:
    from memory.config_manager import get_gemini_key
    return str(get_gemini_key() or "")


_SAFE_SCREENSHOT_ROOTS = (
    Path.home(),
)

def _safe_screenshot_path(requested: str | None) -> Path:
    fallback = Path.home() / "Desktop" / "jarvis_screenshot.png"
    if not requested:
        return fallback
    try:
        p = Path(requested).expanduser().resolve()
        for root in _SAFE_SCREENSHOT_ROOTS:
            if p.is_relative_to(root.resolve()):
                p.parent.mkdir(parents=True, exist_ok=True)
                return p
    except Exception:
        pass
    return fallback

def _require_pyautogui():
    """Refuse early, with the sentence that says what to install.

    The import itself is the module `__getattr__`'s job; this stays exactly
    what it was — the check that turns a missing optional dependency into an
    instruction rather than a traceback.
    """
    if not _PYAUTOGUI:
        raise RuntimeError("PyAutoGUI not installed. Run: pip install pyautogui")


def _require_pyperclip() -> bool:
    """Is the clipboard usable? Returns a bool rather than raising, because
    every caller already has a hotkey fallback written for the case where it
    is not — turning that into an exception would break the path built to
    survive it."""
    return _PYPERCLIP

_FIRST_NAMES = [
    "Alex", "Jordan", "Taylor", "Morgan", "Casey", "Riley", "Drew", "Quinn",
    "Avery", "Blake", "Cameron", "Dakota", "Emerson", "Finley", "Harper",
]
_LAST_NAMES = [
    "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller",
    "Davis", "Wilson", "Moore", "Taylor", "Anderson", "Thomas", "Jackson",
]
_DOMAINS = ["gmail.com", "yahoo.com", "outlook.com", "proton.me", "mail.com"]


def _random_data(data_type: str) -> str:
    dt = data_type.lower().strip()

    if dt == "first_name":
        return random.choice(_FIRST_NAMES)

    if dt == "last_name":
        return random.choice(_LAST_NAMES)

    if dt == "name":
        return f"{random.choice(_FIRST_NAMES)} {random.choice(_LAST_NAMES)}"

    if dt == "email":
        first = random.choice(_FIRST_NAMES).lower()
        last  = random.choice(_LAST_NAMES).lower()
        num   = random.randint(10, 999)
        return f"{first}.{last}{num}@{random.choice(_DOMAINS)}"

    if dt == "username":
        return f"{random.choice(_FIRST_NAMES).lower()}{random.randint(100, 9999)}"

    if dt == "password":
        chars = string.ascii_letters + string.digits + "!@#$%"
        raw   = (
            random.choice(string.ascii_uppercase)
            + random.choice(string.digits)
            + random.choice("!@#$%")
            + "".join(random.choices(chars, k=9))
        )
        return "".join(random.sample(raw, len(raw)))

    if dt == "phone":
        return f"+1{random.randint(200,999)}{random.randint(1_000_000, 9_999_999)}"

    if dt == "birthday":
        y = random.randint(1980, 2000)
        m = random.randint(1, 12)
        d = random.randint(1, 28)
        return f"{m:02d}/{d:02d}/{y}"

    if dt == "address":
        num    = random.randint(100, 9999)
        street = random.choice(["Main St", "Oak Ave", "Park Blvd", "Elm St", "Cedar Ln"])
        return f"{num} {street}"

    if dt == "zip_code":
        return str(random.randint(10000, 99999))

    if dt == "city":
        return random.choice(["New York", "Los Angeles", "Chicago", "Houston", "Phoenix"])

    return f"random_{data_type}_{random.randint(1000, 9999)}"

def _user_profile() -> dict:
    """Read identity fields from long-term memory."""
    try:
        if _MEMORY_PATH.exists():
            data     = json.loads(_MEMORY_PATH.read_text(encoding="utf-8"))
            identity = data.get("identity", {})
            return {k: v.get("value", "") for k, v in identity.items()}
    except Exception:
        pass
    return {}

def _screenact_result(result, success: str) -> str:
    """Translate a verified input-layer result without inventing success."""
    if not result.ok:
        return f"{result.action} failed: {result.error or str(result)}"
    warning = "; ".join(result.warnings or [])
    return success + (f" (warning: {warning})" if warning else "")


def _type(text: str, interval: float = 0.03) -> str:
    # Use Unicode-aware input and the same focus/own-window checks as screen
    # control. interval remains accepted for compatibility with old callers.
    from core import screenact
    result = screenact.type_text(text)
    return _screenact_result(
        result, f"Typed: {str(text)[:60]}{'…' if len(str(text)) > 60 else ''}"
    )


def _smart_type(text: str, clear_first: bool = True) -> str:
    # Clear only an OS-identified focused edit field. Ctrl+A without one can
    # select an entire document or every file in Explorer.
    from core import screenact, screen_agent, screenview
    target = None
    try:
        view = screen_agent.look()
        focused = [
            element for element in view.elements
            if element.focused and element.enabled
            and element.role in (screenview.ROLE_EDIT, screenview.ROLE_COMBOBOX)
        ]
        if len(focused) == 1:
            target = focused[0]
        elif len(focused) > 1:
            return "Smart-type refused: more than one focused text field was reported; choose the field explicitly."
    except Exception:
        # A failed accessibility read must not turn into an unsafe select-all.
        target = None

    result = screenact.type_text(
        text, target=target,
        clear_first=bool(clear_first and target is not None),
    )
    message = _screenact_result(
        result, f"Smart-typed: {str(text)[:60]}{'…' if len(str(text)) > 60 else ''}"
    )
    if result.ok and clear_first and target is None:
        message += " (existing contents were left intact because no focused text field could be identified)"
    return message


def _click(x=None, y=None, button: str = "left", clicks: int = 1) -> str:
    from core import screenact
    if x is None or y is None:
        try:
            current = screenact.pyautogui.position()
            x, y = int(current.x), int(current.y)
        except Exception as exc:
            return f"Click failed: could not read the current pointer position: {exc}"
    target = screenact.Point(int(x), int(y), origin="vision", label="requested coordinates")
    result = screenact.click(target, button=button, clicks=clicks)
    verb = "Double-clicked" if clicks == 2 else "Clicked"
    return _screenact_result(result, f"{verb} ({int(x)}, {int(y)}) [{button}]")


def _hotkey(*keys) -> str:
    from core import screenact
    chord = "+".join(str(key).strip() for key in keys if str(key).strip())
    result = screenact.press(chord)
    return _screenact_result(result, f"Hotkey: {chord}")


def _press(key: str, presses: int = 1) -> str:
    from core import screenact
    count = max(1, min(int(presses or 1), 50))
    result = screenact.press(str(key or "enter"), presses=count)
    return _screenact_result(result, f"Pressed: {key}" + (f" ×{count}" if count > 1 else ""))


def _scroll(direction: str = "down", amount: int = 3) -> str:
    from core import screenact
    result = screenact.scroll(direction=direction, amount=amount)
    return _screenact_result(result, f"Scrolled {direction} ×{amount}")


def _move(x: int, y: int, duration: float = 0.3) -> str:
    from core import screenact
    target = screenact.Point(int(x), int(y), origin="vision", label="requested coordinates")
    result = screenact.hover(target)
    return _screenact_result(result, f"Mouse → ({int(x)}, {int(y)})")


def _drag(x1: int, y1: int, x2: int, y2: int, duration: float = 0.5) -> str:
    from core import screenact
    start = screenact.Point(int(x1), int(y1), origin="vision", label="drag start")
    end = screenact.Point(int(x2), int(y2), origin="vision", label="drag destination")
    result = screenact.drag(start, end, duration=duration)
    return _screenact_result(result, f"Dragged ({x1},{y1}) → ({x2},{y2})")


def _clipboard_get() -> str:
    if _require_pyperclip():
        return pyperclip.paste()
    _hotkey("ctrl", "c")
    time.sleep(0.2)
    return "(copied — pyperclip unavailable for read)"


def _clipboard_paste(text: str) -> str:
    # Use Unicode-aware input without replacing the user's clipboard.
    from core import screenact
    result = screenact.type_text(str(text if text is not None else ""))
    return _screenact_result(
        result, f"Pasted: {str(text)[:60]}{'…' if len(str(text)) > 60 else ''}"
    )


def _screenshot(save_path: str | None = None) -> str:
    _require_pyautogui()
    path = _safe_screenshot_path(save_path)
    img  = pyautogui.screenshot()
    img.save(str(path))
    return f"Screenshot saved: {path}"


def _clear_field() -> str:
    # Never send Ctrl+A/Delete to an unidentified foreground window.
    from core import screenact, screen_agent, screenview
    try:
        view = screen_agent.look()
        focused = [
            element for element in view.elements
            if element.focused and element.enabled
            and element.role in (screenview.ROLE_EDIT, screenview.ROLE_COMBOBOX)
        ]
    except Exception as exc:
        return f"Field clear refused: the focused field could not be identified ({exc})."
    if len(focused) != 1:
        return "Field clear refused: focus one text field first; no contents were changed."
    result = screenact.type_text("", target=focused[0], clear_first=True)
    return _screenact_result(result, "Field cleared")


def _window_title_matches(actual: str, requested: str) -> bool:
    """Case-insensitive substring match for a visible top-level window title."""
    return bool(actual and requested and requested.strip().casefold() in actual.strip().casefold())


def _window_title_matches(actual: str, requested: str) -> bool:
    """Case-insensitive substring match for a visible top-level window title."""
    return bool(actual and requested and requested.strip().casefold() in actual.strip().casefold())


def _focus_window(title: str) -> str:
    """Focus an existing Windows window through Win32 APIs, not PowerShell.

    Windows may refuse foreground activation when another process owns the
    foreground lock. Report that failure rather than claiming success.
    """
    os_name = _get_os()

    if os_name == "windows":
        if not title or not title.strip():
            return outcome.failed("computer_control", "a window title is required",
                                  operation="focus_window")
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.WinDLL("user32", use_last_error=True)
            callback_type = ctypes.WINFUNCTYPE(
                wintypes.BOOL, wintypes.HWND, wintypes.LPARAM
            )
            EnumWindows = user32.EnumWindows
            EnumWindows.argtypes = [callback_type, wintypes.LPARAM]
            EnumWindows.restype = wintypes.BOOL
            GetWindowTextLengthW = user32.GetWindowTextLengthW
            GetWindowTextLengthW.argtypes = [wintypes.HWND]
            GetWindowTextLengthW.restype = ctypes.c_int
            GetWindowTextW = user32.GetWindowTextW
            GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
            GetWindowTextW.restype = ctypes.c_int
            IsWindowVisible = user32.IsWindowVisible
            IsWindowVisible.argtypes = [wintypes.HWND]
            IsWindowVisible.restype = wintypes.BOOL
            ShowWindow = user32.ShowWindow
            ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
            SetForegroundWindow = user32.SetForegroundWindow
            SetForegroundWindow.argtypes = [wintypes.HWND]
            SetForegroundWindow.restype = wintypes.BOOL
            GetForegroundWindow = user32.GetForegroundWindow
            GetForegroundWindow.restype = wintypes.HWND

            wanted = title.casefold().strip()
            matches = []

            @callback_type
            def visit(hwnd, _):
                if not IsWindowVisible(hwnd):
                    return True
                length = GetWindowTextLengthW(hwnd)
                if length <= 0:
                    return True
                buffer = ctypes.create_unicode_buffer(length + 1)
                GetWindowTextW(hwnd, buffer, length + 1)
                actual = buffer.value.strip()
                if _window_title_matches(actual, wanted):
                    matches.append((hwnd, actual))
                return True

            if not EnumWindows(visit, 0):
                return outcome.failed(
                    "computer_control", "Windows could not enumerate open windows",
                    operation="focus_window",
                )
            if not matches:
                return outcome.failed(
                    "computer_control", f"no visible window matched '{title}'",
                    operation="focus_window",
                )

            hwnd, actual_title = matches[0]
            ShowWindow(hwnd, 9)  # SW_RESTORE
            if not SetForegroundWindow(hwnd):
                return outcome.failed(
                    "computer_control",
                    f"Windows refused to focus '{actual_title}' (foreground lock)",
                    operation="focus_window",
                )
            time.sleep(0.15)
            foreground = GetForegroundWindow()
            check = ctypes.create_unicode_buffer(512)
            GetWindowTextW(foreground, check, len(check))
            if foreground != hwnd:
                return outcome.failed(
                    "computer_control",
                    f"focus was not verified; foreground window is '{check.value}'",
                    operation="focus_window",
                )
            return outcome.done(
                "computer_control", f"Focused and verified window: {actual_title}",
                operation="focus_window", verification="GetForegroundWindow read-back",
            )
        except Exception as e:
            return outcome.failed(
                "computer_control",
                f"native Windows window focus failed: {type(e).__name__}: {e}",
                operation="focus_window",
            )

    if os_name == "mac":
        script = (
            f'tell application "System Events" to '
            f'set frontmost of (first process whose name contains "{title}") to true'
        )
        try:
            subprocess.run(
                ["osascript", "-e", script],
                capture_output=True, timeout=5,
            )
            time.sleep(0.3)
            return f"Focused window: {title}"
        except Exception as e:
            return f"focus_window (macOS) failed: {e}"

    if os_name == "linux":
        try:
            result = subprocess.run(
                ["wmctrl", "-a", title],
                capture_output=True, timeout=5,
            )
            if result.returncode == 0:
                time.sleep(0.3)
                return f"Focused window: {title}"
        except FileNotFoundError:
            pass
        try:
            result = subprocess.run(
                ["xdotool", "search", "--name", title, "windowactivate"],
                capture_output=True, timeout=5,
            )
            time.sleep(0.3)
            return f"Focused window: {title}"
        except FileNotFoundError:
            return "focus_window (Linux) requires wmctrl or xdotool"
        except Exception as e:
            return f"focus_window (Linux) failed: {e}"

    return f"focus_window: unknown OS '{os_name}'"
def _close_app(app_name: str, confirmed_index: int | None = None) -> str:
    """Close the application the user named — that one, and never this one.

    THE BUG THIS REPLACES
        `computer_settings.close_app` was two lines:

            if _OS == "Darwin": pyautogui.hotkey("command", "q")
            else:               pyautogui.hotkey("alt", "f4")

        No target. It sent Alt+F4 to whatever window had focus, and while
        somebody is talking to the assistant the window with focus is very
        often the assistant — which is why people reported that asking it to
        close an app closed JARVIS itself. It also returned nothing at all, so
        the model announced a success it had no information about.

        The keystroke is not fixable by aiming it better. "The focused window"
        is the wrong idea: the user named an application, so the application is
        what should be found and asked to close.

    HOW THIS ONE BEHAVES
        * The name is matched against what is actually RUNNING — no list of
          applications, so anything on any machine in any country works.
        * The assistant's own process tree is never a candidate. When the only
          thing matching is the assistant, that is said out loud rather than
          obeyed.
        * Two equally good matches is a question, not a coin toss. Closing the
          wrong window loses somebody's unsaved work.
        * It asks politely — WM_CLOSE on Windows, SIGTERM elsewhere — so an
          application with unsaved changes gets to say so, and it NEVER
          escalates to a kill.
        * It then checks whether the process is gone, and answers `done` only
          if it is.
    """
    app_name = (app_name or "").strip()
    if not app_name:
        return outcome.failed("close_app", "no application name was given")

    if not appidentity._PSUTIL:
        return outcome.failed(
            "close_app",
            "psutil is not installed, so running applications cannot be found "
            "- run: pip install psutil",
            app=app_name,
        )

    matches = appidentity.running(app_name)

    if not matches:
        # Nothing, or nothing that is not us. Telling those two apart matters:
        # "it is not running" and "the only thing by that name is me" need
        # completely different sentences.
        including_self = appidentity.running(app_name, include_self=True)
        if any(m.is_self for m in including_self):
            return outcome.failed(
                "close_app",
                "the only thing matching that name is the assistant itself, "
                "and it will not close itself - if the user really wants the "
                "assistant closed they should close its window themselves",
                app=app_name,
            )
        return outcome.failed(
            "close_app",
            "no running application matches that name - it may already be "
            "closed, or be running under a different name",
            app=app_name,
        )

    # Group by process NAME, because twenty `opera.exe` are one application
    # with nineteen helpers, not twenty applications — and closing "Opera"
    # means all of them. `matches` is already best-first, so insertion order
    # here ranks the groups.
    by_name: dict[str, list] = {}
    for match in matches:
        by_name.setdefault(match.label, []).append(match)

    ranked = list(by_name.items())          # [(name, [matches...]), ...]
    target_name, group = ranked[0]

    # Two DIFFERENT applications that answer equally well is a question, not a
    # coin toss. Only when they tie: "discord" beating "discordcanary" on an
    # exact match is a clear winner and interrupting the user to confirm it
    # would be the assistant refusing to do an unambiguous thing.
    if len(ranked) > 1 and not confirmed_index:
        best_score = group[0].score
        tied = [name for name, ms in ranked if ms[0].score == best_score]
        if len(tied) > 1:
            return outcome.ask(
                "close_app",
                f"more than one application matches '{app_name}' equally well: "
                f"{', '.join(tied[:4])} - which one should be closed?",
                app=app_name, candidates=len(tied),
            )
        print(f"[ComputerControl] close_app: '{app_name}' -> {target_name} "
              f"(also matched: {', '.join(n for n, _ in ranked[1:5])})")

    closed, still_open, reason = 0, 0, ""
    for match in group:
        gone, detail = appidentity.request_close(match)
        if gone:
            closed += 1
        else:
            still_open += 1
            reason = reason or detail

    if closed and not still_open:
        return outcome.done(
            "close_app", app=app_name, closed=target_name,
            processes=closed, verified=True,
        )

    if closed and still_open:
        # Partly gone. Common and benign for multi-process applications: the
        # window is shut and a background helper is taking its time. Said as
        # `unverified` because that is exactly what it is.
        return outcome.unverified(
            "close_app",
            f"{closed} of {closed + still_open} processes closed; the rest are "
            f"still running - {reason}",
            app=app_name, closed=target_name,
        )

    return outcome.failed(
        "close_app", reason or "the application did not close",
        app=app_name, matched=target_name,
    )


def _screen_find(description: str) -> tuple[int, int] | None:
    api_key = _get_api_key()
    if not api_key:
        print("[ComputerControl] ⚠️ No API key for screen_find")
        return None

    try:
        from google import genai
        from google.genai import types as gtypes

        _require_pyautogui()
        w, h  = pyautogui.size()
        img   = pyautogui.screenshot()
        buf   = io.BytesIO()
        img.save(buf, format="PNG")
        image_bytes = buf.getvalue()

        prompt = (
            f"This is a screenshot of a {w}×{h} pixel screen. "
            f"Locate the UI element described as: '{description}'. "
            f"Reply with ONLY the center coordinates as: x,y "
            f"If the element is not visible, reply: NOT_FOUND"
        )

        from core import gemini
        response = gemini.call(
            [gtypes.Part.from_bytes(data=image_bytes, mime_type="image/png"), prompt],
            tier=gemini.FAST, timeout_ms=20_000,
        )
        if response is None:
            return None

        text = (response.text or "").strip()
        if "NOT_FOUND" in text.upper():
            return None

        match = re.search(r"(\d+)\s*,\s*(\d+)", text)
        if match:
            return int(match.group(1)), int(match.group(2))

    except Exception as e:
        print(f"[ComputerControl] ⚠️ screen_find failed: {e}")

    return None

def computer_control(
    parameters: dict,
    response=None,
    player=None,
    session_memory=None,
) -> str:
    """
    Dispatch table for all computer control actions.

    parameters keys (all optional unless noted):
      action        : (required) one of the actions listed below
      text          : text to type or paste
      x, y          : screen coordinates
      button        : 'left' | 'right' (default: left)
      keys          : hotkey string, e.g. 'ctrl+c'
      key           : single key name, e.g. 'enter'
      direction     : 'up' | 'down' | 'left' | 'right'
      amount        : scroll amount (default: 3)
      seconds       : wait duration
      title         : window title fragment for focus_window
      description   : natural-language element description for screen_find/click/type
      type          : data type for random_data
      field         : memory field name for user_data
      clear_first   : bool, clear field before typing (default: true)
      path          : save path for screenshot (must be inside home dir)

    Actions:
      type          — type text at cursor
      smart_type    — clear field + type (clipboard-backed)
      click         — left click
      double_click  — double left click
      right_click   — right click
      move          — move mouse
      drag          — drag between two screen coordinates
      drag          — click-drag between two points
      hotkey        — key combination
      press         — single key
      scroll        — scroll the wheel
      copy          — read clipboard
      paste         — write + paste clipboard
      screenshot    — capture screen (safe path only)
      wait          — sleep N seconds
      clear_field   — select-all + delete
      focus_window  — bring window to foreground
      screen_find   — accessibility-first finder (vision fallback; returns coordinates)
      screen_click  — find and click one unique visible control
      screen_type   — type into an OS-identified text field and verify its contents
      random_data   — generate fake form data
      user_data     — pull real data from memory
    """
    params = parameters or {}
    action = params.get("action", "").lower().strip()

    if not action:
        return "No action specified for computer_control."

    if player:
        # Terminal, not the HUD: the activity log is for the conversation and
        # for problems, not a receipt for every keystroke. See
        # core/outcome.is_problem().
        print(f"[ComputerControl] {action}")

    print(f"[ComputerControl] {action}  {params}")

    try:

        if action == "type":
            return _type(params.get("text", ""))

        if action == "smart_type":
            return _smart_type(
                params.get("text", ""),
                clear_first=params.get("clear_first", True),
            )

        if action in ("click", "left_click"):
            return _click(params.get("x"), params.get("y"), "left", 1)

        if action == "double_click":
            return _click(params.get("x"), params.get("y"), "left", 2)

        if action == "right_click":
            return _click(params.get("x"), params.get("y"), "right", 1)

        if action == "move":
            if "x" not in params or "y" not in params:
                return "Move refused: both x and y coordinates are required."
            return _move(int(params["x"]), int(params["y"]))

        if action == "drag":
            required = ("x1", "y1", "x2", "y2")
            missing = [key for key in required if key not in params]
            if missing:
                return "Drag refused: missing coordinates " + ", ".join(missing) + "."
            duration = max(0.1, min(float(params.get("duration", 0.5)), 10.0))
            return _drag(
                int(params["x1"]), int(params["y1"]),
                int(params["x2"]), int(params["y2"]),
                duration=duration,
            )

        if action == "hotkey":
            raw  = params.get("keys", "")
            keys = [k.strip() for k in raw.split("+")] if isinstance(raw, str) else raw
            return _hotkey(*keys)

        if action == "press":
            return _press(params.get("key", "enter"), presses=int(params.get("presses", 1)))

        if action == "scroll":
            return _scroll(
                direction=params.get("direction", "down"),
                amount=int(params.get("amount", 3)),
            )

        if action == "copy":
            return _clipboard_get()

        if action == "paste":
            return _clipboard_paste(params.get("text", ""))

        if action == "screenshot":
            return _screenshot(params.get("path"))

        if action == "screen_find":
            from core.screen_agent import screen_find
            return screen_find(params.get("description", ""))

        if action == "screen_click":
            from core.screen_agent import screen_click
            return screen_click(params.get("description", ""))

        if action == "screen_type":
            from core.screen_agent import screen_type
            return screen_type(
                params.get("description", ""),
                params.get("text", ""),
                clear_first=params.get("clear_first", True),
            )

        if action == "wait":
            secs = float(params.get("seconds", 1.0))
            secs = min(secs, 30.0)
            time.sleep(secs)
            return f"Waited {secs}s"

        if action == "clear_field":
            return _clear_field()

        if action == "focus_window":
            return _focus_window(params.get("title", ""))

        if action in ("close_app", "close_application", "quit_app"):
            return _close_app(
                params.get("app_name") or params.get("text") or "",
                confirmed_index=params.get("confirmed"),
            )

        if action == "random_data":
            dt     = params.get("type", "name")
            result = _random_data(dt)
            print(f"[ComputerControl] 🎲 random {dt} → {result}")
            return result

        if action == "user_data":
            field   = params.get("field", "name")
            profile = _user_profile()
            value   = profile.get(field, "")
            if not value:
                value = _random_data(field)
                print(f"[ComputerControl] ⚠️ No '{field}' in memory, using random: {value}")
            return value

        return f"Unknown action: '{action}'"

    except Exception as e:
        print(f"[ComputerControl] ❌ {action}: {e}")
        return f"computer_control '{action}' failed: {e}"


# ── Tool declaration (auto-discovered by core/action_loader.py) ──────────────
TOOL = {
    "name": "computer_control",
    "description": (
        "Direct computer control: type, click, hotkeys, scroll, move mouse, "
        "screenshots, find and click screen elements, and type into named fields. "
        "Use action='close_app' with 'app_name' whenever the user asks to "
        "close, quit or exit a program - 'close Spotify', 'quit Chrome', "
        "'Ferme Steam', 'Schließ Word', 'Discord'u kapat' - in any language. "
        "Closing a program is ALWAYS this tool, even when a plugin deals with "
        "that program (a game updater for Steam, a music plugin for Spotify): "
        "those plugins do their own jobs, they do not close the program. "
        "Always name the application in 'app_name'; there is no action that "
        "closes 'whatever is in front', because that is usually the assistant. "
        "To OPEN an application use the open_app tool instead. "
        "Use screen_find to inspect a target, screen_click to click it, and screen_type to type into a named text field. These use accessibility first and vision only as a fallback for clicks. Re-check the screen after actions. " 
        "Read the status the tool returns: 'done' means it was confirmed, "
        "'unverified' means it was requested and could NOT be confirmed - say "
        "so rather than claiming success - and 'ask' means nothing was done "
        "and the question must go to the user first."
    ),
    # Used in place of `description` only when a small model is on a tool
    # budget - Gemini still gets the full text. See providers/schema.py.
    "brief": (
        "Controls the computer: type, click, hotkeys, scroll, screen_find, screen_click, screen_type, screenshots, and close_app to close a named application. Use open_app to open one."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "type | smart_type | click | double_click | right_click | hotkey | press | scroll | move | drag | copy | paste | screenshot | wait | clear_field | focus_window | close_app | screen_find | screen_click | screen_type | random_data | user_data"
            },
            "app_name": {
                "type": "STRING",
                "description": (
                    "For close_app: the application to close, named as the "
                    "user said it. Any application running on the machine "
                    "works - there is no fixed list. Never leave this empty."
                )
            },
            "confirmed": {
                "type": "BOOLEAN",
                "description": (
                    "For close_app: set true only after the tool asked which "
                    "application was meant AND the user answered. Pass their "
                    "answer in 'app_name'."
                )
            },
            "text": {
                "type": "STRING",
                "description": "Text to type or paste"
            },
            "x": {
                "type": "INTEGER",
                "description": "X coordinate"
            },
            "y": {
                "type": "INTEGER",
                "description": "Y coordinate"
            },
            "x1": {
                "type": "INTEGER",
                "description": "Drag start X coordinate"
            },
            "y1": {
                "type": "INTEGER",
                "description": "Drag start Y coordinate"
            },
            "x2": {
                "type": "INTEGER",
                "description": "Drag destination X coordinate"
            },
            "y2": {
                "type": "INTEGER",
                "description": "Drag destination Y coordinate"
            },
            "duration": {
                "type": "NUMBER",
                "description": "Drag duration in seconds (default: 0.5)"
            },
            "keys": {
                "type": "STRING",
                "description": "Key combination e.g. 'ctrl+c'"
            },
            "presses": {
                "type": "INTEGER",
                "description": "Number of times to press the key or shortcut (1-50, default: 1)"
            },
            "key": {
                "type": "STRING",
                "description": "Single key e.g. 'enter'"
            },
            "direction": {
                "type": "STRING",
                "description": "up | down | left | right"
            },
            "amount": {
                "type": "INTEGER",
                "description": "Scroll amount (default: 3)"
            },
            "seconds": {
                "type": "NUMBER",
                "description": "Seconds to wait"
            },
            "title": {
                "type": "STRING",
                "description": "Window title for focus_window"
            },
            "description": {
                "type": "STRING",
                "description": "Element description for screen_find/screen_click/screen_type"
            },
            "type": {
                "type": "STRING",
                "description": "Data type for random_data"
            },
            "field": {
                "type": "STRING",
                "description": "Field for user_data: name|email|city"
            },
            "clear_first": {
                "type": "BOOLEAN",
                "description": "Clear field before typing (default: true)"
            },
            "path": {
                "type": "STRING",
                "description": "Save path for screenshot"
            }
        },
        "required": [
            "action"
        ]
    },
    "handler": computer_control,
}