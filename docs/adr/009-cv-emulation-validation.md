# ADR-009: Offline CV for emulation, then validation

- **Status:** Proposed (draft)
- **Date:** 2026-11-17

## Context
Hardware arrives after development must begin. The rubric rewards "use of software components in the design stage to predict and emulate the outcome". IMU-derived angles need an independent reference. The final product must not depend on a camera.

## Decision
- **Offline** Python pipeline using **MediaPipe Pose Landmarker**.
- **Phase 1, emulation:** video → landmarks → elbow and upper-arm angles → **synthetic gyro signals**, used to develop algorithms before hardware exists.
- **Phase 2, validation:** camera angles as a reference for IMU angles. Single camera: side-on for one arm; front-on using 3D world landmarks for two arms (depth limitation stated).
- **Synchronisation:** sync tap at the start and end of every recording, giving a coarse offset plus drift, refined by cross-correlation of angle signals.
- **Accuracy check:** 180° (straight arm) and 90° (door-frame corner) holds, 5 s each, plus published MediaPipe error figures.

## Consequences
- The report gets a "predicted vs measured" section.
- One camera limits simultaneous two-arm accuracy.

## Alternatives considered
- Real-time CV: unnecessary engineering for a temporary tool.
- RTMPose / YOLO-pose: more accurate, heavier setup. Revisit only if MediaPipe's measured error is too large.
- Multi-camera triangulation: only one camera available.
