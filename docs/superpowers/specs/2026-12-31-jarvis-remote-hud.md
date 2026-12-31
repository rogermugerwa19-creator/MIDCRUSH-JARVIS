# JARVIS Remote Console — HUD Visual Refresh

**Status:** Approved direction; implementation follows the existing Hybrid / Native architecture.

## Goal
Make the phone-accessible JARVIS remote console visually consistent with the native desktop HUD: deep blue-black surfaces, cyan holographic accents, restrained green connection state, a reactor-inspired visual anchor, and a responsive command/chat layout.

## Current implementation
- The desktop app already has a custom PyQt holographic HUD and cyan palette in `gui/theme.py`, `gui/look.py`, and `gui/hud.py`.
- The phone dashboard lives in `dashboard/static/app.html`; its current purple/indigo theme is visually disconnected from the desktop app.
- Pairing is served by `dashboard/static/login.html`.
- The existing HTML/JS has working WebSocket messaging, AES-GCM command encryption, file upload/receive, microphone PCM streaming, and wake control.

## Design
1. **Visual language:** use the desktop palette (primary cyan `#00d4ff`, background `#00060a`, dark panels, subtle cyan grid and glows); reserve green/red for actual connection/encryption states and errors.
2. **Dashboard structure:** keep the live status, AES badge, and host label in the header; add a decorative reactor rail on wider screens; place the existing message feed inside a framed command stream; keep the existing command composer anchored at the bottom.
3. **Motion:** subtle reactor/orbit glow and message entrance only; honor `prefers-reduced-motion`.
4. **Mobile:** hide the decorative rail, keep message feed/composer usable at narrow widths, and keep the connection/encryption indicators visible.
5. **Pairing page:** match the same cyan/dark visual language without changing six-character pairing behavior or device auto-reconnect.

## Functional invariants
The refresh must not change:
- Static IDs used by JavaScript: `toast`, `pill`, `st`, `enc`, `feed`, `inp`, `file-inp`, `mic-btn`, and `wake`.
- The header status and encryption class names `pill.on`, `enc-badge.on`, and `enc-badge.off`.
- Existing JavaScript functions, event handlers, and endpoints including `/api/command`, `/api/upload`, `/api/wake`, `/ws`, and `/ws/phone-audio`.
- AES-GCM / PBKDF2 settings, auth-token handling, device pairing, file transfer, microphone capture and PCM format.
- Any backend code, TLS, rate limits, pairing/session logic, or the native desktop HUD.

No new runtime dependencies or synthetic system metrics are introduced. Decorative status labels must not imply unmeasured CPU, memory, or device telemetry.

## Files
- Modify: `dashboard/static/app.html`
- Modify: `dashboard/static/login.html`
- Create: `tests/test_remote_dashboard_ui.py`

## Acceptance
- The app and pairing page use the cyan JARVIS HUD palette and consistent typography/surface treatment.
- The desktop dashboard has a reactor-inspired side element and framed conversation feed.
- Layout degrades to a usable single-column mobile layout.
- Keyboard focus and reduced-motion preferences are respected.
- Regression tests assert that the existing DOM hooks, security markers, and remote API/WebSocket hooks remain intact.
