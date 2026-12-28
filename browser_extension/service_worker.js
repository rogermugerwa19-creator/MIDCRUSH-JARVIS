/* JERVIS Chrome bridge. All commands arrive from the authenticated local agent. */
const BASE = "http://127.0.0.1:8765";
let token = "";
let polling = false;

const pause = ms => new Promise(resolve => setTimeout(resolve, ms));

async function bootstrap() {
  if (token) return true;
  const response = await fetch(BASE + "/bootstrap", {cache: "no-store"});
  if (!response.ok) throw new Error("JERVIS local bridge bootstrap refused: " + response.status);
  const data = await response.json();
  if (!data.token) throw new Error("JERVIS did not provide a bridge token");
  token = data.token;
  return true;
}

async function api(path, options = {}) {
  await bootstrap();
  const response = await fetch(BASE + path, {
    ...options,
    cache: "no-store",
    headers: {
      "Authorization": "Bearer " + token,
      ...(options.headers || {})
    }
  });
  if (response.status === 204) return null;
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || ("Local bridge HTTP " + response.status));
  return data;
}

function activeTab() {
  return new Promise((resolve, reject) => {
    chrome.tabs.query({active: true, lastFocusedWindow: true}, tabs => {
      const error = chrome.runtime.lastError;
      if (error) return reject(new Error(error.message));
      if (!tabs || !tabs[0]) return reject(new Error("No active browser tab was found."));
      resolve(tabs[0]);
    });
  });
}

function safeUrl(value) {
  try {
    const url = new URL(value);
    url.username = "";
    url.password = "";
    url.search = "";
    url.hash = "";
    return url.href;
  } catch (_) {
    return "";
  }
}

function visible(element) {
  if (!element || !element.getClientRects || !element.getClientRects().length) return false;
  const style = getComputedStyle(element);
  return style.visibility !== "hidden" && style.display !== "none";
}

function pageOperation(operation, args) {
  const cleanUrl = value => {
    try {
      const url = new URL(value);
      url.username = "";
      url.password = "";
      url.search = "";
      url.hash = "";
      return url.href;
    } catch (_) {
      return "";
    }
  };
  const visible = element => {
    if (!element || !element.getClientRects || !element.getClientRects().length) return false;
    const style = getComputedStyle(element);
    return style.visibility !== "hidden" && style.display !== "none";
  };
  const normal = value => String(value || "").normalize("NFKC").toLowerCase().replace(/\s+/g, " ").trim();
  const labelOf = element => {
    const aria = element.getAttribute("aria-label") || element.getAttribute("title") || "";
    const placeholder = element.getAttribute("placeholder") || "";
    const id = element.id ? document.querySelector('label[for="' + CSS.escape(element.id) + '"]') : null;
    const label = id ? id.innerText : "";
    return (aria || label || placeholder || element.innerText || element.textContent || "").trim().slice(0, 160);
  };
  const controls = () => Array.from(document.querySelectorAll(
    "button,a,input,textarea,select,[role=button],[role=link],[role=menuitem],[role=tab],[role=checkbox],[role=radio],[contenteditable]:not([contenteditable=false])"
  )).filter(visible).slice(0, 100).map(element => ({
    tag: element.tagName.toLowerCase(),
    role: element.getAttribute("role") || "",
    label: labelOf(element),
    type: element.type || "",
    placeholder: element.getAttribute("placeholder") || "",
    disabled: !!element.disabled,
    href: element.tagName === "A" ? cleanUrl(element.href) : ""
  }));
  const find = (description, selector, allowed) => {
    if (selector) {
      let found;
      try { found = document.querySelector(selector); }
      catch (error) { return {error: "Invalid CSS selector: " + error.message}; }
      if (!found || !visible(found)) return {error: "No visible element matched the CSS selector."};
      if (allowed && !allowed(found)) return {error: "The selected element is not an allowed target."};
      return {element: found};
    }
    const query = normal(description);
    if (!query) return {error: "A visible label or CSS selector is required."};
    const candidates = Array.from(document.querySelectorAll(
      "button,a,input,textarea,select,[role=button],[role=link],[role=menuitem],[role=tab],[role=checkbox],[role=radio],[contenteditable]:not([contenteditable=false])"
    )).filter(visible).filter(element => {
      if (allowed && !allowed(element)) return false;
      const label = normal(labelOf(element));
      return label === query || (label && label.includes(query));
    });
    if (candidates.length === 0) return {error: "No visible control matched: " + description};
    if (candidates.length > 1) return {
      error: "Several visible controls matched; specify a more exact label or CSS selector.",
      matches: candidates.slice(0, 8).map(labelOf)
    };
    return {element: candidates[0]};
  };

  if (operation === "inspect" || operation === "debug_inspect") {
    const bodyText = (document.body?.innerText || "").slice(0, 14000);
    const alerts = Array.from(document.querySelectorAll(
      '[role=alert],[aria-live=assertive],.error,.alert,[class*=error i]'
    )).filter(visible).map(el => (el.innerText || el.textContent || "").trim().slice(0, 500)).filter(Boolean).slice(0, 20);
    return {
      ok: true,
      title: document.title,
      url: cleanUrl(location.href),
      ready_state: document.readyState,
      page_text: bodyText,
      controls: controls(),
      alerts,
      images: Array.from(document.images).filter(visible).slice(0, 30).map(img => ({
        alt: String(img.alt || "").slice(0, 180),
        src: cleanUrl(img.currentSrc || img.src || ""),
        loaded: !!(img.complete && img.naturalWidth > 0),
        width: img.naturalWidth || 0,
        height: img.naturalHeight || 0
      })),
      scroll: {
        x: window.scrollX, y: window.scrollY,
        width: document.documentElement.scrollWidth,
        height: document.documentElement.scrollHeight
      },
      frame: window.top === window.self ? "top" : "embedded"
    };
  }

  if (operation === "click") {
    const match = find(args.description, args.selector, element =>
      /^(BUTTON|A|INPUT)$/.test(element.tagName) ||
      ["button", "link", "menuitem", "tab", "checkbox", "radio"].includes(element.getAttribute("role"))
    );
    if (match.error) return {ok: false, ...match};
    const element = match.element;
    if (element.disabled || element.getAttribute("aria-disabled") === "true")
      return {ok: false, error: "The matched control is disabled."};
    const label = labelOf(element);
    const riskyLabel = /\b(send|publish|delete|remove|pay|purchase|buy|transfer|submit|share|confirm)\b/i.test(label)
      || /^(post|publish post)$/i.test(label.trim());
    const postForm = !!(element.form && String(element.form.method || "get").toLowerCase() === "post");
    const submitControl = element.type === "submit" || element.getAttribute("type") === "submit";
    if ((riskyLabel || postForm || submitControl) && !args.confirmed) {
      return {ok: false, needs_confirmation: true,
        error: "This control may send, publish, delete, share or submit data. Ask the user for explicit approval before clicking."};
    }
    element.scrollIntoView({block: "center", inline: "center"});
    element.click();
    return {ok: true, clicked: label, tag: element.tagName.toLowerCase()};
  }

  if (operation === "type") {
    const match = find(args.description, args.selector, element =>
      /^(INPUT|TEXTAREA)$/.test(element.tagName) || element.isContentEditable
    );
    if (match.error) return {ok: false, ...match};
    const element = match.element;
    if (element.tagName === "INPUT" &&
        (!["text", "search", "email", "url", "tel", "number"].includes(element.type) ||
         ["current-password", "new-password", "one-time-code", "cc-number",
          "cc-exp", "cc-csc"].includes(element.autocomplete)))
      return {ok: false, error: "Protected, credential, payment or non-text input refused."};
    if (element.disabled || element.readOnly)
      return {ok: false, error: "The matched field is disabled or read-only."};
    element.scrollIntoView({block: "center", inline: "center"});
    element.focus();
    const text = String(args.text ?? "");
    if (element.isContentEditable) {
      if (args.clear_first) element.textContent = "";
      element.textContent = (element.textContent || "") + text;
    } else {
      const proto = element.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      const setter = Object.getOwnPropertyDescriptor(proto, "value")?.set;
      const value = args.clear_first ? text : String(element.value || "") + text;
      if (setter) setter.call(element, value); else element.value = value;
    }
    element.dispatchEvent(new InputEvent("input", {bubbles: true, inputType: "insertText", data: text}));
    element.dispatchEvent(new Event("change", {bubbles: true}));
    const verified = element.isContentEditable
      ? (element.textContent || "").endsWith(text)
      : String(element.value || "").endsWith(text);
    return {ok: true, verified, field: labelOf(element), chars: text.length, submitted: false};
  }

  if (operation === "scroll") {
    const direction = String(args.direction || "down").toLowerCase();
    const amount = Math.max(1, Math.min(1800, Number(args.amount) || 500));
    const delta = direction === "up" ? -amount : direction === "left" ? -amount :
      direction === "right" ? amount : amount;
    if (direction === "left" || direction === "right") window.scrollBy({left: delta, behavior: "auto"});
    else window.scrollBy({top: delta, behavior: "auto"});
    return {ok: true, scroll_x: window.scrollX, scroll_y: window.scrollY};
  }

  if (operation === "page_info") {
    const active = document.activeElement;
    return {
      ok: true, title: document.title, url: cleanUrl(location.href),
      ready_state: document.readyState,
      active_tag: active?.tagName?.toLowerCase() || "",
      active_role: active?.getAttribute?.("role") || "",
      active_label: active ? labelOf(active) : "",
      active_input_type: active?.type || "",
      active_form_method: active?.form?.method || ""
    };
  }
  return {ok: false, error: "Unsupported page operation: " + operation};
}

async function runPageOperation(tabId, operation, args) {
  let rows;
  try {
    rows = await chrome.scripting.executeScript({
      target: {tabId, allFrames: true},
      func: pageOperation,
      args: [operation, args]
    });
  } catch (error) {
    // Some protected or sandboxed frames may reject all-frame injection.
    // Keep the established top-frame path as a bounded fallback.
    rows = await chrome.scripting.executeScript({
      target: {tabId},
      func: pageOperation,
      args: [operation, args]
    });
  }
  const entries = (rows || []).filter(row => row && row.result)
    .map(row => ({...row.result, frame_id: row.frameId ?? -1}));
  if (!entries.length) return {ok: false, error: "No accessible page frame returned a result."};

  if (operation === "inspect") {
    const top = entries.find(row => row.frame_id === 0) || entries[0];
    return {
      ...top,
      controls: entries.flatMap(row => (row.controls || []).map(control => ({
        ...control, frame_id: row.frame_id
      }))),
      images: entries.flatMap(row => (row.images || []).map(item => ({
        ...item, frame_id: row.frame_id
      }))),
      page_text: entries.map(row => row.frame_id === 0 ? (row.page_text || "") :
        (row.page_text ? "\\n[Embedded frame " + row.frame_id + "]\\n" + row.page_text.slice(0, 2500) : ""))
        .filter(Boolean).join("\\n").slice(0, 18000),
      frames: entries.map(row => ({
        frame_id: row.frame_id,
        url: row.url || "",
        title: row.title || "",
        frame: row.frame || "",
        controls: row.controls || [],
        page_text: row.frame_id === 0 ? undefined : (row.page_text || "").slice(0, 2500)
      }))
    };
  }
  if (operation === "page_info") {
    const top = entries.find(row => row.frame_id === 0) || entries[0];
    const focused = entries.find(row => row.active_tag && !["body", "html"].includes(row.active_tag)) || top;
    return {
      ...focused,
      active_form_method: entries.some(row => String(row.active_form_method || "").toLowerCase() === "post")
        ? "post" : (focused.active_form_method || "")
    };
  }
  if (operation === "scroll") return entries.find(row => row.frame_id === 0) || entries[0];

  const successes = entries.filter(row => row.ok === true);
  if (successes.length === 1) return successes[0];
  if (successes.length > 1) return {
    ok: false,
    error: "The requested control matched in more than one frame; refusing an ambiguous action.",
    frame_matches: successes.map(row => ({frame_id: row.frame_id, field: row.field || row.clicked || ""}))
  };
  const top = entries.find(row => row.frame_id === 0) || entries[0];
  return {...top, frame_errors: entries.filter(row => row.ok === false)
    .map(row => ({frame_id: row.frame_id, error: row.error || "No match"}))};
}

const debugEvents = new Map();
function pushDebug(tabId, event) {
  const rows = debugEvents.get(tabId) || [];
  rows.push({...event, at: new Date().toISOString()});
  while (rows.length > 100) rows.shift();
  debugEvents.set(tabId, rows);
}
chrome.debugger.onEvent.addListener((source, method, params) => {
  if (!source.tabId) return;
  if (method === "Network.loadingFailed") {
    pushDebug(source.tabId, {
      kind: "network_failure", error: params.errorText || "request failed",
      resource: params.type || "", canceled: !!params.canceled
    });
  } else if (method === "Network.responseReceived" && params.response &&
             params.response.status >= 400) {
    pushDebug(source.tabId, {
      kind: "http_error", status: params.response.status,
      resource: params.type || "", url: safeUrl(params.response.url || "")
    });
  } else if (method === "Runtime.exceptionThrown") {
    const details = params.exceptionDetails || {};
    pushDebug(source.tabId, {
      kind: "javascript_exception",
      message: String(details.text || details.exception?.description || "JavaScript exception").slice(0, 500),
      line: details.lineNumber || 0,
      column: details.columnNumber || 0
    });
  } else if (method === "Log.entryAdded") {
    const entry = params.entry || {};
    if (entry.level === "error" || entry.level === "warning") {
      pushDebug(source.tabId, {
        kind: "console_" + entry.level,
        message: String(entry.text || "").slice(0, 500),
        url: safeUrl(entry.url || "")
      });
    }
  } else if (method === "Runtime.consoleAPICalled" && params.type === "error") {
    pushDebug(source.tabId, {
      kind: "console_error",
      argument_types: (params.args || []).map(arg => arg.type || "unknown").slice(0, 8)
    });
  }
});
chrome.debugger.onDetach.addListener(source => {
  if (source.tabId) pushDebug(source.tabId, {kind: "debugger_detached"});
});

async function cdp(tabId, method, params = {}) {
  return chrome.debugger.sendCommand({tabId}, method, params);
}

async function withDebugger(tabId, callback) {
  let attached = false;
  try {
    await chrome.debugger.attach({tabId}, "1.3");
    attached = true;
    await cdp(tabId, "Network.enable");
    await cdp(tabId, "Runtime.enable");
    await cdp(tabId, "Log.enable");
    return await callback();
  } finally {
    if (attached) {
      try { await chrome.debugger.detach({tabId}); } catch (_) {}
    }
  }
}

async function execute(command) {
  const operation = command.operation;
  const args = command.arguments || {};

  if (operation === "list_tabs") {
    const tabs = await chrome.tabs.query({});
    return {ok: true, tabs: tabs.map(tab => ({
      id: tab.id, title: tab.title || "", url: safeUrl(tab.url || ""),
      active: !!tab.active, window_id: tab.windowId, status: tab.status || ""
    }))};
  }

  if (operation === "navigate") {
    const tab = await activeTab();
    if (!/^https?:\/\//i.test(String(args.url || "")))
      return {ok: false, error: "Navigation requires an explicit HTTP or HTTPS URL."};
    await chrome.tabs.update(tab.id, {url: String(args.url)});
    return {ok: true, tab_id: tab.id, navigation_requested: true};
  }
  if (operation === "new_tab") {
    const properties = {};
    if (args.url) {
      if (!/^https?:\/\//i.test(String(args.url))) return {ok: false, error: "Only HTTP/HTTPS URLs are allowed."};
      properties.url = String(args.url);
    }
    const tab = await chrome.tabs.create(properties);
    return {ok: true, tab_id: tab.id, created: true};
  }
  if (operation === "switch_tab") {
    const tabId = Number(args.tab_id);
    const tab = await chrome.tabs.get(tabId);
    await chrome.tabs.update(tabId, {active: true});
    await chrome.windows.update(tab.windowId, {focused: true});
    return {ok: true, tab_id: tabId, title: tab.title || ""};
  }
  if (operation === "close_tab") {
    const tab = await activeTab();
    await chrome.tabs.remove(tab.id);
    return {ok: true, closed_tab_id: tab.id};
  }
  if (operation === "reload") {
    const tab = await activeTab();
    await chrome.tabs.reload(tab.id);
    return {ok: true, tab_id: tab.id, reload_requested: true};
  }
  if (operation === "back" || operation === "forward") {
    const tab = await activeTab();
    if (operation === "back") await chrome.tabs.goBack(tab.id);
    else await chrome.tabs.goForward(tab.id);
    return {ok: true, tab_id: tab.id, navigation_requested: true};
  }

  const tab = await activeTab();
  if (!tab.id || !/^https?:/i.test(tab.url || ""))
    return {ok: false, error: "This tab does not permit page scripting (browser-internal pages are protected)."};
  if (operation === "press") {
    const parts = String(args.key || "Enter").toLowerCase().split("+");
    const keyName = parts.pop();
    const modifiers = parts.reduce((bits, part) => bits |
      ({alt: 1, ctrl: 2, control: 2, meta: 4, cmd: 4, shift: 8}[part] || 0), 0);
    const keyMap = {
      enter: ["Enter", "Enter", 13], tab: ["Tab", "Tab", 9],
      escape: ["Escape", "Escape", 27], esc: ["Escape", "Escape", 27],
      backspace: ["Backspace", "Backspace", 8], delete: ["Delete", "Delete", 46],
      space: [" ", "Space", 32], arrowup: ["ArrowUp", "ArrowUp", 38],
      arrowdown: ["ArrowDown", "ArrowDown", 40], arrowleft: ["ArrowLeft", "ArrowLeft", 37],
      arrowright: ["ArrowRight", "ArrowRight", 39], home: ["Home", "Home", 36],
      end: ["End", "End", 35], pageup: ["PageUp", "PageUp", 33],
      pagedown: ["PageDown", "PageDown", 34], f5: ["F5", "F5", 116]
    };
    let mapped = keyMap[keyName];
    if (!mapped && keyName.length === 1) {
      const upper = keyName.toUpperCase();
      mapped = [keyName, /^[A-Z]$/.test(upper) ? "Key" + upper : "Digit" + keyName,
        upper.charCodeAt(0)];
    }
    if (!mapped) return {ok: false, error: "Unsupported key name: " + keyName};
    if (keyName === "enter") {
      const page = await runPageOperation(tab.id, "page_info", {});
      if (page.active_form_method === "post" && !args.confirmed) {
        return {ok: false, needs_confirmation: true,
          error: "Enter would submit a POST form. Ask the user before submitting it."};
      }
    }
    await withDebugger(tab.id, async () => {
      await cdp(tab.id, "Input.dispatchKeyEvent", {
        type: "keyDown", key: mapped[0], code: mapped[1],
        windowsVirtualKeyCode: mapped[2], modifiers
      });
      await cdp(tab.id, "Input.dispatchKeyEvent", {
        type: "keyUp", key: mapped[0], code: mapped[1],
        windowsVirtualKeyCode: mapped[2], modifiers
      });
    });
    return {ok: true, key: parts.concat([keyName]).join("+"), input_delivered: true};
  }

  if (operation === "debug") {
    debugEvents.set(tab.id, []);
    const inspection = await runPageOperation(tab.id, "inspect", {});
    let debuggerResult = [];
    let debuggerUnavailable = "";
    try {
      debuggerResult = await withDebugger(tab.id, async () => {
        await pause(1400);
        return (debugEvents.get(tab.id) || []).slice(-60);
      });
    } catch (error) {
      // Chrome permits only one chrome.debugger attachment per tab. ChatGPT
      // Desktop, DevTools or another approved debugger may already own it.
      // Preserve that session: keep the page-level inspection and report that
      // CDP events are unavailable instead of failing the whole diagnosis.
      debuggerUnavailable = String(error?.message || error).slice(0, 400);
    }
    return {
      ok: true, tab: {id: tab.id, title: tab.title || "", url: safeUrl(tab.url || "")},
      page: inspection || {},
      devtools: {
        source: "Chrome DevTools Protocol debugger session",
        available: !debuggerUnavailable,
        events: debuggerResult,
        unavailable_reason: debuggerUnavailable,
        note: debuggerUnavailable
          ? "Page inspection succeeded, but another debugger may own this tab. JERVIS did not detach or interfere with it."
          : "Only events observed while this diagnostic session was attached are included; no page reload was forced."
      }
    };
  }

  return await runPageOperation(tab.id, operation, args);
}

async function runCommand(command) {
  let result;
  try {
    result = await execute(command);
  } catch (error) {
    result = {
      ok: false,
      error: String(error?.message || error),
      permission_hint: String(error?.message || "").toLowerCase().includes("permission")
        ? "Check the extension's site access and debugger permission in Chrome."
        : ""
    };
  }
  try {
    await api("/result", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({id: command.id, result})
    });
  } catch (_) {}
}

async function pollLoop() {
  if (polling) return;
  polling = true;
  while (true) {
    try {
      const command = await api("/poll");
      if (command && command.id && command.operation) await runCommand(command);
      else await pause(350);
    } catch (error) {
      token = "";
      await pause(2200);
    }
  }
}
pollLoop();
