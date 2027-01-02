"""Behavior tests for the opt-in local hand-gesture shortcuts."""
import ast
import sys
import threading
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch
from pathlib import Path

from core.gesture_shortcuts import (
    GestureDebouncer, GestureShortcuts, classify_hand_pose, generate_palm_anchors,
    safe_gesture_action,
)

ROOT = Path(__file__).resolve().parents[1]


def main_window_class():
    tree = ast.parse((ROOT / "gui/window.py").read_text(encoding="utf-8"))
    return next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "MainWindow")


def method_source(cls, name):
    method = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == name)
    return ast.unparse(method)


def hand_landmarks(extended):
    """Small deterministic 21-point fixture in the same layout as MediaPipe."""
    points = [[0.0, 0.0, 0.0] for _ in range(21)]
    points[0] = [0, 0, 0]  # wrist

    # (base, PIP/base used by the reference classifier, tip)
    fingers = ((5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20))
    for is_open, (base, joint, tip) in zip(extended[1:], fingers):
        points[base] = [20, 35, 0]
        points[joint] = [20, 70, 0]
        points[tip] = [20, 150 if is_open else 70, 0]

    # MediaPipe thumb joints are 2 (MCP), 3 (IP) and 4 (tip).
    points[2] = [30, 12, 0]
    points[3] = [55, 22, 0]
    points[4] = [120 if extended[0] else 55, 12, 0]
    return points


class GesturePoseTests(unittest.TestCase):
    def test_palm_anchor_grid_matches_the_two_model_strides(self):
        anchors = generate_palm_anchors()
        self.assertEqual(len(anchors), 2016)
        self.assertEqual(anchors[0], (1 / 48, 1 / 48))
        self.assertEqual(anchors[1], (1 / 48, 1 / 48))
        self.assertEqual(anchors[1152], (1 / 24, 1 / 24))

    def test_open_palm_is_recognised(self):
        self.assertEqual(classify_hand_pose(hand_landmarks((1, 1, 1, 1, 1))), "open_palm")

    def test_closed_fist_is_recognised(self):
        self.assertEqual(classify_hand_pose(hand_landmarks((0, 0, 0, 0, 0))), "fist")

    def test_two_finger_peace_pose_is_recognised(self):
        self.assertEqual(classify_hand_pose(hand_landmarks((0, 1, 1, 0, 0))), "peace")

    def test_ambiguous_pose_is_ignored(self):
        self.assertIsNone(classify_hand_pose(hand_landmarks((1, 1, 0, 1, 0))))

    def test_invalid_landmark_shape_is_ignored(self):
        self.assertIsNone(classify_hand_pose([[0, 0], [1, 1]]))


class GestureActionSafetyTests(unittest.TestCase):
    def test_open_palm_cannot_override_video_auto_mute(self):
        self.assertIsNone(safe_gesture_action("listen", video_auto_muted=True))
        self.assertEqual(safe_gesture_action("listen", video_auto_muted=False), "listen")

    def test_unknown_actions_are_never_forwarded(self):
        self.assertIsNone(safe_gesture_action("open_app", video_auto_muted=False))

    def test_controls_drawer_has_explicit_camera_switch_and_status(self):
        source = method_source(main_window_class(), "_build_controls_drawer")
        self.assertIn("GESTURE SHORTCUTS: OFF", source)
        self.assertIn("self._gesture_btn.setCheckable(True)", source)
        self.assertIn("self._gesture_btn.toggled.connect(self._toggle_gesture_shortcuts)", source)
        self.assertIn("CAMERA OFF · LOCAL PROCESSING ONLY", source)

    def test_worker_updates_and_actions_use_qt_signals(self):
        cls = main_window_class()
        init = method_source(cls, "__init__")
        self.assertIn("_gesture_action_sig.connect(self._apply_gesture_action)", init)
        self.assertIn("_gesture_status_sig.connect(self._on_gesture_status)", init)

    def test_gesture_action_handler_keeps_video_mic_guard(self):
        source = method_source(main_window_class(), "_apply_gesture_action")
        self.assertIn("self._video_auto_muted", source)
        self.assertIn("self._set_muted(False", source)
        self.assertIn("self._set_muted(True", source)
        self.assertIn("self._do_interrupt()", source)



class GestureWorkerTests(unittest.TestCase):
    def test_busy_camera_fails_closed_before_opening_a_capture_device(self):
        camera_opened = []
        tracker_loaded = []
        completed = threading.Event()
        statuses = []

        camera_module = types.ModuleType("core.cameras")
        camera_module.in_use_by = lambda: "AnotherCameraApp"

        def status(message, running, camera_on):
            statuses.append((message, running, camera_on))
            if not running:
                completed.set()

        service = GestureShortcuts(
            on_action=lambda _action: None,
            on_status=status,
            tracker_factory=lambda _path: tracker_loaded.append(True),
            camera_factory=lambda: camera_opened.append(True),
        )
        with patch.dict(sys.modules, {"core.cameras": camera_module}):
            self.assertTrue(service.start())
            self.assertTrue(completed.wait(3.0))
            service.stop()

        self.assertEqual(camera_opened, [])
        self.assertEqual(tracker_loaded, [])
        self.assertTrue(any("already being used" in message for message, _, _ in statuses))

    def test_stopping_worker_releases_its_camera(self):
        camera_released = threading.Event()
        camera_started = threading.Event()
        camera_module = types.ModuleType("core.cameras")
        camera_module.in_use_by = lambda: ""

        class FakeCamera:
            def open(self):
                return True

            def read(self):
                time.sleep(0.01)
                return None

            def release(self):
                camera_released.set()

        def status(_message, _running, camera_on):
            if camera_on:
                camera_started.set()

        service = GestureShortcuts(
            on_action=lambda _action: None,
            on_status=status,
            tracker_factory=lambda _path: object(),
            camera_factory=FakeCamera,
        )
        with patch.dict(sys.modules, {"core.cameras": camera_module}):
            self.assertTrue(service.start())
            self.assertTrue(camera_started.wait(3.0))
            self.assertTrue(service.stop(wait=3.0))
            self.assertTrue(camera_released.wait(0.1))


class GestureDebouncerTests(unittest.TestCase):
    def test_gesture_fires_only_after_dwell_and_only_once_until_release(self):
        debounce = GestureDebouncer(dwell_seconds=0.5, cooldown_seconds=1.0)
        self.assertIsNone(debounce.update("open_palm", now=0.0))
        self.assertIsNone(debounce.update("open_palm", now=0.49))
        self.assertEqual(debounce.update("open_palm", now=0.5), "listen")
        self.assertIsNone(debounce.update("open_palm", now=0.8))
        self.assertIsNone(debounce.update(None, now=0.9))

    def test_release_rearms_but_cooldown_still_applies(self):
        debounce = GestureDebouncer(dwell_seconds=0.5, cooldown_seconds=1.0)
        debounce.update("fist", now=0.0)
        self.assertEqual(debounce.update("fist", now=0.5), "mute")
        debounce.update(None, now=0.6)
        self.assertIsNone(debounce.update("peace", now=0.7))
        self.assertIsNone(debounce.update("peace", now=1.1))
        self.assertEqual(debounce.update("peace", now=1.51), "interrupt")

    def test_unknown_pose_never_dispatches_an_action(self):
        debounce = GestureDebouncer(dwell_seconds=0.1, cooldown_seconds=0.0)
        self.assertIsNone(debounce.update("thumbs_up", now=0.0))
        self.assertIsNone(debounce.update("thumbs_up", now=1.0))


if __name__ == "__main__":
    unittest.main()
