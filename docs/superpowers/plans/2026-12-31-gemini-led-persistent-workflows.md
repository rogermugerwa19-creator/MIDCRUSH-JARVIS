# Gemini-Led Persistent JARVIS Workflows Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Extend MIDCRUSH-JARVIS into a dependable native JARVIS-style connected-app assistant, using only the configured Gemini API key for workflow reasoning, with durable workflow state, explicit approval for gated actions, and a visible workspace dashboard.

**Architecture:** Keep the existing Python/PyQt6 desktop app, plugin registry, phone remote and confirmation banner. Add Gemini-only routing to `core.gemini`, a separate atomic workflow store, scoped callbacks in `core.confirm`, a persisted workflow state machine in `plugins.workflow_assistant`, and a workflow history/control panel in the existing Workspace overlay. Do not merge the workflow engine into the research-only background task engine.

**Tech Stack:** Python 3.11+, existing Gemini SDK wrapper, Python standard library (threading, contextvars, json, pathlib, tempfile/os.replace), PyQt6, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-31-gemini-led-persistent-workflows-design.md`

## Global Constraints

- Keep the native MIDCRUSH-JARVIS architecture; do not create a separate Next.js app.
- Workflow planning and summarization use the user's configured Gemini key only; third-party sidecar/provider fallbacks are disabled for these calls.
- Keep existing `core.gemini` default provider behavior unchanged for all other callers.
- Workflow requests are limited to 4,000 characters, six steps and 6,000 characters per connector result.
- Only enabled connectors and hard-coded approved operations/fields are visible to the workflow planner.
- Consequential writes are permitted only when the exact connector implementation uses `core.confirm.request`; no model-supplied confirmation flag can authorize an action.
- Keep one visible confirmation at a time; a workflow can withdraw only its own pending confirmation.
- Do not replay an uncertain in-flight external action after a restart.
- Save workflow records under `memory/workflows`; never store API keys, OAuth tokens or connector credentials in workflow records.
- Keep Telegram inbox polling, WhatsApp model-controlled `confirmed` writes, purchases/payments, publishing, destructive file operations and desktop/computer actions out of the workflow allowlist.
- Do not add OAuth scopes, external services or runtime dependencies for this milestone.
- Preserve the existing secure phone pairing, dashboard routes and remote JavaScript.
- Keep PR #21 open as a draft. Do not merge, release, or deploy.

## Review Focus

1. **Gemini key missing or provider-first setting enabled:** workflow planning must fail clearly or use Gemini only; it must never send workflow content to a configured sidecar provider. Cover in `tools/test_gemini_routing.py`.
2. **Two actions request confirmation concurrently:** the first pending approval must not be silently overwritten by a second; cover in `tools/test_confirm_workflow.py`.
3. **Workflow cancelled while awaiting a connector approval:** only that workflow's approval is withdrawn, and the external action must not run; cover in `tools/test_confirm_workflow.py` and `tools/test_workflow_assistant.py`.
4. **Application exits during a connector write or while awaiting approval:** persisted state must become `needs_review` and the write must not be automatically repeated; cover in `tools/test_workflow_store.py` and `tools/test_workflow_assistant.py`.
5. **Connector returns malformed, failed, pending, or unverified data:** no later step may execute and external text remains untrusted; cover in `tools/test_workflow_assistant.py`.

---

### Task 1: Add explicit Gemini-only routing

**Files:**
- Modify: `core/gemini.py`
- Create: `tools/test_gemini_routing.py`

**Interfaces:**
- Consumes: existing `call(contents, tier, config, timeout_ms, key, provider, vision, extra_body)`, `text(...)`, and `as_json(...)`.
- Produces:
  - `call(..., gemini_only: bool = False)`
  - `text(..., gemini_only: bool = False)`
  - `as_json(..., gemini_only: bool = False)`
  When true, only the existing Gemini Live/REST model ladder is eligible, even if a sidecar provider is configured or preferred. When false, existing behavior is unchanged.

- [x] **Step 1: Write failing routing tests** in `tools/test_gemini_routing.py`:
  - `test_gemini_only_skips_configured_provider_rungs`: patch provider settings to a configured provider-first state and assert that `_provider_call` is never used and only Gemini model candidates are considered.
  - `test_default_call_keeps_existing_provider_fallback`: assert that the current default call still includes a configured provider according to the existing setting.
  - `test_text_and_as_json_forward_gemini_only`: assert both convenience helpers propagate the flag into `call`.
  - `test_gemini_only_without_gemini_key_fails_closed`: assert the call does not use a third-party provider to compensate for a missing Gemini key.
- [x] **Step 2: Run the targeted test and verify RED** using `python tools/test_gemini_routing.py` through GitHub Actions. Expected: the new keyword is unsupported or the provider-exclusion assertions fail for the missing feature, not due to import or test setup errors.
- [x] **Step 3: Implement the optional `gemini_only` keyword** in `core.gemini.call`, `text`, and `as_json`. Bypass configured provider rungs and any explicit provider selection only when this flag is true. Keep all existing callers on the current behavior.
- [x] **Step 4: Run the targeted test and verify GREEN** with `python tools/test_gemini_routing.py`. Expected: all four tests pass.
- [x] **Step 5: Commit** as `feat: add Gemini-only workflow model routing`.


**Task 1 verification record:** The RED run on commit `e96aa0b` failed with the expected unsupported `gemini_only` keyword in the three new call/helper tests; the existing provider-fallback compatibility test passed. The GREEN run on commit `3384a24` passed the Gemini routing test step and the complete Python validation workflow (`53016099888`).

**Task 2 ruling:** The store lives at `core/workflow_store.py`, not under `plugins/`, because CI validates every non-private Python file in `plugins/` as a plugin declaration. A storage helper must not masquerade as a plugin; placing it in `core/` preserves the plugin registry contract.

### Task 2: Create an atomic persistent workflow store

**Files:**
- Create: `core/workflow_store.py`
- Create: `tools/test_workflow_store.py`

**Interfaces:**
- Consumes: standard-library JSON and filesystem operations; the atomic-write pattern in `core/tasks/store.py`.
- Produces:
  - `WorkflowStore(root: Path, keep_finished: int = 25)`
  - `create(job: dict) -> dict`
  - `get(job_id: str) -> dict | None`
  - `update(job_id: str, **fields) -> dict | None`
  - `all(limit: int | None = None) -> list[dict]`
  - `recover_interrupted() -> list[dict]`
  Each job is a separate JSON file, writes use temporary files plus `os.replace`, and records are copied on read so callers cannot mutate stored objects without an update.

- [x] **Step 1: Write failing store tests** in `tools/test_workflow_store.py`:
  - `test_create_get_and_update_round_trip`: persist and reload a job from a temporary directory.
  - `test_update_writes_atomically_and_retains_previous_record_on_replace_failure`: use a controlled replace failure and verify the prior record is preserved.
  - `test_recover_interrupted_marks_active_jobs_needs_review`: active/planning/running/awaiting-confirmation records become `needs_review`; terminal jobs stay terminal.
  - `test_retention_prunes_oldest_finished_jobs_only`: preserve active jobs and the newest 25 finished jobs.
  - `test_store_returns_detached_copies`: mutating a returned dictionary does not change persisted state.
- [x] **Step 2: Run `python tools/test_workflow_store.py` and verify RED.** Expected: import or missing-method failures identify the unimplemented store API.
- [x] **Step 3: Implement the workflow store** with a consistent root path supplied by the workflow plugin, per-job JSON files, atomic replacement, locking, detached copies, recovery marking and bounded pruning.
- [x] **Step 4: Run `python tools/test_workflow_store.py` and verify GREEN.** Expected: all five store tests pass.
- [x] **Step 5: Commit** as `feat: persist connected-app workflow history`.

**Task 2 verification record:** The test-first RED stage first reported the missing `core.workflow_store` API. The store passed all five focused tests and the full Python validation run `53016667519` (exact head `0c757d4`). During validation, the package placement was changed from the initially planned plugin folder to `core/workflow_store.py`; the reason is recorded in the Task 2 ruling above. A test-only patch target was then updated to match the new module path.

### Task 3: Attach workflow ownership to confirmation decisions

**Files:**
- Modify: `core/confirm.py`
- Create: `tools/test_confirm_workflow.py`

**Interfaces:**
- Consumes: existing `request(key, title, detail, run, report=None, on_cancel=None)`, `resolve(accepted)`, and `withdraw(key)`.
- Produces:
  - `workflow_context(workflow_id: str, on_resolution: Callable[[str, bool], None])` as a context manager for a connector invocation.
  - `withdraw_workflow(workflow_id: str) -> bool`.
  A confirmation created inside the context stores the workflow owner and a one-shot resolution callback. The callback receives the completed action result plus `True` after CONFIRM, or a cancellation/expiry/failure reason plus `False` otherwise.

- [x] **Step 1: Write failing confirmation tests** in `tools/test_confirm_workflow.py`:
  - `test_confirm_runs_action_then_notifies_owning_workflow_once`: the action runs only after `resolve(True)`, then its result reaches the captured workflow callback exactly once.
  - `test_cancel_and_expiry_notify_workflow_without_running_action`: cancellation and timeout notify `False` and never call the action.
  - `test_withdraw_workflow_only_withdraws_its_own_pending_confirmation`: a different workflow ID cannot withdraw the active banner.
  - `test_second_pending_confirmation_does_not_overwrite_first`: a second request is refused while the first is pending and its callback is resolved as not approved.
  - `test_confirmation_without_bound_ui_fails_closed_and_notifies_workflow`: callback receives failure and the action never runs.
- [x] **Step 2: Run `python tools/test_confirm_workflow.py` and verify RED.** Expected: missing context/ownership APIs and no workflow callback behavior.
- [x] **Step 3: Implement scoped confirmation context** with `contextvars.ContextVar`, capture its callback in `_Pending`, notify it exactly once on every accepted/cancelled/expired/unavailable path, and add workflow-specific withdrawal. Refuse to replace an existing live pending confirmation. Keep existing non-workflow confirmation callers compatible.
- [x] **Step 4: Run `python tools/test_confirm_workflow.py` and verify GREEN.** Expected: all five tests pass; existing confirmation callers still resolve normally.
- [x] **Step 5: Commit** as `feat: link HUD approvals to owning workflows`.

**Task 3 verification record:** The five confirmation tests first failed with the expected missing `workflow_context` API. The implementation then passed all five focused tests plus Gemini routing, persistent store, existing workflow tests and plugin declaration checks in Python validation run `53016900983` (head `2e63ff9`).

### Task 4: Expand the planner to safe, confirmation-gated operations

**Files:**
- Modify: `plugins/workflow_assistant.py`
- Modify: `tools/test_workflow_assistant.py`

**Interfaces:**
- Consumes: plugin declarations, connector schemas, `core.confirm.request`, and Task 1 Gemini-only routing.
- Produces: per-connector/per-operation field policies for immediate reads and verified HUD-gated writes; strict plan validation; an explicit approval prompt; and Gemini-only planning/summarization.

- [x] **Step 1: Write failing policy and prompt tests** in `tools/test_workflow_assistant.py`:
  - `test_catalog_exposes_verified_hud_gated_writes_but_not_unsafe_operations`
  - `test_plan_rejects_confirmation_bypass_and_wrong_operation_fields`
  - `test_prompt_requires_real_hud_approval_for_confirmed_operations`
  - `test_planner_and_summarizer_are_gemini_only`
- [x] **Step 2: Run the targeted tests and verify RED.** CI run `53017143858` (head `6eb18a1`) failed on the expected missing write policies, Telegram support and Gemini-only calls. Subsequent RED runs exposed the incomplete test fixture and prompt wording, which were corrected.
- [x] **Step 3: Verify every proposed write operation in source**: Google Workspace send/Sheets write/task mutations/Calendar create-delete, Calendar plugin create-delete, Discord send and Telegram send all invoke the shared `core.confirm.request` gate. Gmail draft, Telegram inbox polling and WhatsApp model-controlled send remain excluded.
- [x] **Step 4: Implement the separated read/confirmed policy** and strict per-operation argument fields. The workflow planner cannot supply `confirmed` or other approval tokens.
- [x] **Step 5: Run the targeted test and verify GREEN.** Python validation run `53017598191` passed on head `75a4d15`; the four new policy/Gemini assertions and the previous workflow tests passed.
- [x] **Step 6: Commit** the gated operation policies and tests on `feature/jarvis-remote-hud`.

**Task 4 verification record:** Python validation `53017598191` passed on `75a4d15bcf5e9be49126021d766de235c9672d68`; Windows desktop/action regression `53017598063` also passed.

### Task 5: Implement persistent workflow execution and lifecycle controls

**Files:**
- Modify: `plugins/workflow_assistant.py`
- Modify: `tools/test_workflow_assistant.py`
- Consume: `core/workflow_store.py` and `core.confirm.workflow_context`

**Interfaces:**
- Consumes: persistent `WorkflowStore`, confirmation ownership callbacks, and the Task 4 operation policy.
- Produces:
  - `list_jobs(limit: int = 8) -> list[dict]`
  - `control_job(job_id: str, operation: str) -> bool` for `pause`, `resume`, and `cancel`.
  - plugin operations `run`, `list`, `status`, `pause`, `resume`, and `cancel`.
  - persisted states: `queued`, `planning`, `running`, `awaiting_confirmation`, `paused`, `completed`, `partial`, `failed`, `cancelled`, and `needs_review`.

- [x] **Step 1: Write failing lifecycle tests** in `tools/test_workflow_assistant.py`:
  - `test_run_persists_job_before_worker_starts`
  - `test_pause_at_safe_step_boundary_then_resume`
  - `test_confirmation_pending_is_persisted_then_confirm_resumes_next_step_once`
  - `test_cancel_withdraws_only_own_confirmation_and_prevents_action`
  - `test_pause_during_confirmation_waits_for_decision_then_pauses`
  - `test_restart_recovery_marks_uncertain_step_and_resume_does_not_replay`
  - `test_list_and_status_read_jobs_from_reloaded_store`
- [x] **Step 2: Run targeted workflow tests and verify RED.** After moving the `unittest.main()` guard below the new test class so CI actually discovers it, run `53017814014` failed with the expected missing persistent `_store` API.
- [x] **Step 3: Implement the workflow state machine**:
  - Store jobs under `<application-base>/memory/workflows`, before starting a worker, and checkpoint each step.
  - Wrap connector invocations in `confirm.workflow_context`; pending approvals persist as `awaiting_confirmation` and yield the worker.
  - Continue only after the exact HUD approval callback reports the real connector result.
  - Pause at safe boundaries; preserve a pending approval until it is resolved; cancel withdraws only that job's confirmation.
  - On process start, mark nonterminal jobs `needs_review`; do not replay an uncertain connector step.
  - Bound and persist results; treat connector output as untrusted; retain the newest 25 finished jobs.
- [x] **Step 4: Run `python tools/test_workflow_assistant.py` and verify GREEN.** Python validation run `53018223612` passed all 19 workflow-assistant tests, including pause/resume, approval continuation, cancellation, persistence, restart recovery and prior operation-policy tests.
- [x] **Step 5: Run `python -m unittest discover -s tests -p "test_*.py"` and verify GREEN.** The repository's full Python test discovery step passed in run `53018223612`.
- [x] **Step 6: Commit** the persistent workflow runner and lifecycle controls on `feature/jarvis-remote-hud`.

**Task 5 verification record:** Python validation `53018223612` passed on `698e3e3aaaabcd8f8fdbf359fad331fed2456ac6`, including all 19 workflow-assistant tests and full Python test discovery. Windows desktop/action regression `53018223564` passed all 59 steps on the same workflow-engine revision. The runner stores workflow jobs, pauses at safe step boundaries, resumes after user confirmation, records cancellation, and refuses to resume `needs_review` jobs.

### Task 6: Add workflow history and controls to the native Workspace HUD

**Files:**
- Modify: `gui/overlays.py`
- Modify: `gui/window.py`
- Modify: `tools/test_workspace_task_ui.py`
- Create: `tools/test_workflow_ui.py`

**Interfaces:**
- Consumes: `plugins.workflow_assistant.list_jobs()`, `plugins.workflow_assistant.control_job(job_id, operation)`, and the existing `MainWindow._content_sig` report display signal.
- Produces: a separate **CONNECTED APP WORKFLOWS** section in the existing `WorkspaceOverlay`, showing recent job titles, status, step progress, report access, and pause/resume/cancel controls. Existing background research controls remain separate and unchanged.

- [x] **Step 1: Write failing UI contract tests**:
  - `test_workspace_has_separate_connected_workflow_section`: the overlay names the section and refreshes workflow rows independently of research jobs.
  - `test_workflow_rows_show_state_progress_and_report_control`: rows show state/current step and expose report access.
  - `test_workflow_controls_call_pause_resume_cancel_only_when_valid`: controls invoke the workflow service with the correct job ID and operation.
  - `test_workspace_research_task_controls_remain_unchanged`: existing research pause/resume/stop controls remain present.
- [x] **Step 2: Run `python tools/test_workflow_ui.py` and verify RED.** Expected: the current Workspace UI does not show connected-app workflow history or controls.
- [x] **Step 3: Implement the separate workflow section** in `WorkspaceOverlay` with a refresh timer and compact rows. Pass report display through the existing thread-safe content signal in `MainWindow`; keep worker operations off the Qt UI thread and do not alter the phone remote protocol.
- [x] **Step 4: Run `python tools/test_workflow_ui.py` and `python tools/test_workspace_task_ui.py` and verify GREEN.**
- [x] **Step 5: Commit** as `feat: show connected-app workflows in native Workspace`.

**Task 6 verification record:** Python validation `53018599548` passed on `bfc6396b369ae7525944f1cf0bebe9a0522dcfc7`, including all five native HUD workflow contract tests and the existing Workspace research-task UI suite. Windows desktop/action regression `53018599524` passed all 59 steps on the same commit. The research-task controls remain separate; workflow reports use the existing content-panel signal, and job controls dispatch away from the Qt thread.

### Task 7: Update workflow documentation and CI verification

**Files:**
- Updated: `docs/superpowers/specs/2026-12-31-gemini-led-persistent-workflows-design.md`
- Updated: `plugins/workflow_assistant.py`
- Updated: `.github/workflows/python-validation.yml`
- Updated: Gemini routing, store, confirmation, workflow and HUD tests.

**Interfaces:**
- Consumes: Tasks 1–6.
- Produces: accurate plugin instructions, repeatable CI checks and an implemented spec with evidence and honest limitations.

- [x] **Step 1: Add CI entries** for `core/confirm.py`, `core/gemini.py`, `core/workflow_store.py`, `plugins/workflow_assistant.py`, `gui/overlays.py`, `gui/window.py`, plus focused Gemini routing, confirmation, store, workflow, HUD and existing full-suite tests.
- [x] **Step 2: Update the plugin declaration and helper descriptions** to describe Gemini-only reasoning, persistent workflow history, confirmation-gated writes, pause/resume/cancel and safe restart behavior. Avoid claiming integrations that are not enabled.
- [x] **Step 3: Update the spec** with implemented status, the exact read/write policy, lifecycle and recovery behavior, test coverage, and limitations. Explicitly state that live external accounts, physical webcam inference and local deployment were not tested.
- [x] **Step 4: Run the full Python validation workflow and Windows desktop/action regression workflow.** Final pre-ledger code/spec head `0f248179eb3f3569673ed9ae3fcaacbf96d68665`: Python validation `53020295389` passed, including 56 existing tests, 4 supplemental checks, 5 Gemini routing tests, 5 HUD tests, 6 store tests, 5 confirmation tests and 22 workflow lifecycle tests, plus plugin declaration validation. Windows desktop/action regression `53020295445` passed all 59 steps.
- [x] **Step 5: Review PR #21** for scope, confirmation gating, Gemini-only routing, restart handling, cancellation races, Workspace/UI thread safety and phone remote contract. The review was a self-review: no independent code-review subagent was available. PR #21 remained open and draft, not merged.
- [x] **Step 6: Record the milestone** on `feature/jarvis-remote-hud`; this plan update is a documentation-only ledger entry. Keep the PR unmerged.

**Task 7 verification record:** The implementation/spec head `0f248179` passed the Python validation run `53020295389` and Windows regression run `53020295445`. Review follow-ups included the provider-prefixed Gemini tier bypass, confirmation acceptance/STOP race, cancellation during planning, cancellation before the HUD waiting state was saved, saved recovery notes and bounded `needs_review` retention.

**Final review:** Self-review performed (no subagent tool available). Critical paths reviewed: `core/gemini.py`, `core/confirm.py`, `core/workflow_store.py`, `plugins/workflow_assistant.py`, `gui/overlays.py`, `gui/window.py`, connector approval implementations, test/CI wiring and PR metadata. No remaining Critical or Important findings were identified. Live connected-account execution, physical webcam inference, visual inspection on the user's Windows computer, local installation and deployment remain unperformed.

## Final Verification

- [x] New focused test suites and full Python test discovery passed in the final Python validation workflow.
- [x] Gemini-only mode is exercised for both planner and summarizer; the routing tests also prove provider-prefixed tiers cannot bypass Gemini-only mode.
- [x] Confirmation tests prove only a real HUD approval runs the action, one workflow cannot withdraw another workflow's confirmation, and cancellation/expiry fail closed.
- [x] Workflow tests prove cancellation before/after approval records the real outcome, interrupted steps are not retried, and retention stays bounded.
- [x] The native Workspace shows workflow history, status/progress, report access and control actions; existing research-task controls pass regression tests.
- [x] Python validation and Windows desktop/action regression passed on the final implementation/spec head `0f248179eb3f3569673ed9ae3fcaacbf96d68665`.
- [x] Phone dashboard auth, pairing, JavaScript, API and websocket contracts remain pinned by the remote dashboard regression tests.
- [x] PR #21 remains open and draft; no merge, release, installation or deployment was performed.
- [x] No claim is made that live third-party actions, physical webcam inference or the app running on the user's own desktop succeeded.

## Execution Notes

- Execution method: native implementation in this session, using the connected GitHub tools and Superpowers TDD/verification workflow.
- The available development environment exposes GitHub repository reads/writes and CI results, not a local shell or git worktree. Therefore each isolated test-first/code commit is made directly to the existing feature branch through GitHub; branch history and PR Actions results are the verification record. Do not claim local commands ran unless CI ran them.
- The selected branch is `feature/jarvis-remote-hud`; base is `main`; draft PR #21 remains unmerged.
