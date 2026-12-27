# JERVIS Browser Bridge

The JERVIS Manifest V3 extension connects JERVIS to the user's existing
Chromium browser profile and active tabs (Chrome, Edge, Brave, Opera and Vivaldi). When connected, JERVIS automatically inspects the
current page before a browser action, uses page-aware controls for supported
operations, and inspects the page again to verify the result. If the extension
is unavailable or the page is a protected Chrome-internal surface, JERVIS
falls back to its native Windows screen, mouse, keyboard and accessibility
controller. It does not create a second browser profile.

The same extension can be loaded in Chrome, Edge, Brave, Opera and Vivaldi.
Firefox and Safari continue through the native desktop controller because
this extension relies on Chromium extension APIs.

## Install or refresh the extension

1. Start JERVIS so its local bridge server can start.
2. Open the browser's extensions page (for Chrome, `chrome://extensions`; for Edge, `edge://extensions`).
3. Enable **Developer mode**.
4. Choose **Load unpacked** and select this repository's
   `browser_extension` folder.
5. Accept the extension permissions requested by Chrome.
6. Keep the extension enabled. Its popup shows whether it is connected.

If an older JERVIS browser extension is already installed, load this current
repository folder in each Chromium browser you want JERVIS to control and
verify that the JERVIS Browser Bridge popup reports connected. The extension does not install itself or change Chrome permissions
without the user's action.

## Browser actions

When connected, the bridge supports:

- Inspect the active tab's title, URL, load state, visible text, alerts and
  visible controls before acting.
- Click uniquely matched visible buttons, links, tabs and controls.
- Enter text into visible ordinary text fields and verify the field read-back.
- Scroll, press common keys, navigate, open and close tabs, switch tabs, reload,
  and move backward or forward.
- Inspect the page again after an action and report whether the result was
  verified or remains unconfirmed.
- Run explicit deep diagnostics for Chrome DevTools HTTP errors, failed
  requests, JavaScript exceptions and console warnings/errors.

JERVIS asks for confirmation before actions that may send, publish, delete,
share, purchase, or submit data. Typing into a form does not submit it. The
extension refuses password, one-time-code, payment-card and other protected
credential fields.

## Security and limitations

- The local bridge binds only to `127.0.0.1`.
- Requests require the pinned extension origin and a random bearer token stored
  outside the repository under
  `%USERPROFILE%\\.jarvis_profiles\\browser_bridge.token`.
- The token is never committed to GitHub.
- Chrome internal pages, the Chrome Web Store and browser permission pages are
  protected and cannot be scripted by this extension.
- Deep DevTools capture uses the Chromium browser's debugger permission. It is only used for
  explicit browser diagnostics, not for every ordinary click or typing action.
- If the extension is disconnected, JERVIS falls back to visible native desktop
  control; it must not claim that page-level inspection or verification ran.
