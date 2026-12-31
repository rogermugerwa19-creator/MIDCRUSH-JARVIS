# Hand models (core/gesture_shortcuts.py)

Both ONNX models are from the OpenCV Model Zoo (https://github.com/opencv/opencv_zoo),
converted there from Google's MediaPipe Hands, and run through OpenCV DNN on this
computer only. Camera frames are processed in memory; the gesture worker does not
save or transmit them. The model files are distributed under Apache License 2.0
(see LICENSE-Apache-2.0.txt).

The palm and hand-pose preprocessing/postprocessing in core/gesture_shortcuts.py
is an independent integration following the OpenCV Zoo reference implementations
mp_palmdet.py and mp_handpose.py, under Apache License 2.0. The repository keeps
the upstream license and model notices in this directory.

- palm_detection_mediapipe_2023feb.onnx — MediaPipe palm detector, 192x192.
  sha256 78ff51c38496b7fc8b8ebdb6cc8c1abb02fa6c38427c6848254cdaba57fcce7c
- handpose_estimation_mediapipe_2023feb.onnx — MediaPipe hand landmarks (21 points,
  handedness), 224x224.
  sha256 db0898ae717b76b075d9bf563af315b29562e11f8df5027a1ef07b02bef6d81c
