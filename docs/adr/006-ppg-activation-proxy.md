# ADR-006: PPG as a muscle-activation proxy, validated against EMG

- **Status:** Proposed (draft)
- **Date:** 2026-11-17

## Context
EMG is inconvenient for end users (electrodes, skin preparation). During contraction, intramuscular pressure compresses vessels, altering the PPG's pulsatile amplitude and baseline. This makes PPG a plausible but **unproven** activation proxy, and the computer-vision reference cannot validate it.

## Decision
- Validate against a **MyoWare 2.0** EMG (RAW at 1 kHz → own envelope; ENV recorded as cross-check), used only for dataset creation, never in the product.
- Target: EMG envelope normalised to **%MVC**. Model: **ridge regression or gradient boosting** on windowed PPG (± IMU) features. Evaluation: **leave-one-session-out**.
- Protocol per session (≥ 3 sessions): MVC calibration (3 × 5 s); isometric holds at 90° with 0/25/50/75/100 % load (10 s each); 2 sets to failure.
- Placement: EMG on the biceps belly (SENIAM); PPG immediately beside it over the same head; PPG position photographed and marked for repeatability.
- **Safety:** ESP32 battery-powered with data over BLE whenever electrodes are attached (mains isolation).

## Consequences
- The model is single-subject (personal calibration). This is stated as a limitation.
- The isometric load-response curve provides motion-artefact-free evidence.

## Alternatives considered
- Literature only: weak. IMU phases as reference: cannot separate activation from motion artefact. Neural networks: too little data.
