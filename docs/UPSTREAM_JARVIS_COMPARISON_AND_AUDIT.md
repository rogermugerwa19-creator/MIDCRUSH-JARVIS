# JARVIS Desktop AI comparison and MIDCRUSH-JARVIS audit

Audit date: 2026-12-26

Compared repository: https://github.com/asimayazmrd0987-glitch/JARVIS_Desktop_AI
Compared branch: `upgrade/screen-control-integration`

## Upstream feature inventory

The upstream README and source tree describe these capabilities:

- Electron desktop dashboard and local Python engine.
- Local Ollama chat; voice uses local Whisper/Piper components after optional setup.
- Webcam hand tracking with MediaPipe. Its documented gestures rotate/zoom the dashboard globe, swipe between dashboard panels or media tracks, and trigger voice listen/sleep.
- CPU/RAM telemetry, notes, reminders, weather, app launching, media controls and an activity view.
- Device selection, mic/speaker tests, camera controls, offline component checks and troubleshooting commands.
- Local camera processing; the README says frames are not saved.

## Feature comparison

| Capability | Upstream JARVIS Desktop AI | MIDCRUSH-JARVIS upgrade branch |
|---|---|---|
| Desktop interface / HUD | Electron dashboard and globe | PyQt desktop, orb/reactor HUD and overlays |
| Local model | Ollama | Ollama plus OpenAI-compatible local/remote provider support |
| Voice | Local Whisper/Piper setup and wake phrase | Existing JARVIS speech, wake-word, TTS and orb pipeline |
| System readings | CPU, RAM and battery telemetry | System monitoring and status panels |
| Notes and reminders | Local encrypted notes and reminder inbox | Existing memory, notes, reminders and routines |
| Weather | Open-Meteo with cache | Existing weather action/provider |
| App and media controls | Small allowlisted app/media set | Broader Windows desktop, window, keyboard, mouse and media controls |
| Browser | No comparable full browser agent described in README | Playwright/browser control plus foreground-tab selection |
| Screen understanding | Camera hand landmarks and dashboard globe | OS accessibility tree, screen reading, target matching, OCR/vision fallback and visible pointer feedback |
| Background work | Bounded chat and generation cancellation | Persistent task engine with checkpoints, quotas, retry/recovery, cancellation and reports |
| Connected apps | No comparable plugin directory described | Gmail/Google Workspace, GitHub, Jira, repository hosts, messaging and other plugin connectors |
| Repository providers | No repository hub described | GitHub, GitLab, Bitbucket, Azure DevOps, Forgejo/Gitea/Codeberg and Supabase inspection |

The two projects have different strengths. MIDCRUSH-JARVIS already covers most of the upstream's practical assistant features and goes further on PC interaction, browser automation, repository access and connected apps.

## Gesture shortcuts implemented on the feature branch

The safe microphone/speech subset is now implemented independently in `core/gesture_shortcuts.py`, using the OpenCV Zoo hand ONNX assets already stored in `models/hands/` and the shared camera manager:

- **Open palm (held steadily):** request listening / unmute.
- **Closed fist (held steadily):** mute.
- **Two-finger peace pose (held steadily):** interrupt JARVIS speech.
- Ambiguous poses are ignored; dwell, cooldown and release-to-rearm prevent accidental repeats.
- The feature is OFF by default. Enabling it explicitly starts a local camera worker and a visible CAMERA ON status; STOP and application shutdown request release.
- The worker refuses to start when another process is already using the camera. Frames remain in memory and are not saved or sent to an external model.
- The only permitted actions are listen, mute and interrupt. It cannot navigate the desktop, approve external operations, unlock the computer, or perform destructive actions. Open-palm unmute is blocked while video audio has auto-muted the microphone.

This does not yet reproduce every gesture interaction in the upstream video/project: hand-driven globe rotation, panel swipes and media-track navigation remain outside the current safe subset. The exact YouTube reference URL is not available in this development context, so matching that specific video should be considered provisional until its URL is checked.

## MIDCRUSH-JARVIS findings and fixes

### Fixed in this audit batch

0. **Gemini API-key storage was inconsistent.** The project had a DPAPI secret store, but the Gemini key was still written and read as plaintext by the settings manager, main session, Gemini client and several action modules. The settings manager now encrypts new keys, migrates legacy plaintext keys on first read when OS protection is available, decrypts only in memory, and protects keys supplied through config sync. All identified Gemini-key readers now use the central getter. Existing plaintext installations remain readable during migration.
1. **Background research fetch could inherit environment proxy settings.** The URL checker rejects loopback, private and link-local addresses, but Requests' default environment-proxy support could route a checked public URL through an ambient proxy. The fetcher now creates a dedicated session with `trust_env = False`; every redirect is still checked before it is followed. Added offline regression tests for proxy isolation and private/link-local address rejection.
2. **Jira JQL detection missed normal syntax.** The previous prefix check did not recognise forms such as `project = DEMO`, so a valid JQL query could be treated as ordinary text search. JQL field/operator detection now recognises common JQL prefixes, and an optional project filter is combined with a supplied JQL query before its ORDER BY clause. Added regression coverage.

### Remaining weakness to address next

1. **Workspace now has a bounded connected-app workflow path, but not yet a durable all-action agent.** The new `workflow_assistant` plans and executes up to six sequential reads through enabled Google Workspace, GitHub, GitLab/Bitbucket, Jira, Azure DevOps, Forgejo, Supabase, Discord and WhatsApp Personal status connectors. Its schema is independently allowlisted, rejects extra arguments and write operations, stops on failed or uncertain connector results, and summarizes the returned data in the content panel. Job state is session-scoped and is not recovered after restart. The persistent background-research engine remains separate and cannot invoke app plugins or control the desktop. Durable multi-step workflows that combine approved writes with computer actions and recoverable approval state remain future work.
2. **Full gesture navigation remains a gap.** The safe local microphone/speech shortcuts are now implemented on the feature branch. Rotating the HUD globe, swiping between panels/media, and performance measurements on modest Windows hardware remain future work.
3. **Remote write operations remain intentionally restricted.** Repository connectors are read-only. Messaging sends and other consequential operations must continue through existing approval flows.

## Safety and architecture decisions

- Do not copy upstream code without confirming its licence. Reimplement only useful ideas against MIDCRUSH-JARVIS's existing architecture.
- Keep hand tracking disabled until explicitly enabled and show when the camera is in use.
- Keep background agents away from arbitrary shell execution and unrestricted desktop control. Add any future actions through typed schemas, permission checks and explicit approvals.
- A tool call being issued is not proof that the requested application-level result occurred. Verify state after actions and report uncertainty honestly.

## Workspace integration added after the initial audit

The Workspace overlay now exposes **QUEUE RESEARCH**, **CHECK TASK** and **CANCEL TASK** controls. Queueing uses the existing persistent `researcher` agent with a bounded 15-minute default, panel delivery and `origin=workspace`. The status and cancellation helpers filter strictly to Workspace-originated tasks. Cancellation is reported as a request at the next safe round boundary; an already-dispatched request may finish. The foreground **SEND TASK TO JARVIS** path remains separate and continues to state that session acceptance is not task completion.

The Gemini-key change is covered by an offline regression test that verifies legacy migration, settings writes, cloud-sync writes and readback. The test uses a mocked protection boundary so it does not require a live account or disclose a real key.


## Gesture Shortcuts implementation — 2026-12-31

The feature branch now includes opt-in local gesture shortcuts. The hand detector is lazy-loaded only after the switch is enabled, uses the existing OpenCV Zoo ONNX models, refuses an already-busy camera, and reports camera status through Qt signals. Tests cover pure pose classification, debounce, unknown-pose rejection, camera ownership/release, UI signal wiring and the video auto-mute guard. GitHub Actions Python validation and the 59-step Windows regression workflow passed on the implementation revision. Hardware inference with a physical webcam and live visual matching against the user's YouTube reference remain outstanding.
