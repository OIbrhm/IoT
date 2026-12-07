# Architecture Decision Records

One file per significant decision: **context → decision → consequences → alternatives considered**. Records are never deleted; a reversed decision gets a new ADR that *supersedes* the old one.

> **Status of ADR-001 to ADR-015:** *Proposed (draft)*. ADR-001 to 012 were drafted by Claude from the 14–17 Nov 2026 design session; ADR-013 to 015 from the build on 3–5 Dec. Rewrite each in your own words and change the status to *Accepted* when you're happy with it.

| # | Decision |
|---|---|
| [001](001-one-esp32-per-arm.md) | One ESP32 per arm, linked by ESP-NOW |
| [002](002-esp-idf-own-drivers.md) | ESP-IDF with self-written register-level drivers |
| [003](003-sampling-rates.md) | Sampling rates and timestamping |
| [004](004-raw-streaming.md) | Stream raw samples during data collection |
| [005](005-edge-processing-and-parity.md) | All real-time decisions at the edge; Python reference + parity tests |
| [006](006-ppg-activation-proxy.md) | PPG as a muscle-activation proxy, validated against EMG |
| [007](007-personalised-thresholds.md) | Per-session thresholds from calibration reps |
| [008](008-haptic-vocabulary.md) | Haptic vocabulary and feedback timing |
| [009](009-cv-emulation-validation.md) | Offline CV for emulation, then validation |
| [010](010-backend-stack.md) | Gateway, storage and interfaces |
| [011](011-security-privacy.md) | Security and privacy baseline |
| [012](012-orientation-estimation.md) | Orientation estimation: complementary vs Madgwick |
| [013](013-two-i2c-buses.md) | Two I²C buses on each board (changes ADR-001) |
| [014](014-frame-format-and-transport.md) | Frame format, and sending over USB then Bluetooth |
| [015](015-scope-on-hold.md) | What's on hold for the submission, and why (changes ADR-005, 006, 010, 011) |
| [016](016-espnow-and-clock-sync.md) | ESP-NOW between the bands, and clock sync |

Template: [`000-template.md`](000-template.md)
