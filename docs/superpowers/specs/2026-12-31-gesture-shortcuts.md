# Optional Local Gesture Shortcuts

## Goal
Add an opt-in, on-device hand-gesture mode to MIDCRUSH JARVIS. It uses the existing OpenCV hand ONNX models and shared camera selection code; no camera frame is uploaded or saved.

## User-visible behavior
- Gesture Shortcuts are OFF after every fresh launch.
- The CONTROLS drawer has an explicit on/off switch and a live CAMERA OFF / CAMERA ON indicator with a STOP path.
- Turning it on loads the local models, checks whether another application is using the camera, and starts the selected camera.
- The camera indicator is lit only while the worker actually holds an open camera.
- Turning it off stops the worker and releases the camera.
- Recognition failure, a missing camera, a busy camera, or a missing model leaves the feature off and reports the reason. Other JARVIS features continue working.
- Frames stay in process memory and are neither sent to a model service nor written to disk.

## Gesture map
- Open palm, held steadily: request microphone listening (unmute).
- Closed fist, held steadily: mute the microphone.
- Two-finger peace pose, held steadily: interrupt current speech.
- Ambiguous or unknown poses do nothing.
- A dwell threshold, one action per hold, a release-to-rearm rule and a cooldown prevent flicker/repeated actions.
- No gesture can confirm a payment, send a message, delete or modify files, approve a desktop action, unlock the computer, or close applications.

## Engineering constraints
- Python 3.11 supported; add no runtime packages.
- Use the existing OpenCV Zoo ONNX assets in models/hands/, core.cameras.Camera, and the project's PyQt signal pattern.
- Load OpenCV and ONNX networks only when the user enables the feature.
- Camera capture and DNN inference run off the Qt thread. UI updates and actions are marshalled back with signals.
- If another process is using the webcam, refuse to start rather than competing with it.
- Stop the gesture worker on explicit STOP, application shutdown, or when JARVIS switches to its own live camera stream.
- Keep current voice wake-word, mute/video safeguards, avatar, and remote dashboard behavior unchanged.
- Preserve OpenCV Zoo attribution and Apache 2.0 license notices for the hand-model preprocessing/postprocessing implementation.
