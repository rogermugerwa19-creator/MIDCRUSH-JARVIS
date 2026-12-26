"""WhatsApp Personal driver for Windows.

Uses a dedicated persistent Chrome profile for WhatsApp Web. The user links
their own WhatsApp account by scanning WhatsApp Web's QR code once. It never
uses WhatsApp Business or asks for a phone/account password.

This module is intentionally a helper (underscore filename), not a discovered
Gemini tool. The send_message action calls it only after its existing explicit
HUD confirmation.
"""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path

_LOCK = threading.RLock()


def _profile_dir() -> Path:
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        raise RuntimeError("WhatsApp Personal requires Windows LOCALAPPDATA.")
    path = Path(local) / "MIDCRUSH-JARVIS" / "whatsapp_personal_profile"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _open_context():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Playwright is missing. Install the project's browser dependencies first."
        ) from exc

    manager = sync_playwright().start()
    try:
        try:
            context = manager.chromium.launch_persistent_context(
                user_data_dir=str(_profile_dir()),
                channel="chrome",
                headless=False,
                args=["--disable-background-timer-throttling"],
                viewport={"width": 1280, "height": 850},
            )
        except Exception:
            try:
                context = manager.chromium.launch_persistent_context(
                    user_data_dir=str(_profile_dir()),
                    headless=False,
                    args=["--disable-background-timer-throttling"],
                    viewport={"width": 1280, "height": 850},
                )
            except Exception as chromium_error:
                manager.stop()
                raise RuntimeError(
                    "Could not start Chrome or Playwright Chromium. Install Chrome, "
                    "or run python -m playwright install chromium."
                ) from chromium_error
        page = context.pages[0] if context.pages else context.new_page()
        page.goto("https://web.whatsapp.com/", wait_until="domcontentloaded", timeout=45000)
        return manager, context, page
    except Exception:
        try:
            manager.stop()
        except Exception:
            pass
        raise


class WhatsAppPersonalTransport:
    def __init__(self):
        self._manager, self._context, self._page = _open_context()
        self._closed = False

    def _logged_in(self) -> bool:
        page = self._page
        candidates = (
            '[data-testid="chat-list"]',
            '#side',
            'div[aria-label="Chat list"]',
        )
        for selector in candidates:
            try:
                if page.locator(selector).count() and page.locator(selector).first.is_visible():
                    return True
            except Exception:
                continue
        return False

    def wait_for_session(self, timeout: int = 120) -> tuple[bool, str]:
        deadline = time.monotonic() + max(5, min(int(timeout), 180))
        while time.monotonic() < deadline:
            try:
                if self._logged_in():
                    return True, "WhatsApp Personal is linked in the dedicated JARVIS browser profile."
                if self._page.is_closed():
                    return False, "WhatsApp Web was closed before account linking completed."
                self._page.wait_for_timeout(1000)
            except Exception as exc:
                return False, f"Could not inspect WhatsApp Web: {exc}"
        return False, (
            "WhatsApp Personal is not linked yet. Scan the QR code shown in the "
            "JARVIS WhatsApp Web window using WhatsApp on your phone, then press "
            "CONNECT / TEST again."
        )

    def _one_visible(self, selectors: tuple[str, ...]):
        for selector in selectors:
            try:
                loc = self._page.locator(selector)
                visible = [loc.nth(i) for i in range(loc.count()) if loc.nth(i).is_visible()]
                if len(visible) == 1:
                    return visible[0]
                if len(visible) > 1:
                    return None
            except Exception:
                continue
        return None

    @staticmethod
    def _clean(value: str) -> str:
        return " ".join(str(value or "").split()).casefold()

    @classmethod
    def _matches_recipient(cls, receiver: str, header_text: str) -> bool:
        target = cls._clean(receiver)
        lines = [cls._clean(line) for line in str(header_text or "").splitlines()]
        if target and target in lines:
            return True
        # WhatsApp may format a phone number differently in the header. Compare
        # digits only when the requested recipient contains a plausible number.
        digits = "".join(ch for ch in target if ch.isdigit())
        if len(digits) >= 7:
            return any("".join(ch for ch in line if ch.isdigit()) == digits for line in lines)
        return False

    def send_message_to(self, receiver: str, message: str) -> tuple[bool, str]:
        receiver = str(receiver or "").strip()
        message = str(message or "").strip()
        if not receiver or not message:
            return False, "A recipient and non-empty message are required."
        if len(message) > 4000:
            return False, "WhatsApp message is too long for this driver (maximum 4,000 characters)."

        with _LOCK:
            try:
                if not self._logged_in():
                    return False, "WhatsApp Personal is not linked. Connect it in Plugins Hub first."
                page = self._page
                search = self._one_visible((
                    '[data-testid="chat-list-search"]',
                    'div[contenteditable="true"][data-tab="3"]',
                    'div[contenteditable="true"][role="textbox"]',
                ))
                if search is None:
                    return False, "Could not identify one unique WhatsApp chat search field."
                search.click()
                search.fill(receiver)
                page.wait_for_timeout(1200)

                matches = page.get_by_text(receiver, exact=True)
                visible_matches = []
                for i in range(matches.count()):
                    item = matches.nth(i)
                    try:
                        if item.is_visible():
                            visible_matches.append(item)
                    except Exception:
                        pass
                if len(visible_matches) != 1:
                    return False, (
                        f"WhatsApp found {len(visible_matches)} exact visible matches "
                        f"for '{receiver}'. Use a more distinctive saved contact name "
                        "or full international phone number."
                    )
                visible_matches[0].click()
                page.wait_for_timeout(700)

                header = self._one_visible((
                    '[data-testid="conversation-header"]',
                    "header",
                ))
                if header is None:
                    return False, "Could not verify the opened WhatsApp conversation header."
                header_text = header.inner_text()
                if not self._matches_recipient(receiver, header_text):
                    return False, (
                        "The conversation header did not match the requested recipient. "
                        "Nothing was typed or sent."
                    )

                composer = self._one_visible((
                    'footer div[contenteditable="true"][data-tab="10"]',
                    'footer [role="textbox"][contenteditable="true"]',
                    'div[contenteditable="true"][data-tab="10"]',
                ))
                if composer is None:
                    return False, "Could not identify one unique WhatsApp message composer."
                composer.fill(message)
                page.wait_for_timeout(150)
                if self._clean(composer.inner_text()) != self._clean(message):
                    return False, "WhatsApp did not retain the exact message text; nothing was sent."
                composer.press("Enter")

                try:
                    page.get_by_text(message, exact=True).last.wait_for(
                        state="visible", timeout=10000
                    )
                except Exception:
                    return False, (
                        "The message was submitted, but WhatsApp did not show a matching "
                        "message bubble in time. Delivery is unverified; do not retry blindly."
                    )
                try:
                    if self._clean(composer.inner_text()):
                        return False, (
                            "The message bubble appeared but the composer did not clear. "
                            "Delivery is unverified."
                        )
                except Exception:
                    pass
                return True, "WhatsApp displayed the exact outgoing message in the verified conversation."
            except Exception as exc:
                return False, f"WhatsApp Personal interaction failed safely: {type(exc).__name__}: {exc}"

    def close(self):
        if self._closed:
            return
        self._closed = True
        try:
            self._context.close()
        finally:
            self._manager.stop()


def get():
    try:
        return WhatsAppPersonalTransport(), "WhatsApp Personal browser driver started."
    except Exception as exc:
        return None, str(exc)
