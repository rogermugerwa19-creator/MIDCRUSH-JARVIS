# JARVIS Remote HUD Implementation Plan

> **For agentic workers:** Use the Superpowers test-driven-development workflow. Steps use checkbox syntax for tracking.

**Goal:** Refresh the JARVIS phone dashboard and pairing page to match the native cyan holographic HUD without altering behavior.

**Architecture:** CSS-first redesign of the existing static HTML pages. The app's existing JavaScript, element IDs, server routes, crypto protocol, and remote controls remain in place; a small Python unittest suite pins those integration points.

**Tech Stack:** HTML, CSS, existing vanilla JavaScript, Python 3.11 unittest.

**Spec:** `docs/superpowers/specs/2026-12-31-jarvis-remote-hud.md`

## Global Constraints
- Keep Python >= 3.11 support and add no runtime dependencies.
- Do not edit `dashboard/server.py`, TLS/auth/pairing logic, or the native desktop HUD for this visual-only change.
- Preserve all JavaScript selectors, IDs, handlers, event classes, API routes, WebSocket routes, and AES-GCM/PBKDF2 parameters named in the spec.
- Use cyan `#00d4ff` and dark `#00060a` as the main visual palette; green/red remain status/error colours.
- Keep the layout responsive and respect `prefers-reduced-motion`.

## Review Focus
- Narrow phone view: composer, file, microphone and wake controls remain visible and usable.
- Disconnected session: status remains driven by the existing live connection class, not decorative content.
- Crypto initialization failure: the existing `NO ENC` warning remains visible and unaltered.
- Voice denied/unsupported: existing mic feedback and voice-setup prompt remain readable.
- Long assistant/user messages and file names: cards remain bounded and scrollable without horizontal overflow.

---

### Task 1: Regression tests and dashboard HUD

**Files:**
- Create: `tests/test_remote_dashboard_ui.py`
- Modify: `dashboard/static/app.html`

**Interfaces:**
- Consumes: existing static dashboard contract from `dashboard/static/app.html`.
- Produces: responsive HUD-styled dashboard preserving all current UI hooks and remote action wiring.

- [x] **Step 1: Write failing regression tests** in `tests/test_remote_dashboard_ui.py`:
  - `test_dashboard_keeps_javascript_dom_hooks`: asserts the static HTML contains exactly one each of `toast`, `pill`, `st`, `enc`, `feed`, `inp`, `file-inp`, `mic-btn`, and `wake`.
  - `test_dashboard_keeps_secure_remote_protocol_hooks`: asserts source still contains `AES-GCM`, `PBKDF2`, `_KDF_ROUNDS = 200000`, `/api/command`, `/api/upload`, `/api/wake`, `/ws?`, and `/ws/phone-audio?`.
  - `test_dashboard_has_responsive_hud_visuals`: asserts `#00d4ff`, `#00060a`, `.hud-rail`, a `@media` responsive rule, and `prefers-reduced-motion`.
- [x] **Step 2: Run tests to verify RED** with `python -m unittest tests.test_remote_dashboard_ui -v`; the visual test must fail because the HUD design has not been added.
- [x] **Step 3: Implement the dashboard refresh** in `dashboard/static/app.html`: replace the indigo visual styling with the cyan palette; introduce a decorative reactor rail and command-stream frame; preserve existing header/status/feed/footer IDs and all JS code unchanged; add desktop/tablet/phone breakpoints and visible keyboard focus.
- [x] **Step 4: Run tests to verify GREEN** with `python -m unittest tests.test_remote_dashboard_ui -v`; all three tests must pass.
- [x] **Step 5: Run the Python regression suite** with `python -m unittest discover -s tests -p "test_*.py"`.

### Task 2: Pairing page visual alignment

**Files:**
- Modify: `dashboard/static/login.html`
- Test: `tests/test_remote_dashboard_ui.py`

**Interfaces:**
- Consumes: the palette and visual language from Task 1.
- Produces: visually consistent pairing/login page with existing session behavior unchanged.

- [x] **Step 1: Add failing pairing-page assertions** for cyan/dark tokens, visible focus styling, reduced-motion support, six-character input limit, and existing `/login` + `/api/device-login` routes.
- [x] **Step 2: Run the targeted tests and verify RED** for the missing visual tokens.
- [x] **Step 3: Restyle the login page** using the same cyan holographic panel treatment; keep its current JavaScript, input validation, reconnect and route behavior unchanged.
- [x] **Step 4: Run targeted tests and verify GREEN** with `python -m unittest tests.test_remote_dashboard_ui -v`.
- [x] **Step 5: Run the complete Python test command** from Task 1 and inspect the diff for accidental JavaScript/backend changes.

## Final verification
- Confirm only `dashboard/static/app.html`, `dashboard/static/login.html`, and `tests/test_remote_dashboard_ui.py` are product/test files changed (plus this spec and plan).
- Confirm all original app DOM IDs appear once in static markup.
- Confirm no API, crypto, pairing, websocket, or PCM-audio code was rewritten.
- Report the exact test command and result. Do not claim visual browser verification unless the dashboard was actually opened at a real running server.


## Verification record — 2026-12-31

- The expected RED phase was observed on two temporary pre-implementation validation pull requests; both were closed without merging.
- The final GitHub Actions **Python validation** workflow passed: changed-module compile, `python -m unittest discover -s tests -p "test_*.py"` (40 tests), web image search tests, browser debugger tests, and validation of 17 plugin declarations.
- The final GitHub Actions **Windows regression** workflow passed: all 59 workflow steps completed successfully, including desktop-control, screen-agent, safety, browser, and connector regression tests.
- Source comparisons confirmed the inline JavaScript in `dashboard/static/app.html` and `dashboard/static/login.html` is unchanged from `main`.
- All nine dashboard IDs are present exactly once. The AES-GCM/PBKDF2 markers and existing command, upload, wake, chat WebSocket and phone-audio WebSocket hooks are retained.
- Live visual verification in an actual running JARVIS browser session remains outstanding; no live app instance was available in this development session.
