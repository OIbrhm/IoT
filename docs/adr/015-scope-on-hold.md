# ADR-015: What's on hold for the submission, and why

- **Status:** Proposed (draft)
- **Date:** 2026-12-05
- **Changes:** ADR-005 (activation model on the band), ADR-006 (model exported to C), ADR-010 (API and dashboards), ADR-011 (login roles and coach sharing)

## Context
On 3 Dec the project was about a week behind. The submission date moved first to 8 Dec, then to 9–10 Dec (official deadline: Thu 10 Dec, 4 pm). Time was estimated for every remaining part, and some had to wait. The rule (`docs/timeline.md`) is never to cut the closed loop or validation. The user chose to keep **EMG** and the **second arm**.

## Decision
**Kept:**
- Both arms, each with two IMUs and a PPG, synchronised over encrypted ESP-NOW.
- EMG for validation (ADR-006), with its sessions and the PPG → activation model.
- The closed loop on the band: fault rules ported to C, parity tests against Python, haptic cues (LEDs until the motors arrive).
- Camera validation (ADR-009), the orientation filter comparison (ADR-012), personalised thresholds (ADR-007).
- Encrypted Bluetooth to the gateway; TimescaleDB plus Parquet storage.

**On hold:**
1. **Activation model on the band.** The model runs on the laptop only, so the fatigue cue (fault #6) isn't given live. Porting it is last in line, if time allows.
2. **FastAPI, JWT login, athlete and coach roles, share grants, row-level security** (ADR-010, ADR-011).
3. **Grafana and Streamlit dashboards** (ADR-010).
4. **Android app** (already a stretch goal).

## Consequences
- ADR-005's "every real-time decision on the band" holds for faults #1–#5, not #6.
- The security section of the report still covers the STRIDE threat model and UK GDPR Article 9. Access control is described as designed, not as built.
- The data model and storage don't stop any of these from being added later.
- The report must state these limits plainly.
- **Update 6 Dec:** the second PPG (MAX30102) was damaged. Only arm 0 has a PPG, and it shares that arm with the single EMG sensor, so the PPG → activation model is unaffected. Arm 1 carries two IMUs only. Faults #1–#5 use the IMUs, so they're unaffected; heart rate comes from arm 0 only. Firmware treats the PPG and EMG as fitted on arm 0 only.

## Alternatives considered
- **Drop EMG:** saves about 15 hours, but loses the only evidence that the PPG reflects muscle effort (ADR-006).
- **Drop the second arm:** saves about 15 hours, but loses the asymmetry fault (#5) and the clock-sync work.
- **Keep everything:** didn't fit before the deadline.
