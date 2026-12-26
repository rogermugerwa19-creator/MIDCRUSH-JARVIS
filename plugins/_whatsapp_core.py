"""Personal WhatsApp Web transport using JARVIS's persistent browser session.

This is the consumer WhatsApp Web site, not the WhatsApp Business API. It does
not store a phone number or password. The user links their own account by QR
code in the JARVIS-controlled browser profile once.
"""
from __future__ import annotations

import threading


class WhatsAppTransport:
    def __init__(self, session):
        self._session = session
        self._page = None
        self._page_lock = threading.Lock()
        self._operation_lock = threading.Lock()

    async def _ensure_page(self):
        # _get_page launches the existing BrowserSession if it has not started.
        await self._session._get_page()
        if self._page is None or self._page.is_closed():
            self._page = await self._session._context.new_page()
        return self._page

    @staticmethod
    async def _first_visible(page, selectors):
        for selector in selectors:
            try:
                locator = page.locator(selector).first
                if await locator.count() and await locator.is_visible():
                    return locator
            except Exception:
                continue
        return None

    async def _send_async(self, receiver: str, message: str):
        page = await self._ensure_page()
        if not str(page.url or "").startswith("https://web.whatsapp.com"):
            await page.goto(
                "https://web.whatsapp.com/",
                wait_until="domcontentloaded",
                timeout=45_000,
            )
        await page.wait_for_timeout(1800)

        search = await self._first_visible(page, (
            'div[contenteditable="true"][data-tab="3"]',
            'div[contenteditable="true"][aria-label*="Search"]',
            'div[contenteditable="true"][data-testid*="chat-list-search"]',
        ))
        if search is None:
            return (
                False,
                "WhatsApp Web is not showing its chat search. Open the JARVIS browser "
                "window and link your personal WhatsApp account using its QR code, "
                "then retry. Nothing was sent.",
            )

        await search.click()
        await search.fill(receiver)
        await page.wait_for_timeout(1100)

        # Search results must contain one exact contact-name match. A partial
        # match or several contacts with the same visible name is not enough.
        exact = page.get_by_text(receiver, exact=True)
        count = await exact.count()
        if count == 0:
            await page.wait_for_timeout(900)
            count = await exact.count()
        if count == 0:
            return (
                False,
                f"No exact WhatsApp contact named {receiver!r} appeared in search. "
                "Nothing was sent; use the contact's exact saved name or number.",
            )
        if count > 1:
            return (
                False,
                f"WhatsApp showed {count} exact matches for {receiver!r}. "
                "The contact is ambiguous, so nothing was sent. Use a more specific "
                "contact name or phone number.",
            )

        await exact.click(timeout=7000)
        await page.wait_for_timeout(700)

        # The active conversation header is checked before the message box is
        # touched. Search text alone is never treated as proof of the recipient.
        headers = await page.locator("header").all_inner_texts()
        active_header = headers[-1] if headers else ""
        if receiver.casefold() not in active_header.casefold():
            return (
                False,
                f"The active WhatsApp conversation header did not confirm {receiver!r}. "
                "Nothing was typed or sent.",
            )

        composer = await self._first_visible(page, (
            'footer div[contenteditable="true"][data-tab="10"]',
            'footer div[contenteditable="true"][aria-label*="Type"]',
            'footer div[contenteditable="true"][data-testid*="conversation-compose"]',
        ))
        if composer is None:
            return (
                False,
                "The confirmed WhatsApp conversation has no visible message box. "
                "Nothing was sent.",
            )

        outgoing = page.locator("div.message-out")
        before_count = await outgoing.count()
        await composer.fill(message)
        typed = (await composer.inner_text()).strip()
        if typed != message.strip():
            return (
                False,
                "WhatsApp did not show the complete message in the composer. "
                "Nothing was sent.",
            )

        await composer.press("Enter")
        await page.wait_for_timeout(900)

        # Only return True when a new outgoing bubble contains this exact text
        # and the composer has cleared. A click or key press alone is not proof.
        after_count = await outgoing.count()
        if after_count <= before_count:
            return (
                None,
                "WhatsApp did not provide enough evidence to confirm whether Enter "
                "sent the message. Check this conversation before retrying.",
            )
        latest = outgoing.last
        latest_text = (await latest.inner_text()).strip()
        remaining = (await composer.inner_text()).strip()
        if message.strip() not in latest_text or remaining:
            return (
                None,
                "The message may have been submitted, but WhatsApp did not show an "
                "exact matching outgoing message with an empty composer. Check the "
                "conversation before retrying to avoid a duplicate.",
            )
        return True, "The exact message appeared in the confirmed outgoing conversation."

    async def _open_async(self):
        page = await self._ensure_page()
        if not str(page.url or "").startswith("https://web.whatsapp.com"):
            await page.goto(
                "https://web.whatsapp.com/",
                wait_until="domcontentloaded",
                timeout=45_000,
            )
        await page.wait_for_timeout(1500)
        search = await self._first_visible(page, (
            'div[contenteditable="true"][data-tab="3"]',
            'div[contenteditable="true"][aria-label*="Search"]',
            'div[contenteditable="true"][data-testid*="chat-list-search"]',
        ))
        if search is not None:
            return True, (
                "WhatsApp Web's chat search is visible in the JERVIS browser session."
            )
        return None, (
            "WhatsApp Web opened, but its chat search was not detected. It may be "
            "waiting for you to link your own account with the QR code, or the page "
            "layout may have changed. Check the JERVIS browser window."
        )

    def open_web(self):
        """Open personal WhatsApp Web and report whether the account is ready."""
        with self._operation_lock:
            try:
                return self._session.run(self._open_async(), timeout=60)
            except TimeoutError:
                return None, (
                    "Opening WhatsApp Web timed out. Check the JERVIS browser window."
                )
            except Exception as exc:
                return False, (
                    f"WhatsApp Web could not be opened: {type(exc).__name__}: {exc}"
                )

    def send_message_to(self, receiver: str, message: str):
        receiver = str(receiver or "").strip()
        message = str(message or "")
        if not receiver or not message.strip():
            return False, "A recipient and a non-empty message are required."
        # One operation at a time: overlapping requests could otherwise replace
        # the search field while another send is selecting a recipient.
        with self._operation_lock:
            try:
                return self._session.run(
                    self._send_async(receiver, message),
                    timeout=90,
                )
            except TimeoutError:
                return None, (
                    "WhatsApp Web automation timed out. The message may or may not "
                    "have been submitted; check the conversation before retrying."
                )
            except Exception as exc:
                return False, (
                    f"WhatsApp Web automation failed: {type(exc).__name__}: {exc}. "
                    "Nothing can be reported as sent."
                )


_INSTANCE = None
_INSTANCE_LOCK = threading.Lock()


def get():
    """Return (transport, reason), matching actions/send_message.py's contract."""
    global _INSTANCE
    try:
        with _INSTANCE_LOCK:
            if _INSTANCE is None:
                # Reuse JARVIS's own browser registry and persistent profile.
                from actions.browser_control import _registry
                session = _registry.get()
                _INSTANCE = WhatsAppTransport(session)
            return _INSTANCE, ""
    except Exception as exc:
        return None, (
            f"Personal WhatsApp Web could not start: {type(exc).__name__}: {exc}. "
            "Check that Playwright and a supported browser are installed."
        )
