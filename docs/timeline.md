# Timeline

**Submission target: Mon 7 Dec 2026** (official deadline: Thu 10 Dec, 4 pm). **Code freeze: Fri 4 Dec.**
Other commitments: 3 other modules. If time runs short, cut in this order: dashboard/API polish → stretch faults (#2, #4) → Android app. **Never cut:** closed-loop sessions, validation.

| Dates | Phase | Work | Milestone |
|---|---|---|---|
| 17–20 Nov | 0 · Emulation | Repo setup; lessons 01–07; CV: video → pose → angles → synthetic gyro | **M0** (Fri 20 Nov): synthetic IMU traces |
| 20–25 Nov | 1 · One arm | ESP-IDF setup; MPU6050 + MAX30102 drivers; FreeRTOS fixed-rate sampling; BLE → gateway → TimescaleDB | **M1** (Wed 25 Nov): one arm streaming to DB |
| 26–28 Nov | 2a · Two arms | Board B; ESP-NOW; clock sync | **M2** (Sat 28 Nov): two arms synchronised |
| 27 Nov – 2 Dec | 2b · Data week | **Sessions 1–6** (raw capture, incl. ≥ 3 EMG sessions); offline DSP, fault rules, activation model | |
| 1–2 Dec | 3 · Closed loop | Port fault logic + model to C; parity tests; haptics | **M3** (Wed 2 Dec): closed loop working |
| 3–4 Dec | 3 · Live sessions | **Sessions 7–8** with live corrections (filmed for video); API, auth, security finished | **Code freeze** (Fri 4 Dec) |
| 5–7 Dec | 4 · Write-up | Report + 5-min video | **Submit** (Mon 7 Dec) |
| 8–10 Dec | Buffer | | |

**Write report sections as each phase completes.** Don't leave all six pages for 5–7 Dec.

**Highest-risk date:** M1 (25 Nov). Every day it slips comes out of the data week.

## Re-plan, 7 Dec (supersedes the dates above)

Where things stood: M1 and M2 done (both arms streaming and synchronised, encrypted, stored). Behind: the data week, the closed loop and the write-up. Changes: the web app is back in scope (a user-facing app is part of the brief), ADR-015's API/dashboard hold is lifted for it; motors are in hand; PCB and housing renders are added as a stretch for the product section. Submission: Thu 10 Dec, before the 4 pm deadline.

| Day | Work |
|---|---|
| Mon 7 (evening) | Shake test ✓, tap test (too coarse, motion check added); film curl clips at home; start the fault rules on camera data; commit |
| Tue 8 | Motion sync re-test; accelerometer calibration; motors wired; EMG gain + MVC; EMG/curl sessions 1–2 (filmed); fault rules on real data with a confusion matrix; fault #1 and #3 on the band with motor cues and parity tests; long battery run |
| Wed 9 | EMG/curl session 3 (sets to failure); filmed live-correction session; orientation filters vs camera; activation model; web app; report draft |
| Thu 10 | Video; repo (README, data card, AI-use statement); report final; renders if time; submit before 4 pm |

### Stretch ideas (only if the core is done)
- **Fitbit Air as the left-arm PPG stand-in (noted 9 Dec).** Pull its heart-rate data through Google's health API (the Fitbit Web API's successor) and line it up with arm 1. Check first: the API likely gives heart rate (about 1 s steps at best), not the raw PPG waveform the activation model uses; the data arrives only after the phone syncs; and timestamps need aligning to the band clocks. Even so, a commercial wearable next to our own PPG is a useful comparison for the report.

## Open actions
- [ ] Order vibration-motor parts (see learning lesson 02 for the shopping list).
- [ ] Book a tutorial: confirm "week of data = 8 sessions over 8 days" and single-participant scope.
- [ ] Secure MyoWare 2.0 + electrodes.
- [ ] Install uv and the ESP-IDF toolchain (see README files).
