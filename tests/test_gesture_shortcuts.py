"""Behavior tests for the opt-in local hand-gesture shortcuts."""
import unittest

from core.gesture_shortcuts import GestureDebouncer, classify_hand_pose, generate_palm_anchors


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

    # Thumb uses the reference pair (5, 4) with a sideways extension.
    points[2] = [30, 12, 0]
    points[5] = [55, 22, 0]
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
