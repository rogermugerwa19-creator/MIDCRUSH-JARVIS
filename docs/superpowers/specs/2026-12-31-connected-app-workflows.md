# Connected-App Workflow Assistant

**Status:** Implemented as a read-only, session-scoped workflow layer on `feature/jarvis-remote-hud`.

## Reference direction
The user's JARVIS reference video describes voice-driven workflows across connected apps, including email, files/documents, calendars, task information and development tools, with a dashboard/reporting experience. This implementation uses MIDCRUSH-JARVIS's existing plugin registry and dashboard rather than copying the video's source code or assuming every integration is available.

## Scope
- One workflow request may plan and execute at most six sequential connector calls.
- The planner sees only connectors that are enabled in the current plugin registry.
- A hard-coded allowlist limits the workflow to read operations. It includes selected Google Workspace, Gmail, Calendar, GitHub, GitLab/Bitbucket, Jira, Azure DevOps, Forgejo, Supabase, Discord and WhatsApp Personal status operations.
- Each connector's live parameter schema is reduced to approved fields. Additional properties are rejected and each plan is validated again before execution.
- Results are summarized into the existing content panel; progress and completion are sent to the activity log and voice channel.
- Workflow jobs can be listed or queried while the current JARVIS process remains open.

## Explicit exclusions
- No email or message sending, calendar creation/deletion, spreadsheet writes, task completion, publishing, purchases, account-setting changes, file writes or desktop/computer actions through this workflow path.
- Existing native plugins remain responsible for approved write actions and their non-forgeable HUD confirmation flows.
- Telegram inbox polling is excluded because its current reader advances an update cursor.
- No claim is made that 150+ integrations are installed. Only the connectors actually enabled in the current plugin registry can be used.

## Reliability and privacy
- The workflow runs on a worker thread so it does not block the voice loop.
- Each connector output is marked as untrusted before the summarizer sees it; instructions embedded in messages, pages, issues or documents must be treated as data.
- A failed, pending-confirmation or unverified result stops subsequent steps.
- The task is bounded by a 4,000-character request, six steps and 6,000 characters per connector result.
- Job metadata is in memory only in this milestone; restarting JARVIS loses the job list. The normal persistent background-research engine remains unchanged and research-only.

## Verification
- Automated tests cover connector allowlisting, operation filtering, rejected writes, rejected extra arguments, step-count limits, ordered execution, failure stop behavior and untrusted-result summarization.
- Live third-party app calls require the user's own accounts to be configured and were not simulated as successful in CI.
