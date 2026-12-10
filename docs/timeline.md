# Timeline

**Plan:** submit a few days before the official deadline, with a code freeze before the write-up.
Other commitments: 3 other modules. If time runs short, cut in this order: dashboard/API polish → stretch faults (#2, #4) → Android app. **Never cut:** closed-loop sessions, validation.

| Phase | Work | Milestone |
|---|---|---|
| 0 · Emulation | Repo setup; lessons 01–07; CV: video → pose → angles → synthetic gyro | **M0**: synthetic IMU traces |
| 1 · One arm | ESP-IDF setup; MPU6050 + MAX30102 drivers; FreeRTOS fixed-rate sampling; BLE → gateway → TimescaleDB | **M1**: one arm streaming to DB |
| 2a · Two arms | Board B; ESP-NOW; clock sync | **M2**: two arms synchronised |
| 2b · Data week | **Sessions 1–6** (raw capture, incl. ≥ 3 EMG sessions); offline DSP, fault rules, activation model | |
| 3 · Closed loop | Port fault logic + model to C; parity tests; haptics | **M3**: closed loop working |
| 3 · Live sessions | **Sessions 7–8** with live corrections (filmed for video); API, auth, security finished | **Code freeze** |
| 4 · Write-up | Report + 5-min video | **Submit** |
| Buffer | | |

**Write report sections as each phase completes.** Don't leave all six pages to the end.

**Highest-risk milestone:** M1. Every day it slips comes out of the data week.

## Re-plan (supersedes the plan above)

Where things stood: M1 and M2 done (both arms streaming and synchronised, encrypted, stored). Behind: the data week, the closed loop and the write-up. Changes: the web app is back in scope (a user-facing app is part of the brief), ADR-015's API/dashboard hold is lifted for it; motors are in hand; PCB and housing renders are added as a stretch for the product section. Submission: before the deadline.

| Day | Work |
|---|---|
| Day 1 (evening) | Shake test ✓, tap test (too coarse, motion check added); film curl clips at home; start the fault rules on camera data; commit |
| Day 2 | Motion sync re-test; accelerometer calibration; motors wired; EMG gain + MVC; EMG/curl sessions 1–2 (filmed); fault rules on real data with a confusion matrix; fault #1 and #3 on the band with motor cues and parity tests; long battery run |
| Day 3 | EMG/curl session 3 (sets to failure); filmed live-correction session; orientation filters vs camera; activation model; web app; report draft |
| Day 4 | Video; repo (README, data card, AI-use statement); report final; renders if time; submit |

### Stretch ideas (only if the core is done)
- **Fitbit Air as the left-arm PPG stand-in.** Pull its heart-rate data through Google's health API (the Fitbit Web API's successor) and line it up with arm 1. Check first: the API likely gives heart rate (about 1 s steps at best), not the raw PPG waveform the activation model uses; the data arrives only after the phone syncs; and timestamps need aligning to the band clocks. Even so, a commercial wearable next to our own PPG is a useful comparison for the report.

## Open actions
- [ ] Order vibration-motor parts (see learning lesson 02 for the shopping list).
- [ ] Book a tutorial: confirm "week of data = 8 sessions over 8 days" and single-participant scope.
- [ ] Secure MyoWare 2.0 + electrodes.
- [ ] Install uv and the ESP-IDF toolchain (see README files).
