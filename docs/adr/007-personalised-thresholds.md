# ADR-007: Per-session thresholds from calibration reps

- **Status:** Proposed (draft)
- **Date:** 2026-11-17

## Context
Range of motion, band placement and sensor offsets vary between people and sessions. Fixed thresholds ("drift > 15°") ignore that.

## Decision
Each session begins with **3 strict, slow calibration reps**, presented to the user as warm-up. Each fault threshold = calibrated baseline ± *k*·σ, with *k* tuned on the labelled (scripted-fault) data and justified in the report.

## Consequences
- The UI must frame warm-up reps as calibration (see `docs/ui-notes.md`).
- Poor calibration reps produce poor thresholds, so the app should show the calibrated baseline before the first working set.

## Alternatives considered
- Fixed thresholds: simple but brittle. Learned classifier: needs far more labelled data.
