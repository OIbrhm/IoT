# Architecture Decision Records

One file per significant decision: **context → decision → consequences → alternatives considered**. Records are never deleted; a reversed decision gets a new ADR that *supersedes* the old one.

> **Status of ADR-001 to ADR-012:** *Proposed (draft)*. Drafted by Claude from the 14–17 Nov 2026 design session. Rewrite each in your own words and change the status to *Accepted* when you're happy with it.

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

Template: [`000-template.md`](000-template.md)
