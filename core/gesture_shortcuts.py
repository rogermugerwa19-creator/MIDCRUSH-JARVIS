"""Opt-in, local-only hand gesture shortcuts for the JARVIS desktop HUD.

The detector follows the OpenCV Zoo MediaPipe palm/hand ONNX pipeline. Frames
stay in memory; this module does not encode, save, transmit or log them.
"""
from __future__ import annotations

import math
import threading
import time
from pathlib import Path
from typing import Callable

_ACTIONS = {
    "open_palm": "listen",
    "fist": "mute",
    "peace": "interrupt",
}


def safe_gesture_action(action: str, video_auto_muted: bool = False) -> str | None:
    """Allow only the three local actions; never unmute over video audio."""
    if action not in _ACTIONS.values():
        return None
    if action == "listen" and video_auto_muted:
        return None
    return action


def generate_palm_anchors() -> tuple[tuple[float, float], ...]:
    """Generate the 2016 anchors used by the bundled 192x192 palm model."""
    anchors: list[tuple[float, float]] = []
    for grid, repeats in ((24, 2), (12, 6)):
        for y in range(grid):
            for x in range(grid):
                center = ((x + 0.5) / grid, (y + 0.5) / grid)
                anchors.extend([center] * repeats)
    return tuple(anchors)


def classify_hand_pose(landmarks) -> str | None:
    """Classify one 21-point hand as open_palm, fist, peace, or None.

    Landmark input is the MediaPipe screen array (21 rows of x/y/z values).
    Distances are measured from the wrist to each finger's tip and joint so the
    decision is scale independent. An unknown/ambiguous pose never acts.
    """
    try:
        rows = list(landmarks)
        if len(rows) != 21:
            return None
        xy = []
        for row in rows:
            values = list(row)
            if len(values) < 2:
                return None
            x, y = float(values[0]), float(values[1])
            if not (math.isfinite(x) and math.isfinite(y)):
                return None
            xy.append((x, y))
    except (TypeError, ValueError, OverflowError):
        return None

    wrist = xy[0]
    # Each pair is (joint, fingertip), in MediaPipe's 21-point order. Thumb IP/tip are 3/4.
    pairs = ((3, 4), (6, 8), (10, 12), (14, 16), (18, 20))
    extended = []
    for joint, tip in pairs:
        jx, jy = xy[joint]
        tx, ty = xy[tip]
        joint_distance = math.hypot(jx - wrist[0], jy - wrist[1])
        tip_distance = math.hypot(tx - wrist[0], ty - wrist[1])
        extended.append(tip_distance > max(1.0, joint_distance * 1.10))

    thumb, index, middle, ring, pinky = extended
    if all(extended):
        return "open_palm"
    if not any(extended):
        return "fist"
    if index and middle and not ring and not pinky:
        return "peace"
    return None


class GestureDebouncer:
    """Require a stable hold, one action per hold, release, and a cooldown."""

    def __init__(self, dwell_seconds: float = 0.75,
                 cooldown_seconds: float = 1.0,
                 clock: Callable[[], float] = time.monotonic):
        self.dwell_seconds = max(0.0, float(dwell_seconds))
        self.cooldown_seconds = max(0.0, float(cooldown_seconds))
        self._clock = clock
        self._candidate: str | None = None
        self._since: float | None = None
        self._latched = False
        self._last_fired = float("-inf")

    def update(self, gesture: str | None, now: float | None = None) -> str | None:
        stamp = self._clock() if now is None else float(now)
        if gesture not in _ACTIONS:
            self._candidate = None
            self._since = None
            self._latched = False
            return None

        if gesture != self._candidate:
            self._candidate = gesture
            self._since = stamp
            self._latched = False
            return None

        if self._latched or self._since is None:
            return None
        if stamp - self._since < self.dwell_seconds:
            return None
        if stamp - self._last_fired < self.cooldown_seconds:
            return None

        self._latched = True
        self._last_fired = stamp
        return _ACTIONS[gesture]


class _PalmDetector:
    """OpenCV DNN wrapper for the bundled MediaPipe palm ONNX model."""

    def __init__(self, model_path: Path, cv2, np):
        self.cv2 = cv2
        self.np = np
        self.net = cv2.dnn.readNet(str(model_path))
        self.anchors = np.asarray(generate_palm_anchors(), dtype=np.float32)
        self.input_size = 192
        self.score_threshold = 0.55
        self.nms_threshold = 0.30

    def infer(self, image):
        cv2, np = self.cv2, self.np
        height, width = image.shape[:2]
        ratio = min(self.input_size / height, self.input_size / width)
        resized_h = max(1, int(height * ratio))
        resized_w = max(1, int(width * ratio))
        resized = cv2.resize(image, (resized_w, resized_h),
                             interpolation=cv2.INTER_AREA)
        pad_x = (self.input_size - resized_w) // 2
        pad_y = (self.input_size - resized_h) // 2
        canvas = np.zeros((self.input_size, self.input_size, 3), dtype=np.uint8)
        canvas[pad_y:pad_y + resized_h, pad_x:pad_x + resized_w] = resized
        rgb = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        self.net.setInput(rgb[np.newaxis, ...])
        outputs = self.net.forward(self.net.getUnconnectedOutLayersNames())
        if not isinstance(outputs, (tuple, list)) or len(outputs) < 2:
            return []
        box_delta = np.asarray(outputs[0])[0, :, :4]
        landmark_delta = np.asarray(outputs[0])[0, :, 4:]
        scores = np.asarray(outputs[1])[0, :, 0].astype(np.float64)
        scores = 1.0 / (1.0 + np.exp(-np.clip(scores, -60.0, 60.0)))
        count = min(len(scores), len(self.anchors), len(box_delta), len(landmark_delta))
        if count == 0:
            return []

        anchors = self.anchors[:count]
        box_delta = box_delta[:count]
        landmark_delta = landmark_delta[:count]
        scores = scores[:count]
        scale = float(max(width, height))
        center_delta = box_delta[:, :2] / self.input_size
        size_delta = box_delta[:, 2:] / self.input_size
        top_left = (center_delta - size_delta / 2.0 + anchors) * scale
        bottom_right = (center_delta + size_delta / 2.0 + anchors) * scale
        boxes = np.concatenate((top_left, bottom_right), axis=1)
        boxes -= np.asarray([pad_x / ratio, pad_y / ratio,
                             pad_x / ratio, pad_y / ratio], dtype=np.float32)

        widths = np.maximum(0.0, boxes[:, 2] - boxes[:, 0])
        heights = np.maximum(0.0, boxes[:, 3] - boxes[:, 1])
        rects = np.column_stack((boxes[:, 0], boxes[:, 1], widths, heights))
        indices = cv2.dnn.NMSBoxes(
            rects.tolist(), scores.tolist(), self.score_threshold,
            self.nms_threshold, 1.0, 8,
        )
        if indices is None or len(indices) == 0:
            return []
        chosen = np.asarray(indices).reshape(-1).astype(int)
        found = []
        for index in chosen:
            if index < 0 or index >= count:
                continue
            palm_landmarks = (
                landmark_delta[index].reshape(7, 2) / self.input_size
                + anchors[index]
            ) * scale
            palm_landmarks -= np.asarray([pad_x / ratio, pad_y / ratio])
            found.append(np.r_[boxes[index], palm_landmarks.reshape(-1), scores[index]])
        return found


class _HandPoseEstimator:
    """OpenCV DNN wrapper for the bundled 21-point hand-pose ONNX model."""

    def __init__(self, model_path: Path, cv2, np):
        self.cv2 = cv2
        self.np = np
        self.net = cv2.dnn.readNet(str(model_path))
        self.input_size = np.asarray([224.0, 224.0], dtype=np.float32)
        self.conf_threshold = 0.80

    def _crop_and_pad(self, image, box, for_rotation: bool = False):
        cv2, np = self.cv2, self.np
        bbox = np.asarray(box, dtype=np.float32).copy()
        extent = bbox[1] - bbox[0]
        if for_rotation:
            shift = np.asarray([0.0, 0.0])
            enlarge = 4.0
        else:
            shift = np.asarray([0.0, -0.4])
            enlarge = 3.0
        bbox += shift * extent
        center = np.sum(bbox, axis=0) / 2.0
        half = (bbox[1] - bbox[0]) * enlarge / 2.0
        bbox = np.asarray([center - half, center + half]).astype(np.int32)
        bbox[:, 0] = np.clip(bbox[:, 0], 0, image.shape[1])
        bbox[:, 1] = np.clip(bbox[:, 1], 0, image.shape[0])
        crop = image[bbox[0, 1]:bbox[1, 1], bbox[0, 0]:bbox[1, 0], :]
        if crop.size == 0:
            raise ValueError("palm crop is empty")
        if for_rotation:
            side = int(np.linalg.norm(crop.shape[:2]))
        else:
            side = int(max(crop.shape[:2]))
        pad_h, pad_w = side - crop.shape[0], side - crop.shape[1]
        left, top = pad_w // 2, pad_h // 2
        right, bottom = pad_w - left, pad_h - top
        crop = cv2.copyMakeBorder(crop, top, bottom, left, right,
                                  cv2.BORDER_CONSTANT, None, (0, 0, 0))
        bias = bbox[0] - np.asarray([left, top])
        return crop, bbox, bias

    def _preprocess(self, image, palm):
        cv2, np = self.cv2, self.np
        pad_bias = np.asarray([0, 0], dtype=np.int32)
        palm_bbox = np.asarray(palm[0:4], dtype=np.float32).reshape(2, 2)
        crop, palm_bbox, bias = self._crop_and_pad(image, palm_bbox, True)
        crop = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
        pad_bias += bias
        palm_bbox -= pad_bias
        palm_landmarks = np.asarray(palm[4:18], dtype=np.float32).reshape(7, 2) - pad_bias

        p1 = palm_landmarks[0]
        p2 = palm_landmarks[2]
        radians = np.pi / 2.0 - np.arctan2(-(p2[1] - p1[1]), p2[0] - p1[0])
        radians -= 2.0 * np.pi * np.floor((radians + np.pi) / (2.0 * np.pi))
        angle = float(np.rad2deg(radians))
        center = np.sum(palm_bbox, axis=0) / 2.0
        rotation = cv2.getRotationMatrix2D(tuple(center), angle, 1.0)
        rotated = cv2.warpAffine(crop, rotation, (crop.shape[1], crop.shape[0]))
        homogeneous = np.c_[palm_landmarks, np.ones(len(palm_landmarks))]
        rotated_landmarks = np.asarray([
            np.dot(homogeneous, rotation[0]),
            np.dot(homogeneous, rotation[1]),
        ])
        rotated_box = np.asarray([
            np.amin(rotated_landmarks, axis=1),
            np.amax(rotated_landmarks, axis=1),
        ])
        hand_crop, rotated_box, _ = self._crop_and_pad(rotated, rotated_box)
        blob = cv2.resize(hand_crop, (224, 224),
                          interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
        return blob[np.newaxis, ...], rotated_box, angle, rotation, pad_bias

    def infer(self, image, palm):
        cv2, np = self.cv2, self.np
        input_blob, rotated_box, angle, rotation, pad_bias = self._preprocess(image, palm)
        self.net.setInput(input_blob)
        outputs = self.net.forward(self.net.getUnconnectedOutLayersNames())
        if len(outputs) < 4:
            return None
        landmarks, confidence, handedness, world = outputs[:4]
        confidence = float(np.asarray(confidence).reshape(-1)[0])
        if confidence < self.conf_threshold:
            return None

        points = np.asarray(landmarks)[0].reshape(-1, 3).astype(np.float32)
        world_points = np.asarray(world)[0].reshape(-1, 3).astype(np.float32)
        scale = (rotated_box[1] - rotated_box[0]) / self.input_size
        points[:, :2] = (points[:, :2] - self.input_size / 2.0) * max(scale)
        points[:, 2] *= max(scale)
        inverse_angle = cv2.getRotationMatrix2D((0, 0), angle, 1.0)
        rotated_xy = np.dot(points[:, :2], inverse_angle[:, :2])
        rotated_points = np.c_[rotated_xy, points[:, 2]]
        world_xy = np.dot(world_points[:, :2], inverse_angle[:, :2])
        world_points = np.c_[world_xy, world_points[:, 2]]

        rotation_component = np.asarray([
            [rotation[0][0], rotation[1][0]],
            [rotation[0][1], rotation[1][1]],
        ])
        translation = np.asarray([rotation[0][2], rotation[1][2]])
        inverted_translation = -np.dot(rotation_component, translation)
        inverse_rotation = np.c_[rotation_component, inverted_translation]
        center = np.append(np.sum(rotated_box, axis=0) / 2.0, 1.0)
        original_center = np.asarray([
            np.dot(center, inverse_rotation[0]),
            np.dot(center, inverse_rotation[1]),
        ])
        points[:, :2] = rotated_points[:, :2] + original_center + pad_bias
        box = np.asarray([
            np.amin(points[:, :2], axis=0),
            np.amax(points[:, :2], axis=0),
        ])
        extent = box[1] - box[0]
        box += np.asarray([0.0, -0.1]) * extent
        center = np.sum(box, axis=0) / 2.0
        half = (box[1] - box[0]) * 1.65 / 2.0
        box = np.asarray([center - half, center + half])

        handedness_value = float(np.asarray(handedness).reshape(-1)[0])
        return np.r_[box.reshape(-1), points.reshape(-1),
                     world_points.reshape(-1), handedness_value, confidence]


class _HandTracker:
    def __init__(self, models_dir: Path):
        import cv2
        import numpy as np

        palm_path = models_dir / "palm_detection_mediapipe_2023feb.onnx"
        pose_path = models_dir / "handpose_estimation_mediapipe_2023feb.onnx"
        if not palm_path.is_file() or not pose_path.is_file():
            raise FileNotFoundError("the bundled hand ONNX models are missing")
        self.palm = _PalmDetector(palm_path, cv2, np)
        self.pose = _HandPoseEstimator(pose_path, cv2, np)

    def process(self, frame) -> str | None:
        palms = self.palm.infer(frame)
        for palm in palms[:2]:
            try:
                result = self.pose.infer(frame, palm)
                if result is not None:
                    pose = classify_hand_pose(result[4:67].reshape(21, 3))
                    if pose:
                        return pose
            except (ValueError, IndexError):
                continue
        return None


class GestureShortcuts:
    """Owns the optional camera worker and its stop/release lifecycle."""

    def __init__(self, on_action: Callable[[str], None],
                 on_status: Callable[[str, bool, bool], None],
                 models_dir: Path | None = None,
                 tracker_factory: Callable[[Path], object] | None = None,
                 camera_factory: Callable[[], object] | None = None):
        self._on_action = on_action
        self._on_status = on_status
        self._models_dir = Path(models_dir) if models_dir else (
            Path(__file__).resolve().parents[1] / "models" / "hands"
        )
        self._tracker_factory = tracker_factory or _HandTracker
        self._camera_factory = camera_factory
        self._stop = threading.Event()
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._camera_active = False

    def _status(self, message: str, running: bool, camera_on: bool) -> None:
        try:
            self._on_status(str(message), bool(running), bool(camera_on))
        except Exception:
            pass

    def start(self) -> bool:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._stop.clear()
            self._status("LOADING LOCAL HAND MODELS…", True, False)
            self._thread = threading.Thread(
                target=self._run, daemon=True, name="jarvis-gesture-shortcuts"
            )
            self._thread.start()
            return True

    def stop(self, wait: float = 0.0) -> bool:
        """Request shutdown and report whether the camera worker has exited."""
        self._stop.set()
        with self._lock:
            thread = self._thread
            camera_active = self._camera_active
        self._status("STOPPING GESTURE SHORTCUTS…", False, camera_active)
        if thread is None:
            return True
        if wait > 0 and thread is not threading.current_thread():
            thread.join(max(0.0, float(wait)))
        return not thread.is_alive()

    def _make_camera(self):
        if self._camera_factory is not None:
            return self._camera_factory()
        from core.cameras import Camera, chosen
        return Camera(chosen(), fast=True, want=(640, 480, 30))

    def _run(self) -> None:
        camera = None
        failure_message = ""
        try:
            if self._stop.is_set():
                return

            # Check camera ownership before loading either ONNX network. A busy
            # webcam should fail quickly without the model-load cost.
            from core.cameras import in_use_by
            holder = in_use_by()
            if holder:
                raise RuntimeError(f"camera is already being used by {holder}")
            if self._stop.is_set():
                return

            tracker = self._tracker_factory(self._models_dir)
            if self._stop.is_set():
                return

            camera = self._make_camera()
            if not camera.open():
                raise RuntimeError("no working camera was found")
            with self._lock:
                self._camera_active = True
            if self._stop.is_set():
                self._status("STOPPING GESTURE SHORTCUTS…", False, True)
                return

            self._status("CAMERA ON · LOCAL PROCESSING ONLY", True, True)
            debounce = GestureDebouncer()
            next_inference = 0.0
            while not self._stop.wait(0.01):
                frame = camera.read()
                if frame is None:
                    continue
                now = time.monotonic()
                if now < next_inference:
                    continue
                next_inference = now + 0.10
                pose = tracker.process(frame)
                action = debounce.update(pose, now=now)
                if action:
                    try:
                        self._on_action(action)
                    except Exception:
                        pass
        except Exception as exc:
            failure_message = f"GESTURES UNAVAILABLE · {type(exc).__name__}: {str(exc)[:110]}"
            self._status(failure_message, False, False)
        finally:
            if camera is not None:
                try:
                    camera.release()
                except Exception:
                    pass
            with self._lock:
                self._camera_active = False
            self._status(
                failure_message or "CAMERA OFF · GESTURE SHORTCUTS STOPPED",
                False, False,
            )
