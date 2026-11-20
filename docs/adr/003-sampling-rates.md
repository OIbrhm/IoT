# ADR-003: Sampling rates and timestamping

- **Status:** Proposed (draft)
- **Date:** 2026-11-17

## Context
Human movement keeps almost all its energy below ~10–15 Hz (plus deliberately sharp sync taps). PPG pulse content is 1–3.5 Hz with harmonics to ~10–15 Hz, but pulse-timing features need finer time resolution than 10 ms. Content above the Nyquist frequency aliases into the band of interest unless filtered *before* sampling. The MAX30102 runs on its own oscillator, so its nominal rate does not match the ESP32's clock exactly.

## Decision
- **IMU:** 100 Hz, with the MPU6050's digital low-pass filter (DLPF) at ~44 Hz as anti-aliasing.
- **PPG:** 400 samples/s with on-chip 2× averaging → **200 Hz** output, red + IR channels.
- **EMG (validation only):** MyoWare RAW at 1 kHz + ENV at 200 Hz, on an ADC1 pin.
- **Every sample is timestamped on the ESP32 clock.** Streams are aligned by resampling in analysis, never by assuming nominal rates match.

## Consequences
- ~7–9 kB/s BLE payload (see ADR-004).
- Resampling and clock-domain handling are part of the analysis pipeline.

## Alternatives considered
- PPG at 100 Hz: adequate for frequency content, but coarser pulse timing and no averaging gain.
- Higher IMU rates: more noise bandwidth, power and data, with no signal of interest gained.
