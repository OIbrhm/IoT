# ADR-004: Stream raw samples during data collection

- **Status:** Proposed (draft)
- **Date:** 2026-11-17

## Context
Algorithms (rep segmentation, fault rules, the activation model) are designed *after* data collection begins. Validation against the camera and EMG is sample-by-sample, and reproducibility is assessed.

## Decision
The master band streams **raw timestamped samples** to the gateway throughout the data week. In phase 3, on-device features and fault events are streamed **alongside** raw data, not instead of it.

Budget: IMU 2 × 2 × 6 × 2 B × 100 Hz = 4.8 kB/s; PPG 2 × 2 × 3 B × 200 Hz = 2.4 kB/s; plus ~15 % framing → **~8–9 kB/s**.

## Consequences
- Any session can be reprocessed with improved algorithms.
- BLE throughput must be **measured** (it's a reported performance figure).

## Alternatives considered
- Features only: lower bandwidth, but irreversible: old sessions can't be reanalysed.
