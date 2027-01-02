# JARVIS Gesture Shortcuts Implementation Plan

> **For agentic workers:** Use the Superpowers test-driven-development workflow. Steps use checkbox syntax for tracking.

**Goal:** Add safe, optional local hand-gesture controls to the existing JARVIS desktop HUD.

**Architecture:** A small, Qt-independent core module owns ONNX hand detection, gesture classification, debounce and camera lifecycle. The MainWindow exposes an explicit switch, visible camera status and Qt-signal-mediated actions; its worker never touches widgets.

**Tech Stack:** Python 3.11, existing OpenCV DNN, NumPy already used by the app, existing ONNX model assets, PyQt6 signals, unittest.

**Spec:** docs/superpowers/specs/2026-12-31-gesture-shortcuts.md

## Global Constraints
- Add no runtime packages and do not load OpenCV/ONNX until the user enables Gesture Shortcuts.
- Use only the models already in models/hands/; no cloud vision and no saved/uploaded frames.
- Gesture Shortcuts default OFF on each new application launch.
- Camera use must be explicit, visible while active, stoppable from CONTROLS and released on shutdown.
- Gestures may only unmute, mute, or interrupt JARVIS. They cannot approve or execute consequential external actions.
- Worker threads may not read or mutate Qt widgets; use Qt signals.
- Preserve existing wake-word and video auto-mute behavior.
- Keep OpenCV Zoo/Apache 2.0 attribution.

## Review Focus
- A missing/corrupt ONNX model or missing OpenCV must fail closed and leave the rest of JARVIS usable.
- A webcam already in use by another process must not be opened.
- Camera startup/shutdown races must not leave an open device or a checked UI switch after failure.
- Noisy/ambiguous poses must never dispatch actions; held gestures must not repeat.
- A video that auto-muted the microphone must not be overridden by an open-palm gesture.

---

### Task 1: Pose classifier and debounce contract

**Files:**
- Create: core/gesture_shortcuts.py
- Test: tests/test_gesture_shortcuts.py

**Interfaces:**
- Produces classify_hand_pose(landmarks) -> str | None and GestureDebouncer.update(gesture, now=None) -> str | None.
- Maps open_palm -> listen, fist -> mute, peace -> interrupt; unknown poses are ignored.

- [x] **Step 1: Write deterministic, NumPy-free landmark fixtures and behavioral tests.**
- [x] **Step 2: Verify RED**: Python validation must fail specifically because core.gesture_shortcuts is missing.
- [x] **Step 3: Implement pure pose classification and dwell/cooldown/release debouncing.**
- [x] **Step 4: Run targeted unittest and verify GREEN** through the 56-test Python validation workflow.

### Task 2: On-device ONNX hand pipeline and camera worker

**Files:**
- Modify: core/gesture_shortcuts.py
- Modify: models/hands/NOTICE.md
- Test: tests/test_gesture_shortcuts.py

**Interfaces:**
- GestureShortcuts(on_action, on_status, ...); start(); stop().
- Uses existing core.cameras.Camera, chosen(), and in_use_by().
- Uses the two existing models/hands/*.onnx assets and OpenCV DNN.

- [x] **Step 1: Add tests for palm anchors, busy-camera refusal, worker release, and debounce/release-to-rearm.**
- [x] **Step 2: Verify RED** for the missing core module, wrong thumb joint (closed-fist test), missing stop-completion result (camera-stop test), and the busy-camera model-load ordering test. The original busy-camera refusal/release integration tests were added after the worker existed; the strengthened model-load ordering assertion was run RED before the final reorder.
- [x] **Step 3: Implement palm detection, 21-point hand estimation and a bounded background camera worker.**
- [x] **Step 4: Verify all targeted tests GREEN** in the full Python suite.

### Task 3: Visible desktop controls and safe action bridge

**Files:**
- Modify: gui/window.py
- Test: tests/test_gesture_shortcuts.py

**Interfaces:**
- Add a checkable Gesture Shortcuts switch and a camera status indicator to CONTROLS.
- Connect worker status/action to pyqtSignal; only Qt-thread slots may alter microphone/UI state.
- Stop the gesture worker on application shutdown and before JARVIS starts its own live camera feed.

- [x] **Step 1: Add tests for the OFF-by-default UI contract, Qt status/action signaling and video auto-mute guard.**
- [x] **Step 2: Verify RED** on the pre-change MainWindow in temporary PR #23; missing switch and signal bridge assertions failed.
- [x] **Step 3: Implement the UI switch, camera indicator and signal-mediated mute/listen/interrupt actions.**
- [x] **Step 4: Verify targeted and existing UI tests GREEN** through the full Python validation workflow.

## Final verification
- Run python -m unittest tests.test_gesture_shortcuts -v.
- Run python -m unittest discover -s tests -p "test_*.py".
- Run the repository GitHub Actions Python validation and Windows regression workflows.
- Inspect the diff for accidental changes to dashboard JavaScript, remote authentication/crypto, wake word, audio routing or video behavior.
- Report that live webcam/model inference remains unverified unless tested on a real camera in the user's Windows session.


## Verification record — 2026-12-31
- The core feature's RED checkpoint failed because core.gesture_shortcuts was absent; the corrected NumPy-free fixtures then exposed the missing safe_gesture_action guard.
- The UI RED checkpoint ran against the pre-change MainWindow and failed on the missing CONTROLS switch, camera state label and Qt signal bridge. The follow-up thumb-landmark checkpoint failed the closed-fist test with the old joint index; the stop-completion checkpoint failed because stop() returned no completion result; and the strengthened busy-camera test failed because ONNX tracker construction preceded the ownership check. Temporary validation PRs #22, #23 and #24 were closed without merging.
- Python validation on the final code passed: 56 unit tests, changed-module compilation, browser diagnostics and plugin declaration validation.
- Final Python workflow on commit 7f80369b7281beed472d566c80f6380dc2459cee passed: 56 tests, 4 supplemental checks, 17 plugin declarations and changed-module compilation.
- Final Windows desktop/action regression workflow on the same commit passed all 59 steps.
- Tests cover local pose classification, correct MediaPipe thumb indices, unknown/ambiguous pose rejection, dwell/cooldown/release, busy-camera refusal, confirmed camera release on STOP, the UI switch, Qt signal wiring, and video auto-mute guard.
- No OpenCV/NumPy import or model loading happens until the user enables Gesture Shortcuts. Camera frames remain local and are not saved or sent.
- A real webcam/model-inference session and a live visual test of the running desktop application remain outstanding; CI cannot prove hardware operation.
- The exact YouTube reference URL is not available in this development context, so visual matching to that particular video remains provisional until the URL can be checked.
