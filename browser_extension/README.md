# JERVIS Chrome Browser Bridge

This is a Manifest V3 extension for the user's existing Chrome profile. It does
not create a second browser profile.

## One-time installation

1. Start JERVIS once so its local bridge server is available.
2. Open `chrome://extensions` in Chrome.
3. Turn on **Developer mode**.
4. Choose **Load unpacked** and select this repository's `browser_extension`
   folder.
5. Accept Chrome's extension permissions. The **debugger** permission is used
   only when JERVIS runs browser diagnostics; it can conflict with an already
   open DevTools window, in which case JERVIS reports that limitation.
6. Keep the extension enabled. Its popup shows whether it is connected.

The extension ID is pinned by the manifest public key. The Python bridge accepts
requests only from that extension origin and requires a random bearer token
stored under `%USERPROFILE%\.jarvis_profiles\browser_bridge.token`. The token
is never committed to GitHub.

## Debugging scope

- Inspect current page title, URL, load state, visible text, alerts and controls.
- Capture Chrome DevTools Protocol HTTP errors, failed requests, JavaScript
  exceptions and console warnings/errors while a diagnostic session is attached.
- Read tabs, click uniquely identified visible controls, fill ordinary visible
  text fields, scroll, navigate, reload, and move between tabs.
- Never read password, hidden, one-time-code or credential fields; never submit
  a form as a side effect of typing.

The extension cannot inject into Chrome internal pages, the Chrome Web Store,
or browser permission pages. A user must explicitly install and grant its
permissions. The local bridge binds only to 127.0.0.1.
