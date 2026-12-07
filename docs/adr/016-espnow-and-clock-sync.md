# ADR-016: ESP-NOW between the bands, and clock sync

- **Status:** Proposed (draft)
- **Date:** 2026-12-06
- **Builds on:** ADR-001 (one ESP32 per arm), ADR-003 (timestamps), ADR-011 (security), ADR-014 (frame format)

## Context
Each arm has its own ESP32. The laptop should need only one Bluetooth link, and the asymmetry fault (#5) compares left and right during the same rep, so the two arms' readings must be put on one timeline. Each board stamps readings with its own clock. The clocks start at different moments and tick at slightly different rates.

## Decision
**Link:**
- The left band (arm 1) sends every frame to the right band (arm 0) over ESP-NOW: unicast, Wi-Fi channel 1, station mode, never joining a network. The right band forwards the frames over Bluetooth unchanged. The frames already carry the arm number and their own sequence numbers (ADR-014).
- Encrypted: a primary master key (PMK) protects a per-peer local master key (LMK), which encrypts each frame (AES-CCMP). Both are random 16-byte keys in a git-ignored `firmware/main/secrets.h`. Each band accepts frames only from the other's MAC address.
- One firmware build for both boards: each finds its arm from its factory Wi-Fi MAC address.

**Clock sync:**
- Once a second the left band sends a status frame stamped with its send time. The right band notes the arrival time on its own clock and sends both to the laptop in a **sync frame** (type 6, format version 4).
- The laptop (`gateway/clock_sync.py`) keeps the least-delayed pair in each 10 s window and fits a straight line: arm 0 time = arm 1 time + offset + drift × arm 1 time. Arm 1's readings are then converted to arm 0's clock (`t_sync_us`). Raw board times are stored unchanged.

## Consequences
- Measured (s09, 180 s): 0 lost of about 20 000 frames from both arms. Measured (s10, 183 s, sync frames on): 0 lost, drift between the boards −3.5 ppm (0.21 ms a minute), fit spread 61 µs rms.
- The smallest one-way delay can't be measured with one-way messages, so it stays in the offset (well under 1 ms for a short ESP-NOW frame, under a tenth of the 10 ms IMU sample period).
- Lining the arms up by laptop arrival times alone was 5.35 ms off in s10, and it can't follow drift.
- Wi-Fi plus Bluetooth needed a 1.5 MB app partition and 48 NimBLE send buffers (12 lost about 3% of frames once the radio was shared). NimBLE logging is set to warnings: at "info" it printed three lines per notification, more than the 115 200-baud console can carry.
- One straight line per session assumes neither board restarted; `clock_sync` refuses a session with a restart.
- Arm 1 runs no Bluetooth. If arm 0 is off, arm 1's frames are lost (counted in arm 1's "dropped").
- Limits: keys are fixed at build time (no rotation); a stolen board gives up its keys (flash encryption off); replay of captured frames was not tested.
- For live fault #5 on the band, arm 0 will need the same offset in firmware; the pairs are already there on arm 0.

## Alternatives considered
- **Both bands on Bluetooth to the laptop:** two links to manage, double the laptop's work, and no shared clock on the band for live feedback.
- **Laptop arrival times only:** no firmware work, but milliseconds of error that change from run to run (above).
- **Two-way sync (NTP-style round trips):** would measure the delay too, but needs messages in both directions; the one-way delay here is already well under a sample period.
- **Arm 0 rewriting arm 1's timestamps before forwarding:** hides the raw data and can't be redone if the method improves.
- **Unencrypted ESP-NOW:** tested: plain frames are rejected once the peer is set to encrypted, so encryption also stops a forged sender.
