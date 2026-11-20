# ADR-012: Orientation estimation: complementary vs Madgwick

- **Status:** Proposed (draft)
- **Date:** 2026-11-17

## Context
Each MPU6050 provides a gyroscope (accurate short-term, drifts) and an accelerometer (gravity reference, noisy during motion). There is no magnetometer, so yaw is unobservable and drifts.

## Decision
Implement a **complementary filter** from scratch; compare it against a **Madgwick** filter (library) using the camera-derived angles as reference; choose the final filter on measured error and justify it in the report.

## Consequences
- A quantitative filter comparison supports the top band of the DSP criterion ("fusion").
- Elbow-angle computation must be robust to yaw drift (e.g. using the hinge axis rather than absolute heading).

## Alternatives considered
- Madgwick only: less own work and understanding. Extended Kalman filter: more complex, little expected gain here.
