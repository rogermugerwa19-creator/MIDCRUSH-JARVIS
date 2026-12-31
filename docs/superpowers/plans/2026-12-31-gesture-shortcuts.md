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
- [ ] **Step 3: Implement pure pose classification and dwell/cooldown/release debouncing.**
- [ ] **Step 4: Run targeted unittest and verify GREEN.**

### Task 2: On-device ONNX hand pipeline and camera worker

**Files:**
- Modify: core/gesture_shortcuts.py
- Modify: models/hands/NOTICE.md
- Test: tests/test_gesture_shortcuts.py

**Interfaces:**
- GestureShortcuts(on_action, on_status, ...); start(); stop().
- Uses existing core.cameras.Camera, chosen(), and in_use_by().
- Uses the two existing models/hands/*.onnx assets and OpenCV DNN.

- [ ] **Step 1: Add failing tests for anchor generation, missing model/camera failure, worker release and no duplicate dispatch.**
- [ ] **Step 2: Verify RED for each newly specified behavior.**
- [ ] **Step 3: Implement palm detection, 21-point hand estimation and a bounded background camera worker.**
- [ ] **Step 4: Verify all targeted tests GREEN.**

### Task 3: Visible desktop controls and safe action bridge

**Files:**
- Modify: gui/window.py
- Test: tests/test_gesture_shortcuts.py

**Interfaces:**
- Add a checkable Gesture Shortcuts switch and a camera status indicator to CONTROLS.
- Connect worker status/action to pyqtSignal; only Qt-thread slots may alter microphone/UI state.
- Stop the gesture worker on application shutdown and before JARVIS starts its own live camera feed.

- [ ] **Step 1: Add tests for OFF-by-default UI contract, status signaling and action guards.**
- [ ] **Step 2: Verify RED.**
- [ ] **Step 3: Implement the UI switch, camera indicator and signal-mediated mute/listen/interrupt actions.**
- [ ] **Step 4: Verify targeted and existing UI tests GREEN.**

## Final verification
- Run python -m unittest tests.test_gesture_shortcuts -v.
- Run python -m unittest discover -s tests -p "test_*.py".
- Run the repository GitHub Actions Python validation and Windows regression workflows.
- Inspect the diff for accidental changes to dashboard JavaScript, remote authentication/crypto, wake word, audio routing or video behavior.
- Report that live webcam/model inference remains unverified unless tested on a real camera in the user's Windows session.
