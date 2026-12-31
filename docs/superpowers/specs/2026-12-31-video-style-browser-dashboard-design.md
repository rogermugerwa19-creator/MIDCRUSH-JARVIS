# Video-Style JARVIS Browser Dashboard

**Status:** Implemented and CI-verified on `feature/jarvis-remote-hud` (code head `7588d9fba432b55250001430a1066f11efa6702f`).

## Intent

Bring the paired JARVIS browser experience closer to the dashboard shown in the user's reference video: an overview, a real connected-app network, workflow history and templates, file management, and the existing voice/chat command surface. This is a browser dashboard for the existing Windows/native JARVIS application, not a second cloud-hosted JARVIS product.

The reference demonstrates a dashboard/network/workflow/file experience with voice interaction and multi-app orchestration. The current application already has a native HUD, Gemini Live voice, plugin manager, persistent workflow runner, a QR-paired HTTPS companion, an encrypted command channel, file upload/list/download, and a WebSocket activity stream. The next phase composes those real capabilities into a useful browser dashboard instead of duplicating the backend.

## Delivered implementation

The paired FastAPI dashboard now has bearer-authenticated `/api/overview`, `/api/integrations`, `/api/workflows`, workflow-start and workflow-control endpoints. Server callbacks are wired to the actual local plugin registry and persistent workflow service. Integration metadata is allowlisted; workflow responses omit the raw user task and connector argument dictionaries; file records include modification time. Workflow start/control callbacks run off the FastAPI event loop.

The paired browser now opens on an Overview page and provides five responsive views: Overview, Apps / Network, Workflows, Files and Command. The original command stream, global command composer, microphone, WAKE control, AES-GCM/PBKDF2 helpers, QR login, WebSocket command stream and phone-audio transport remain in place. Apps and guided templates use the actual local plugin registry; Inbox Brief and Schedule Prep require a valid/enabled/CONNECTED `google_workspace` plugin, while Project Pulse requires `github` or `repository_hub`. Untrusted connector names, descriptions, workflow reports/results and filenames are rendered as text.

The browser can queue a workflow and pause, resume or cancel it. It has no confirmation operation or approval button: consequential connector actions continue to require the existing native Windows HUD CONFIRM. `needs_review` jobs are shown without retry controls. There is no claim of 150+ integrations, no new cloud backend, no arbitrary filesystem browsing, and no remote file deletion.

## Goals

1. **Overview:** Show honest live counts for enabled/verified apps, active/recent workflows, uploaded files, and recent activity from the existing dashboard server. Do not invent token usage, cost, success rates, or service availability.
2. **Apps / Network:** Render the actual `PluginRegistry.list_for_ui()` results, including validity, enabled state, and connection status. Only a status of `CONNECTED` means a connector was recently verified. The browser view is read-only for integration settings; new connections, OAuth and plugin enablement remain in the desktop Plugins Hub.
3. **Workflows:** List persisted workflows with state and step progress, expose a custom natural-language task input and a small set of guided templates, and provide pause/resume/cancel controls. Only the existing workflow runner may execute steps. Consequential operations still require the real desktop HUD CONFIRM gate.
4. **Files:** Show the existing local JARVIS Uploads directory and reuse the authenticated upload/download routes. Do not expose arbitrary filesystem paths or add a remote file-delete operation in this phase.
5. **Voice and command continuity:** Keep the current command composer, wake button, microphone stream, WebSocket activity stream and remote command encryption available from every dashboard page.
6. **Secure by default:** Every new HTTP API endpoint uses the existing bearer-token `_auth` check. Do not change pairing, token issuance, AES-GCM/PBKDF2, WebSocket routes, or TLS behavior. Do not add a phone-side approval endpoint.
7. **Honest integration count:** Show only plugins actually discovered by the local registry. Never claim 150+ integrations unless that number is genuinely implemented and available.

## Approaches

### 1. Replace the app with a separate Next.js dashboard

This would match the video's web-first layout more closely but would duplicate native voice, local connectors, pairing, workflow approval and file-transfer behavior. It would also require a second backend and new authentication. Rejected.

### 2. Expand the current paired browser dashboard — selected

Keep the existing FastAPI service and static browser app. Add a small authenticated read API and narrowly scoped workflow controls backed by callbacks into the real local plugin registry and workflow runner. Add Overview, Apps, Workflows, Files and Command pages to the static browser app. The existing native HUD remains the authority for approvals and connection settings.

This is the smallest route to the video's browser dashboard experience while preserving the user's current application and all working remote-control security contracts.

### 3. Add a hosted automation backend

A cloud service could add more app integrations, but would require another account, cloud credentials and execution/approval boundary. It is not necessary for this local-dashboard milestone and is not selected.

## Browser experience

The header retains the JARVIS identity, online/sleep status, encryption badge and local address. A responsive navigation rail switches between:

- **Overview:** summary cards and recent activity.
- **Apps:** cards for discovered plugins with their real connection state and explanation; a note directs account setup to the desktop Plugins Hub.
- **Workflows:** guided task templates, a custom task field, saved jobs, step progress, report viewing, and pause/resume/cancel controls.
- **Files:** uploaded files with size/date and secure download links; file upload continues to use the existing upload flow.
- **Command:** the original live conversation stream. The existing composer, mic and WAKE controls remain available on all pages.

Workflow templates are prompts, not claims of guaranteed app capability. A template is enabled only when its required integration is valid, enabled and explicitly `CONNECTED`. If it is not connected, the browser points to the desktop Plugins Hub rather than pretending the integration is ready.

## API contract

All routes below require the same bearer token in the `Authorization` header as the current remote dashboard.

- `GET /api/overview` returns summary counts and a bounded list of recent activity events.
- `GET /api/integrations` returns only allowlisted UI-safe plugin fields: `name`, `description`, `valid`, `enabled`, `builtin`, `connection_status`, and `connection_detail`. It must not return plugin settings or credentials.
- `GET /api/workflows` returns bounded workflow summaries. It must not return stored connector argument dictionaries (which can contain message bodies, IDs or private content).
- `POST /api/workflows` accepts a task string up to 4,000 characters and invokes the existing `workflow_assistant.start_workflow(task, player)` callback.
- `POST /api/workflows/{job_id}/{operation}` accepts only `pause`, `resume`, or `cancel`, and calls the existing workflow control method. There is no `confirm` operation.
- Existing `GET /api/files`, `POST /api/upload`, `GET /uploads/{filename}`, `POST /api/command`, `POST /api/wake`, `/ws`, and `/ws/phone-audio` retain their current security and behavior. The file list may gain a modification timestamp.

The new dashboard callbacks are optional. If no callback is wired, the API returns an explicit unavailable status rather than pretending the data is empty or successful.

## Security and behavior constraints

- Bearer authentication is required for every new data and action endpoint.
- The browser may start a workflow, but cannot approve any connector write. Only the existing desktop HUD can approve it.
- The browser may pause, resume or cancel a job, subject to the workflow state machine; it may not retry ambiguous `needs_review` jobs.
- Integration settings and OAuth secrets are never returned to the browser.
- Workflow responses exclude raw connector arguments. Reports and bounded step results are displayed only to an already-paired/authenticated device.
- DOM rendering uses safe text nodes/textContent for connector names, descriptions, activity and reports. Do not inject connector strings as executable HTML.
- Do not add third-party runtime dependencies or remote-hosted scripts.
- Existing pairing, AES-GCM/PBKDF2, tokens, WebSocket and microphone code must remain behaviorally unchanged.

## Non-goals

- Replacing the native Windows application or building a separate Next.js/Supabase cloud product.
- Claiming 150+ supported applications; the local plugin registry currently provides a smaller real list.
- Creating or authorizing new integrations from the browser; connection setup stays in the desktop Plugins Hub.
- Adding phone-side approval for Gmail, calendar, spreadsheet, chat or any other consequential action.
- Adding new Google API scopes or new document-creation integrations in this dashboard phase.
- Reading or summarizing uploaded files as workflow input; this phase lists and transfers files only.
- Deleting remote files, arbitrary filesystem browsing, shell access, arbitrary HTTP webhook execution, or unrestricted desktop control.
- Changing the existing remote pairing protocol or microphone transport.

## Final verification record

Final code head: `7588d9fba432b55250001430a1066f11efa6702f`.

- Python validation: run `53027962537` — **success**. It passed the existing 56-test discovery suite, focused browser debugger (4), Gemini routing (5), native workflow HUD (5), dashboard API (12), browser contract (7), JavaScript syntax (1), workflow store (6), confirmation (5) and workflow lifecycle (23) suites, plus image-search and plugin-declaration validation.
- Windows desktop/action regression: run `53027962535` — **success**, all 59 steps passed.
- The API tests verify bearer authentication (including expiry), missing callback behavior, secret/argument redaction, real callback counts, start-task validation, and pause/resume/cancel only.
- The browser tests verify all five pages, preservation of old command/voice/crypto IDs, authenticated API use, verified-only templates, absence of phone approval, safe text rendering, and reuse of existing upload/download.
- Node `--check` validates the inline dashboard JavaScript.

These are repository CI checks. They do not prove that a live Google/GitHub account action ran, that the browser UI was visually inspected on the user's phone, or that the desktop executable was installed/launched on the user's computer. Those checks remain unperformed.

## Verification

Automated tests must cover:
- New API endpoints reject missing/expired bearer tokens.
- Integrations response is allowlisted and never includes credentials/config fields.
- Workflow response excludes connector arguments.
- Start endpoint rejects empty and over-limit tasks and invokes the real callback only for valid tasks.
- Control endpoint permits only pause/resume/cancel and never exposes approval.
- Files listing remains confined to the uploads directory.
- Browser tabs, page containers, templates, cards and controls are present and render through safe DOM APIs.
- Existing login, WebSocket, AES-GCM/PBKDF2, command, wake, upload, download, phone-audio and responsive/reduced-motion contracts remain intact.
- Full Python validation and Windows desktop/action regression pass.

## Builder decisions

- Continue on the existing draft PR branch `feature/jarvis-remote-hud`; no new branch or merge is required.
- Use the existing FastAPI static dashboard; no Next.js rewrite and no new runtime library.
- The browser refresh interval for dashboard data is 30 seconds; WebSocket events remain real-time.
- The initial workflow templates are: Inbox Brief (Google Workspace), Schedule Prep (Google Workspace), and Project Pulse (GitHub or Repository Hub). Templates require an explicitly `CONNECTED` integration.
- The native desktop HUD remains the only approval authority. If a workflow needs a protected write, its approval banner appears on the Windows JARVIS instance.
- Use GitHub connected tools and CI as the repository environment; no local Windows install, live account action or deployment is claimed.
