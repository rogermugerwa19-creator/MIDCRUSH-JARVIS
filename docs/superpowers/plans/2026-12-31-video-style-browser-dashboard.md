# Video-Style JARVIS Browser Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** Turn the secure paired JARVIS browser companion into an honest, responsive dashboard with Overview, Apps, Workflows, Files and Command views while preserving the native app and remote security protocols.

**Architecture:** Extend the existing FastAPI dashboard with authenticated, callback-backed APIs to the local plugin registry and persistent workflow runner. Update the existing static browser app to consume those APIs and render dashboard pages; do not introduce a second backend, new runtime dependency or phone-side write approval.

**Tech Stack:** Python, existing FastAPI/Starlette, static HTML/CSS/JavaScript, existing GitHub Actions validation.

**Spec:** \x60docs/superpowers/specs/2026-12-31-video-style-browser-dashboard-design.md\x60

## Global Constraints

- Continue on \x60feature/jarvis-remote-hud\x60; keep PR #21 open, draft and unmerged.
- Preserve QR pairing, bearer-token auth, AES-GCM, PBKDF2 at 200,000 rounds, the existing WebSocket command route, phone microphone route, TLS behavior, wake control and existing upload/download routes.
- Every new data/action route must call the existing bearer-token auth guard.
- New integration responses use an explicit UI allowlist; never send plugin settings, OAuth tokens or secrets.
- New workflow responses must not include stored connector argument dictionaries.
- Only the existing desktop HUD CONFIRM gate may approve consequential connector actions. No browser/phone approval endpoint.
- The workflow runner retains its existing 4,000-character task cap and pause/resume/cancel/restart rules.
- Templates require valid, enabled integrations with connection status exactly \x60CONNECTED\x60.
- No new runtime dependencies, hosted scripts, Next.js application or claim of 150+ installed integrations.
- No arbitrary filesystem browsing, remote file delete, arbitrary shell command or arbitrary HTTP webhook operation.

## Review Focus

1. Expired/missing bearer token — every dashboard data and control endpoint refuses it without invoking callbacks.
2. Untrusted connector names, descriptions, workflow results or file names containing HTML/script — render as text, never executable markup.
3. Persisted workflow step arguments containing private message bodies or IDs — never serialize them to the paired browser.
4. Required integration disabled, broken or not verified — disable its guided template and explain the desktop Plugins Hub path.
5. A workflow in \x60needs_review\x60 or another invalid state — browser controls must defer to \x60control_job\x60 and never retry or confirm it.

---

### Task 1: Add the authenticated dashboard API and local callbacks

**Files:**
- Modify: \x60dashboard/server.py\x60
- Modify: \x60plugins/workflow_assistant.py\x60
- Modify: \x60main.py\x60
- Create: \x60tools/test_dashboard_api.py\x60
- Modify: \x60.github/workflows/python-validation.yml\x60

**Interfaces:**
- \x60DashboardServer.set_dashboard_callbacks(integrations=None, workflows=None, start_workflow=None, control_workflow=None)\x60 registers optional local callbacks.
- \x60workflow_assistant.start_workflow(task: str, player) -> str\x60 validates and queues a workflow, returning its job ID.
- \x60GET /api/overview\x60 returns summary counts/recent activity.
- \x60GET /api/integrations\x60 returns allowlisted plugin metadata.
- \x60GET /api/workflows\x60 returns safe workflow summaries without \x60arguments\x60.
- \x60POST /api/workflows\x60 accepts a task up to 4,000 characters.
- \x60POST /api/workflows/{job_id}/{operation}\x60 accepts only pause/resume/cancel.

- [x] **Step 1: Write the failing API tests** in \x60tools/test_dashboard_api.py\x60:
  - \x60test_dashboard_data_endpoints_require_bearer_auth\x60
  - \x60test_integrations_response_uses_allowlist_and_omits_secrets\x60
  - \x60test_workflow_response_omits_connector_arguments\x60
  - \x60test_overview_reports_real_callback_counts_and_activity\x60
  - \x60test_start_workflow_rejects_empty_or_oversized_task\x60
  - \x60test_start_workflow_invokes_callback_for_valid_task\x60
  - \x60test_workflow_control_allows_only_pause_resume_cancel\x60
  - \x60test_workflow_control_requires_auth_and_does_not_confirm\x60
  - \x60test_file_listing_stays_inside_uploads_directory\x60
- [x] **Step 2: Run the API tests and verify RED.** Use FastAPI \x60TestClient\x60 with an in-memory DashboardServer instance and a short-lived test bearer token. Expected: new routes/callbacks are missing.
- [x] **Step 3: Implement callback registration and safe serializers** in \x60dashboard/server.py\x60. Integration fields are explicitly allowlisted. Workflow jobs are limited to the latest eight, with each step limited to safe summary fields (\x60step\x60, \x60tool\x60, \x60purpose\x60, \x60state\x60, \x60result\x60, \x60note\x60); exclude \x60arguments\x60 and the raw task. Overview counts are computed from those real callbacks, the upload directory and bounded server activity history.
- [x] **Step 4: Add authenticated routes** for overview, integrations, workflows, workflow start and workflow control. Reject invalid task length, unknown operation and missing callbacks with explicit 4xx/503 responses. There is no \x60confirm\x60 operation. Add \x60modified\x60 to the existing file-list records without changing upload/download behavior.
- [x] **Step 5: Expose a public workflow start helper** in \x60plugins/workflow_assistant.py\x60 and reuse it from the plugin entry point. Wire plugin-list, workflow-list, workflow-start and workflow-control callbacks from \x60main.py\x60 after the registries and UI are initialized.
- [x] **Step 6: Run API tests and verify GREEN.** Expected: all nine API tests pass; existing remote dashboard tests remain green.
- [x] **Step 7: Compile changed Python modules and commit** as \x60feat: add authenticated browser dashboard APIs\x60.

### Task 2: Build the responsive browser dashboard pages

**Files:**
- Modify: \x60dashboard/static/app.html\x60
- Modify: \x60tools/test_workflow_ui.py\x60 or create \x60tools/test_browser_dashboard.py\x60
- Modify: \x60.github/workflows/python-validation.yml\x60

**Interfaces:**
- Browser data uses the authenticated \x60_authFetch\x60 helper and the new endpoints from Task 1.
- Existing \x60doSend\x60, \x60doWake\x60, mic/WebSocket logic, AES-GCM helpers, file upload and DOM hooks remain in place.
- Dashboard pages: \x60overview\x60, \x60apps\x60, \x60workflows\x60, \x60files\x60, \x60command\x60.

- [x] **Step 1: Write failing browser contract tests**:
  - \x60test_dashboard_navigation_has_all_five_pages\x60
  - \x60test_existing_command_voice_and_crypto_hooks_remain\x60
  - \x60test_dashboard_uses_authenticated_data_apis\x60
  - \x60test_workflow_templates_require_verified_integrations\x60
  - \x60test_workflow_controls_expose_no_phone_approval\x60
  - \x60test_dashboard_renders_untrusted_values_as_text\x60
  - \x60test_files_page_reuses_existing_upload_and_download\x60
- [x] **Step 2: Run the browser tests and verify RED.** Expected: navigation/page containers and API consumers are absent.
- [x] **Step 3: Add responsive page structure and navigation** in \x60dashboard/static/app.html\x60. Keep the existing command stream as the Command page and keep the composer, mic and WAKE buttons available from every page. Preserve current IDs used by JavaScript.
- [x] **Step 4: Add Overview and Apps rendering.** Overview uses only API counts and recent activity. Apps uses actual integration cards and shows status, enabled state and safe connection explanation; it directs account setup to the desktop Plugins Hub.
- [x] **Step 5: Add Workflows rendering.** Add Inbox Brief, Schedule Prep and Project Pulse templates. Each template is enabled only when its named connector is valid, enabled and \x60CONNECTED\x60. Add a custom task field, start button, progress cards, report viewing, and pause/resume/cancel actions. Never add phone CONFIRM.
- [x] **Step 6: Add Files rendering.** Display the existing local upload list, size and modification date, secure download links, and the existing upload picker/progress flow. Do not add file deletion or arbitrary file access.
- [x] **Step 7: Add authenticated refresh and safe DOM updates.** Refresh dashboard data every 30 seconds, use WebSocket messages for live command activity, use \x60textContent\x60/text nodes for all external/plugin content, and preserve reduced-motion/responsive behavior.
- [x] **Step 8: Run the browser and existing remote UI tests and verify GREEN.** Expected: all new browser contract tests and existing login/crypto/remote UI tests pass.
- [x] **Step 9: Commit** as \x60feat: add video-style browser dashboard\x60.

### Task 3: Full verification, documentation and review

**Files:**
- Modify: \x60docs/superpowers/specs/2026-12-31-video-style-browser-dashboard-design.md\x60
- Modify: \x60docs/superpowers/plans/2026-12-31-video-style-browser-dashboard.md\x60
- Modify: \x60.github/workflows/python-validation.yml\x60 if test registration needs adjustment.

- [x] **Step 1: Add focused tests to CI** and ensure compile validation includes \x60dashboard/server.py\x60, \x60plugins/workflow_assistant.py\x60 and \x60main.py\x60.
- [x] **Step 2: Run the complete Python validation and test discovery suite.**
- [x] **Step 3: Run the Windows desktop/action regression workflow.** Confirm the remote pairing, phone command, file, audio, and integration regression tests remain green.
- [x] **Step 4: Review the final changes** for callback ownership, authorization, secret/argument leakage, DOM injection, workflow approval boundaries, and phone transport regressions. Use a self-review because this harness has no code-review subagent.
- [x] **Step 5: Update the spec and plan checkboxes** with exact test counts and final commit SHA. Record any unperformed live account/device checks as not performed.
- [x] **Step 6: Commit** as \x60docs: record browser dashboard verification\x60. Keep PR #21 open, draft and unmerged.

## Completion Record

- Final implementation/code head: `7588d9fba432b55250001430a1066f11efa6702f`.
- Python validation: GitHub Actions run `53027962537` succeeded. Test counts: 56 existing tests, 4 browser-debugger tests, 5 Gemini-routing tests, 5 native workflow HUD tests, 12 authenticated dashboard API tests, 7 browser contract tests, 1 Node JavaScript syntax test, 6 workflow-store tests, 5 confirmation tests, and 23 workflow-assistant tests. Image-search and plugin-declaration validation also passed.
- Windows desktop/action regression: GitHub Actions run `53027962535` succeeded, all 59 steps passed.
- The additional test environment installation in CI uses the same FastAPI/Uvicorn, httpx, cryptography and multipart stack declared by the application. The API tests are not skipped.
- Self-review covered bearer auth and expiry, safe integration/workflow serializers, callback ownership, worker-thread execution, UI text-only rendering, connected-template gating, absence of remote approval, and preservation of the existing companion routes. No independent code-review subagent was available in this session.
- PR #21 remains open, draft and unmerged. The final docs update will trigger another CI pair on the documentation head.
- No live OAuth account action, phone visual inspection, local Windows installation or deployment is claimed.

## Execution Notes

- Execution method: native implementation in this session, using connected GitHub repository tools, Context7 for FastAPI reference, and Superpowers TDD/verification. No local shell or native worktree tool is exposed in this session, so the existing feature branch is the isolated remote work area; do not claim a local worktree or local command execution.
- The user previously selected native implementation and has instructed us to proceed; do not pause between tasks for another execution-method choice.
- The user's draft PR #21 remains the integration point. No merge, deployment, OAuth reconnect, or live third-party action is authorized by this plan.
