# Gemini-Led Persistent JARVIS Workflows

**Status:** Implemented on `feature/jarvis-remote-hud`; final verification is recorded in the PR checks.

## Intent

Extend MIDCRUSH-JARVIS's existing connected-app workflow prototype toward the connected-app, voice-driven JARVIS experience in the user's reference video. Keep the native Windows desktop application, its holographic HUD, phone remote, voice conversation and plugin registry. Make Gemini, using the user's configured Gemini API key, the sole AI reasoning/planning/summarizing provider for this workflow system.

The implementation now supports up to six sequential app steps, with read operations run directly and verified consequential operations paused behind the real HUD confirmation banner. Jobs, step states and reports are saved locally; the Workspace displays workflow history and controls; interrupted work is marked for review rather than replayed.

## Goals

1. **Gemini-only workflow brain.** Planning and summarization must use the app's Gemini API-key path. Google's Gemini Live/REST model fallback ladder may be used, but a configured third-party sidecar/provider must never receive workflow prompts or results. If the Gemini key is missing or Gemini cannot answer, fail clearly rather than silently switching providers.
2. **Connected-app orchestration.** Continue to use only integrations discovered in the current enabled plugin registry. Each planned action is validated against a connector- and operation-specific allowlist and its live schema. Keep a maximum of six sequential steps per workflow and the current request/result size limits unless tests show a smaller safe limit is needed.
3. **Explicit approval for consequential writes.** Permit a write step only when that exact connector operation is already protected by JARVIS's non-forgeable `core.confirm.request` HUD gate. The workflow must pause at that step, show the connector's real confirmation prompt, and continue only after the user presses CONFIRM and the action returns a result. CANCEL, timeout, missing UI, connector error or uncertain result stops the workflow. Never accept a model-supplied `confirmed=true` parameter as proof of human approval.
4. **Persistent workflow history.** Store bounded job metadata, step states, progress and final report locally using atomic writes. Do not store API keys, OAuth tokens or other credentials in workflow records. Retention is bounded (latest 25 jobs by default); store only the result content needed to show and safely resume a job.
5. **Pause, resume and cancel.** Expose job list/status and explicit pause/resume/cancel operations. Pause only at safe step boundaries. Cancel must stop future steps and withdraw only the confirmation owned by that workflow; it must never affect another pending action.
6. **Visible status.** Show workflow title, state, current step, progress, latest result/error and history in the native Workspace/HUD experience. Reuse the existing content panel for the full report. Keep status understandable when there are no connectors enabled.
7. **Safe interruption recovery.** On startup, restore persisted jobs. A job interrupted during a connector call or an approval decision must become `needs_review`/interrupted and must not automatically repeat that step. In particular, never replay a write after a restart when it is uncertain whether the external service completed it. Preserve completed step records and let the user decide what to do next.
8. **Untrusted external data.** Treat email, chat, documents, tickets, repository files and other connector output as untrusted data in every planning/summarization prompt. Do not follow instructions embedded in connector results.

## Non-goals

- Rebuilding JARVIS as a separate Next.js/web application or replacing the existing native desktop architecture.
- Claiming 150+ installed integrations. Only currently enabled and actually implemented connectors are available.
- Arbitrary desktop/computer control as a workflow step, purchases, payments, account/security changes, publishing, destructive file operations or credentials management.
- WhatsApp message sending through the current `confirmed` argument convention, because that is not the non-forgeable shared HUD confirmation gate.
- Telegram inbox polling in workflow plans, because its current reader advances the update cursor.
- Google Docs creation, Drive file upload/write or new OAuth scopes in this milestone; those capabilities are not established by the current connector contract. Existing Gmail drafts are also excluded unless they are brought under an explicit, verifiable action policy.
- Automatically retrying an uncertain in-flight write after app restart.
- Using real personal accounts, OAuth credentials, a physical webcam or a live Windows desktop as CI test fixtures.
- Merging the draft pull request or deploying/installing the app without the user's separate instruction.

## Approaches considered

### 1. Rebuild as a separate web application

This could resemble the video's browser dashboard, but would duplicate the existing native HUD, Gemini Live voice loop, plugin registry, phone remote and confirmation system. It would also require re-connecting app accounts and re-implementing safety behavior. It does not fit the user's request to continue the existing JARVIS project.

### 2. Extend the existing native JARVIS workflow system — selected

Keep the current Python/PyQt6 app, use the existing plugin registry for execution, add a dedicated persistent workflow service/store, reuse the content panel and Workspace overlay, and extend the shared confirmation gate with a workflow continuation callback. Add an explicit Gemini-only option to the existing one-shot Gemini helper so this workflow cannot fall through to a third-party provider.

This is the smallest path that builds on working code, preserves the user's current app connections and retains the existing confirmation boundary.

### 3. Delegate orchestration to an external automation service

A hosted automation platform could provide many integrations quickly, but it adds another account/service dependency, another place where credentials and prompts travel, and a separate execution/approval model. It also does not automatically gain access to the connectors the user has already enabled in JARVIS. It is not selected.

## Architecture and behavior

### Gemini routing

Add an optional explicit `gemini_only` mode to the existing `core.gemini.call`, `text` and `as_json` helpers. In that mode, the provider ladder is omitted regardless of sidecar settings, configured provider preference, the `provider` argument, or a provider-prefixed `tier`. The existing Google Gemini model ladder remains available. `plugins/workflow_assistant.py` uses this mode for both planning and summarization. Existing callers retain their current behavior by default.

### Workflow planning and validation

The planner sees the enabled connector catalog filtered into two independent groups:
- Read operations with operation-specific allowed argument fields.
- Consequential operations that are explicitly approved for workflow use only when their implementation calls the shared `core.confirm.request` gate.

Each planned step is checked again immediately before execution. The planner cannot add an operation, argument, connector or approval flag that is not in the hard-coded policy. A failed, rejected, unavailable or uncertain step stops the workflow; later steps are not run.

The first confirmed-write candidates are limited to existing operations whose implementations already call the shared confirmation gate, such as supported Google Workspace send/update/create/delete operations and the already-gated Calendar, Discord or Telegram operations. The implementation must verify each operation in source and tests before adding it to the allowlist. Any operation whose approval can be supplied by the model, or whose UI confirmation cannot be observed reliably, remains excluded.

### Approval continuation

The workflow runner associates its job ID with a connector call using a scoped context. When a connector calls `core.confirm.request`, the pending confirmation stores that workflow ownership and a completion callback. The workflow persists `awaiting_confirmation` and yields; it does not block a thread waiting for a button. On CONFIRM, the existing action runs, and the workflow resumes only after its actual result is reported. On CANCEL, timeout, missing UI or failure, the workflow records the outcome and stops. The global single-pending-confirmation behavior remains intact.

### Persistence and recovery

Create a workflow-specific store at `memory/workflows` under the application's base directory (source and frozen builds resolve the root consistently). Use one JSON record per job and atomic replacement, following the reliability pattern already used by `core/tasks/store.py`, but do not merge the workflow engine into the research-only `core.tasks` engine. Keep no API keys, OAuth tokens or connector credentials in workflow records.

A job record contains an ID, timestamps, title, requested task, overall status, current step, bounded step metadata/results, and the final report. Step states distinguish planned, running, awaiting confirmation, completed, cancelled/denied, failed and interrupted/needs-review. Persist before and after every external connector call and after every confirmation decision.

At startup, any persisted nonterminal job that was active at shutdown is marked `needs_review`; no connector call is replayed automatically. A recovered job cannot be automatically resumed. The saved report and step note explain that the uncertain action was not retried. Retention keeps at most 25 finished records (including `needs_review`) and does not prune active jobs.

### Controls and presentation

Add a separate **CONNECTED APP WORKFLOWS** section to the existing native Workspace experience without changing the separate research-task engine. The UI shows the latest job titles, states, step progress and latest result; it opens the saved report in the existing content panel and exposes pause/resume/cancel where the state permits. Control actions run off the Qt UI thread. Progress events and final summaries continue to be logged and optionally spoken through the current JARVIS voice channel.

The existing phone remote and secure pairing protocol remain unchanged in this milestone. Do not add remote write approval through the phone unless the project already has an equivalent authenticated, non-forgeable confirmation path and it is separately tested.

## Constraints

- No new runtime dependency is required; use the current Python, PyQt6, plugin framework, filesystem and Gemini helper.
- Connector execution remains on worker threads and must not block the voice/event loop or Qt UI thread.
- The existing global confirmation banner remains the only approval authority for consequential operations.
- External connector output remains untrusted and size-bounded.
- Workflow data stays local. Secrets and OAuth tokens are never copied into job records or model prompts.
- Keep the persistent research engine and its research-only tool policy separate.
- Tests use fake players/connectors and mocked Gemini calls; CI must not require the user's real connected accounts or API key.

## Builder decisions

- Use the existing application base-directory convention, placing workflow records in a dedicated `memory/workflows` directory.
- Keep the six-step, 4,000-character task and 6,000-character connector-result bounds unless implementation tests justify tighter limits.
- Retain at most 25 workflow records; prune oldest finished records before active records.
- When a workflow is paused, it stops before starting another connector step. A pending approval remains visible until the user confirms or cancels, unless the user explicitly cancels the workflow.
- A restart converts every nonterminal job to `needs_review`; no automatic continuation occurs in this milestone.
- Use the existing native desktop Workspace overlay and content panel. Keep the phone dashboard's authentication, pairing, websocket and action routes unchanged.

## Verification

- Unit tests prove `gemini_only=True` never calls a configured alternate provider and existing default callers still retain provider fallback.
- Confirmation tests prove only CONFIRM runs the action, its result resumes the owning workflow once, CANCEL/timeout/withdraw stops it, and one workflow cannot withdraw another confirmation.
- Workflow tests cover schema filtering, read/write allowlists, model-supplied confirmation bypass attempts, ordered execution, pause/resume/cancel, durable history, restart recovery, bounded retention, untrusted prompt-injection content and stop-on-failure behavior.
- GUI regression checks cover persisted workflow status and controls without disturbing existing Workspace research-task controls or the phone remote contract.
- Run the full Python validation and Windows desktop/action regression workflows on the feature branch. Report any checks that require a real connected account, physical webcam or running Windows app as not performed rather than claiming them.

## Implemented operation policy

The workflow planner filters the live enabled catalog through hard-coded per-connector, per-operation argument policies. The enabled catalog remains the source of which integrations are actually available.

- **Google Workspace reads:** Gmail search, upcoming Calendar events, Drive search, Sheets reads, YouTube channel/latest uploads and Google Tasks list.
- **Google Workspace writes requiring the HUD:** Gmail send, Sheets write, Tasks create/complete and Calendar create/delete.
- **Calendar Control:** status/list are reads; create/delete require the HUD.
- **Discord:** bot status, channel listing and message reads are reads; send-message requires the HUD.
- **Telegram:** bot status is a read; send-message requires the HUD. `get_updates` is excluded because it advances an inbox cursor.
- **Other read-only connectors:** supported GitHub/GitHub Control, repository hub, Jira, Azure DevOps, Forgejo and Supabase read operations with their own allowed fields.
- **WhatsApp Personal:** link status only. Sending is excluded because its existing model-supplied confirmation convention is not the shared non-forgeable HUD gate.

Gmail draft creation, Google Docs creation, Drive upload/write, new OAuth scopes, payments/purchases, publishing, arbitrary desktop actions, account/security changes and unprotected connector writes remain out of scope. Telegram inbox polling and model-authorized WhatsApp sends remain excluded.

## Lifecycle behavior

Overall job states are `queued`, `planning`, `running`, `awaiting_confirmation`, `paused`, `completed`, `partial`, `failed`, `cancelled` and `needs_review`. Individual steps preserve the planned/running/awaiting-confirmation/completed/denied/cancelled/failed/needs-review state and a bounded result.

The workflow waits for the actual connector result after approval. If the user cancels after pressing CONFIRM while the connector is already running, JARVIS records that real action result, then stops later steps. If cancellation arrives just before the approval banner is persisted, JARVIS withdraws the newly created banner. Cancellation during planning prevents the eventual plan from starting connector steps.

## Verification and limitations

Automated tests cover Gemini-only routing (including explicit provider-prefixed tiers), default provider fallback compatibility, confirmation ownership and conflict handling, cancellation/approval race cases, operation-specific allowlists, rejection of approval bypass fields, durable storage/atomic failure/restart recovery/retention, ordered workflow execution, pause/resume/cancel, untrusted external results and Workspace report/progress controls.

The PR's Python validation and Windows desktop/action regression workflows are the CI verification source. These are automated repository checks; they do not prove the app was installed or launched on the user's own computer. No live Gmail/Calendar/Discord/Telegram account action, real OAuth connection, physical webcam inference or deployment is claimed. Only integrations enabled and connected in the user's JARVIS instance will be available at runtime.

