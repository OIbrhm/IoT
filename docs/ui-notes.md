# UI notes (session app → future Android app)

## Session flow
1. **Connect bands** → show both boards, battery, link status.
2. **Sync tap prompt** → "Tap your wrist on the bench twice."
3. **Warm-up = calibration.** Frame it as:
   > **"Your warm-up reps are your calibration reps. Keep them strict, slow and controlled."**
   After calibration, show the captured baseline (range of motion, upper-arm position) so the user can redo it if it looks wrong.
4. **Working sets**: sets and reps detected automatically; a visible **override** to fix a wrong rep/set boundary.
5. **Scripted-fault plan entry** (data-collection mode only): enter planned fault reps *before* the set (e.g. "drift: 3, 7, 9; partial ROM: 5").
6. **End sync tap** → session summary.

## Feedback
- A legend of the haptic vocabulary available in-app (see ADR-008).
- Post-set summary: which faults, which reps, which arm; activation/fatigue trend between sets.

## Sharing (coach view)
- Athlete explicitly grants a coach access **per session or per date range**; grants are **revocable**.
- Coach view shows only granted sessions.
