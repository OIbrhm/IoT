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

## Open actions
- [ ] Order vibration-motor parts (see learning lesson 02 for the shopping list).
- [ ] Book a tutorial: confirm "week of data = 8 sessions over 8 days" and single-participant scope.
- [ ] Secure MyoWare 2.0 + electrodes.
- [ ] Install uv and the ESP-IDF toolchain (see README files).
