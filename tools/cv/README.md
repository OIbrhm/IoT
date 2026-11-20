# tools/cv

Offline computer-vision pipeline (MediaPipe Pose).

1. **Emulation (M0):** video → pose landmarks → elbow / upper-arm angles → synthetic IMU signals, so algorithms can be developed before hardware exists.
2. **Validation (M1+):** camera-derived angles as reference for IMU-derived angles, aligned by sync taps + cross-correlation.

Input videos stay **outside the repo** (git-ignored). Outputs (landmarks, angles) go to `data/`.
