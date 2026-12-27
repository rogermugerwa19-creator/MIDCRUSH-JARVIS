# Optional JERVIS Chrome Deep-Diagnostics Bridge

This Manifest V3 extension is an OPTIONAL add-on for extra Chrome diagnostics.
It is not required to control Chrome or any other browser. Normal browser
control uses native Windows UI Automation and the real mouse/keyboard. Native
diagnostics can inspect visible browser windows without bringing them forward.

Install this only when you specifically need extra Chrome DOM, JavaScript
console and network-request evidence. It applies to Chrome only; JERVIS does
not require a separate extension for Edge, Firefox, Brave, Opera or Vivaldi.

It uses the user's existing Chrome profile and does not create a second profile.

## Optional installation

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

## Optional deep-debugging scope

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
