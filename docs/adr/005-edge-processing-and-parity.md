# ADR-005: All real-time decisions at the edge; Python reference + parity tests

- **Status:** Proposed (draft)
- **Date:** 2026-11-17

## Context
Haptic cues must work regardless of the phone/laptop link. The activation model is classical (ridge regression / small trees), so inference is cheap enough for the ESP32.

## Decision
- The **master ESP32** runs all real-time logic: arm-local faults (#1–#4), inter-arm asymmetry (#5) using follower data via ESP-NOW, and the fusion fault (#6) with the activation model exported to C. It commands the follower's motor over ESP-NOW.
- The **gateway** only stores, serves the API/dashboards, and trains models offline.
- Every algorithm exists twice: a **Python reference** (`analysis/`) and the **C port** (`firmware/components/algorithms/`). **Parity tests** run both on the same recorded session and require agreement within a stated tolerance (float32 vs float64). The C algorithms are built for the host (ESP-IDF linux target) so parity tests run in CI.

## Consequences
- Graceful degradation: cues continue if BLE drops.
- Model choice is constrained to exportable models (no neural networks for now).
- Parity results become a correctness figure in the report.

## Alternatives considered
- Edge/fog split (PPG model on the gateway): adds a dependency on the link with no benefit, as the activation estimate's latency is dominated by its 2–4 s window anyway.
