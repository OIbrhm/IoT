# Report notes

Things to make sure the report covers. Tick them off as sections get written. Rubric weights: **Technical/DSP 40 %** · **Reporting 30 %** · **Solution depth 20 %** · **HW/SW integration 10 %**. Main text is ≤ 6 pages and must stand alone without appendices.

## Design rationale (solution depth, 20 %)
- [ ] **Haptic vocabulary**: the pattern table, concurrent (drift) vs terminal vs between-set timing, and the **guidance hypothesis** as justification, with citations. (ADR-008)
- [ ] One ESP32 per arm: I²C cable limits and multiplexer skew avoided. (ADR-001)
- [ ] All real-time logic at the edge: works if the link drops. (ADR-005)
- [ ] Gateway as a *role* (laptop now, Android later): the scalability argument. (ADR-010)
- [ ] Personalised thresholds from calibration reps. (ADR-007)
- [ ] PPG as an activation proxy: physiological rationale + why not EMG in the product. (ADR-006)

## Sensing and DSP (40 %)
- [ ] Sampling-rate justification: signal content, Nyquist, anti-aliasing DLPF, PPG oversampling + averaging. (ADR-003)
- [ ] Clock domains: MAX30102 oscillator vs ESP32 clock; follower vs master clock sync.
- [ ] Orientation filter comparison (complementary vs Madgwick vs camera). (ADR-012)
- [ ] Fusion fault #6: "momentum compensating for fatigued muscle" as the novel combined insight.
- [ ] PPG→activation model: features, ridge/GBM, leave-one-session-out results, isometric load-response curve.

## Emulation and validation (HW/SW integration 10 %; DSP 40 %)
- [ ] CV emulation: synthetic vs measured IMU signals ("predicted vs measured"). (ADR-009)
- [ ] MediaPipe accuracy: 90°/180° corner check + published error figures. M0 result: 90° hold reads ≈ 88° (≈ 2° error); "straight" hold reads ≈ 156° (≈ 24° under). Cause: a relaxed arm isn't truly 180°, and the shoulder landmark sits at the front of the shoulder.
- [ ] CV cleaning order: mask low visibility → **resample to a uniform 100 Hz grid → then Butterworth**. A Butterworth filter assumes evenly spaced samples, and phone video isn't (≈ 59.5 fps, dropped frames), so resample first. Zero-phase (`sosfiltfilt`) offline only; 6 Hz cutoff (movement < ~5 Hz, jitter broadband, tremor 8–12 Hz).
- [ ] 2D pixels, not 3D world, for the side-on view: the arm moves in the image plane, and MediaPipe depth is its noisiest output. Pixels, not normalised coordinates: aspect-ratio trap at 16:9.
- [ ] Sync-tap + cross-correlation alignment method.
- [ ] **Parity tests**: Python reference vs C port, max deviation. (ADR-005)
- [ ] Fault detection: **confusion matrix** from scripted-fault sets, precision/recall per fault.
- [ ] Rep segmentation accuracy vs scripted counts.

## Performance and efficiency
- [ ] Measured BLE throughput vs required ~8–9 kB/s.
- [ ] Latency: fault detected → motor buzz (edge path); ESP-NOW follower → master.
- [ ] Battery life on 4×AA (measured or estimated).

## Security and privacy
- [ ] STRIDE threat-model table. (ADR-011)
- [ ] UK GDPR **Article 9** (health data): consent, minimisation (no video, landmarks only), retention.
- [ ] BLE LESC, ESP-NOW encryption, JWT roles, revocable share grants, row-level security.
- [ ] EMG electrical safety: battery power / mains isolation during EMG sessions.

## Methodology and reproducibility (reporting, 30 %)
- [ ] PPG placement consistency (photographed, marked position).
- [ ] Session protocol (calibration → clean sets → scripted-fault set → sync taps).
- [ ] Single-participant scope (self only) and confirmation of the "week of data" interpretation with the module lead.
- [ ] Links: repo, data card, video.
- [ ] **AI usage declaration**: compile from `learning/AI_Contribution.md`.

## Limitations to state honestly
- [ ] Single subject; personal activation model.
- [ ] MediaPipe depth accuracy in the front-on view.
- [ ] MPU6050 has no magnetometer (yaw drift).
- [ ] PPG is an indirect proxy; motion artefact during dynamic phases.

---

# Build log: choices and measured numbers

Everything below was decided or measured during the build. Each item says where the evidence is, so the report can cite it. Times use the ESP32 clock unless stated.

## Choices made during the build

### Board and wiring
| Choice | Value | Why |
|---|---|---|
| Toolchain | ESP-IDF v6.1.1, classic ESP32 (chip rev 3.1), 4 MB flash | ADR-002 |
| I²C layout | **Two buses per board.** Bus 0: wrist IMU on GPIO19 (SDA) / GPIO21 (SCL). Bus 1: upper-arm IMU + PPG on GPIO22 (SDA) / GPIO23 (SCL). 400 kHz. | The wrist cable is the longest and moves most; on its own bus, a fault there can't corrupt the upper-arm IMU or PPG traffic. Changes ADR-001 ("one short bus"). |
| Bus time per 10 ms tick | ≈ 0.9 ms (estimate from byte counts at 400 kHz) | Leaves > 90 % of each tick free |
| Addresses | IMUs answered at 0x68 and 0x69; both report WHO_AM_I = 0x68 (it doesn't change with AD0); PPG at 0x57, PART_ID = 0x15 | Board tests `firmware/tests/` |

### MPU6050 settings (`firmware/components/mpu6050/`)
| Register | Value | Meaning and reason |
|---|---|---|
| PWR_MGMT_1 | 0x01 | Wake; clock from the gyro's PLL (more stable than the internal oscillator) |
| CONFIG (DLPF) | 0x03 | ≈ 44 Hz accel / 42 Hz gyro low-pass: anti-aliasing before 100 Hz sampling (ADR-003). Adds ≈ 5 ms delay, equal on both IMUs (datasheet table; check the exact figure before citing). |
| SMPLRT_DIV | 0 | The sensor refreshes at 1 kHz while we read at 100 Hz. With 100 Hz on both sides, the two unsynchronised clocks would repeat or skip a reading roughly once per second per 1 % mismatch. Now each reading is at most 1 ms old. |
| GYRO_CONFIG | 0x10 → ±1000 °/s (32.8 LSB per °/s) | M0's camera predicted 200–400 °/s; real curls reached ≈ 700 °/s (s00), so ±500 would have clipped |
| ACCEL_CONFIG | 0x08 → ±4 g (8192 LSB per g) | Headroom above gravity for jerky reps |
| Read | One 14-byte burst from 0x3B (accel, temperature, gyro), big-endian | All six axes come from the same instant |

### MAX30102 settings (`firmware/components/max30102/`)
| Setting | Value | Why |
|---|---|---|
| Mode | SpO₂ mode: red + IR | Two wavelengths; IR is the main pulse signal |
| Rate | 400 samples/s, 2× averaging on the chip → **200 Hz** out | ADR-003: finer pulse timing plus averaging gain |
| Pulse width / resolution | 411 µs, 18-bit; ADC range 4096 nA | Highest resolution allowed at 400 sps |
| LED current | 0x24 on both LEDs (≈ 7 mA) | Mid-range start; tune on skin |
| FIFO | 32 samples, rollover on; read every 50 ms (≈ 10 samples) | 32 × 5 ms = 160 ms until full, so 50 ms leaves 3× margin |
| Timestamps | The whole batch gets the ESP32 time when it was read; analysis spaces the samples back from it | The chip runs on its own oscillator (≈ 0.3 % slow, see results) |
| Register values | Cross-checked against SparkFun's MAX3010x library | Several were first written from memory |

### Sampling (`firmware/main/main.c`)
| Choice | Value | Why |
|---|---|---|
| Timing | FreeRTOS task woken by `vTaskDelayUntil` every 10 ms (tick rate 100 Hz) | Fixed beat that doesn't drift with read time |
| Task | Core 1, priority 10 | Away from core 0, where Wi-Fi/Bluetooth will run |
| Timestamps | `esp_timer_get_time()` (µs) on every IMU reading and PPG batch | ADR-003 |
| Queues | 64 IMU readings, 16 PPG batches | Slow sending can't delay sampling; overflow is counted as `dropped` |

### Frame format (`firmware/main/main.c` ↔ `gateway/frames.py`)
| Part | Layout |
|---|---|
| Header (5 B) | type u8 (1 IMU, 2 PPG, 3 status), arm u8, sequence u16, count u8. Little-endian. |
| IMU frame | 4 readings (40 ms): each t_us u32 + 12 × i16 → **117 B** |
| PPG frame | t_us u32 + count × (red u24, IR u24): ≈ 10 samples → **69 B** |
| Status frame | Once a second: t_us, failed reads, dropped readings → 17 B |
| Time | 32-bit µs, wraps every 71.6 min; the gateway unwraps it |
| Bandwidth | ≈ **4.3 kB/s per arm** (2925 IMU + 1380 PPG + 17 status), ≈ 8.6 kB/s for two arms. Matches ADR-004's 8–9 kB/s estimate. |
| Lost-frame check | Sequence gaps per frame type, 16-bit wrap handled |

### USB transport (interim, before Bluetooth)
| Choice | Value | Why |
|---|---|---|
| Encoding | Each frame as a text line: `F ` + base64 | The USB line also carries log text; base64 can't be mistaken for it, and every line is exactly one frame |
| Speed | 115200 baud; frames use ≈ 51 % of it | Raising the console speed by editing `sdkconfig` didn't take (ESP-IDF reset it); base64 fits without it |
| Reset on connect | Recorder holds DTR/RTS low | Opening the port doesn't restart the board (confirmed in s00) |

### Gateway (`gateway/`)
- Decodes frames, counts lost frames per type, unwraps time, detects board restarts, compares the ESP32 clock with the laptop's.
- Saves each session as Parquet (`imu`, `ppg`, `status`) + `meta.json` (scales, nominal rates, summary) in `data/raw/<session>/`.
- 23 pytest tests (`gateway/tests/`), including tests that caught two of Claude's bugs (rate skewed by lost frames; false restarts from mixing frame types).

## Measured results

### Sensor bring-up (3 Dec)
| Check | Result |
|---|---|
| At rest, total acceleration | Upper 0.99–1.00 g; wrist 1.02–1.04 g → wrist has a ≈ 3 % scale/offset error, to calibrate |
| At rest, gyro offset | ≈ −2.4, +0.3, −0.5 °/s (median magnitude ≈ 2.4 °/s) |
| PPG rate | 198.4–199.6 per 1 s window; 199.37–199.40 per 5 s window |
| PPG level | ≈ 15–30k without a finger in the first test (≈ 540 in s00); ≈ 86–99k with a finger |

### Timing (3 Dec, 85 s on the board)
- IMU **100.00/s**; every gap exactly 10 000 µs; 0 failed reads; 0 dropped.
- Caveat: one crystal drives both the 10 ms beat and the timestamps, so this alone can't show clock error. The laptop comparison below does.

### Session s00_usb_test (5 Dec, 185 s, USB)
| Measure | Result |
|---|---|
| Lost frames, board → laptop | **0** of 3688 IMU, 2110 PPG, 184 status |
| ESP32 clock vs laptop | **−23 ppm** (ESP32 slow; linear fit over the clean first 95 s) |
| PPG rate, clean section | **199.40 Hz** → the MAX30102's oscillator is ≈ 0.3 % slow vs nominal 200 Hz |
| Clean section (0–95 s) | 9397 IMU readings, gaps exactly 10 ms except one 0.65 s stall while handling the sensors |
| Peak turning speed in curls | ≈ 700 °/s (wrist) |
| Clipping | Only during deliberate shaking (a few samples at ±1000 °/s and ±4 g) |
| Pulse | Finger on the sensor: steady IR ≈ 117k with a small pulse swing (SD ≈ 250–475) |

**Failure found in s00 (for the "robustness" discussion):**
1. The wrist cable pulled out during jerky movement.
2. Failed reads waited up to 50 ms each, stalling the whole sampling loop (one 19 s gap). The PPG FIFO overflowed, so its overall rate fell to 196.4 Hz.
3. A reading was kept only if both IMUs succeeded, so the working upper-arm IMU's data was lost too.
4. Every failure printed an error, flooding the USB line: 149 readings dropped from the full queue.
5. The power glitch reset the sensors to sleep. The firmware didn't set them up again, so it recorded **all-zero** IMU data from 110 s and the PPG stopped at 108 s.

Fixes (planned 5 Dec): keep each sensor's reading with a valid flag; 5 ms read limit; count errors silently; re-initialise a sensor that fails or reads all zeros; secure the wiring with strain relief before sessions.

### Session s01_usb_fix_test (5 Dec, 120 s, USB, firmware with recovery)

- IMU 12 000 readings at exactly 100.000 Hz (gaps 9 999 to 10 001 µs). PPG 199.41 Hz. 0 lost frames of 3 000 IMU, 2 400 PPG and 120 status. 0 dropped.
- ESP32 clock −18.8 ppm against the laptop (s00: −22.9 ppm). Small drift that changes between runs, so it must be measured per session, not fixed as a constant.
- Wire pulled at about 65 s: the upper-arm IMU was invalid for 55 readings (64.72 to 65.93 s, so 0.46 % of the session). 5 bad reads, 1 automatic sensor reset, and valid data came back with no restart. The PPG on the same bus and the wrist IMU stayed 100 % valid.
- A bug found on the way: I²C time limits are converted to FreeRTOS ticks and rounded down, so 5 ms became 0 ticks at the default 100 Hz tick and every read failed. Fixed with `CONFIG_FREERTOS_HZ=1000` and a compile-time check in each driver.

### Session s02_ble_test (5 Dec, 36 s, Bluetooth, no encryption yet)

- MTU 256 agreed (an IMU frame needs 124). IMU 3 580 readings at 100.000 Hz (gaps 9 990 to 10 011 µs). PPG 199.41 Hz. 0 lost frames of 895 IMU, 716 PPG and 36 status.
- Frames arrive in bursts: median 44 ms between arrivals, worst 90 ms. The delay from sampling to arrival varied by about 70 ms. Fine for recording; this is the figure to quote for live-feedback latency.
- The clock-error estimate from first and last arrival is noisy over Bluetooth (−33 ppm here; +548 and −464 ppm in 10–20 s test runs), because arrival times jitter by tens of ms. Needs a better method (fit over the whole session) in the clock-sync step.
- Problems met: Windows had the band saved from "Add device" while the band kept no keys, so each connection dropped at once (MTU stuck at 23, "Unreachable"). Fixed by removing the device; keys are now saved (bonding).

### Bluetooth security check (5 Dec)

- The frames characteristic needs an encrypted **and** passkey-checked link before anyone can subscribe (NimBLE `NOTIFY_INDICATE_ENC` + `NOTIFY_INDICATE_AUTHEN`). LE Secure Connections, bonding, 6-digit random passkey shown only on the USB log.
- Unpaired laptop test: connected, but subscribing failed with "GATT Protocol Error: Insufficient Authentication"; no frames were sent and the band went back to advertising.

### Session s02_ble_test, second run (5 Dec 21:34, 60 s, Bluetooth, encrypted and bonded)

(The first 36 s s02 run above was overwritten by this one; its numbers are kept above. The recorders now refuse to overwrite a session.)

- Paired once with the passkey from the USB log: board reported `encrypted (passkey-checked 1, bonded 1)`.
- IMU 6 040 readings at 100.000 Hz, 0 lost frames of 1 510 IMU, 1 208 PPG and 60 status. Arrival gaps median 44 ms, worst 88 ms (no visible cost from encryption).
- Upper-arm IMU glitched at 43.8 s: 3 bad reads, 1 automatic reset, 53 readings (0.53 s) invalid, then normal. Second upper-arm glitch in two sessions: its wiring needs securing.
- PPG with a finger on: IR rose to about 129 000 counts (about 840 with no finger).
- After pressing EN (reset), the laptop reconnected over the encrypted link with no passkey: the bond survives a reset.

### Storage (5 Dec, ADR-010)

- TimescaleDB 2.32.2 on PostgreSQL 17, in Docker (`compose.yaml`, image pinned). Port bound to 127.0.0.1 only; password in git-ignored `.env`.
- Tables: `sessions` (one row per recording, meta.json kept as JSONB), and hypertables `imu`, `ppg`, `status` (one row per reading), chunked by day. View `imu_si` converts raw counts to g and °/s.
- Raw sensor counts are stored (smallint), not converted floats: lossless and half the size; conversion lives in one view.
- Each row keeps the board clock (`t_us`, used for analysis) and a wall-clock `time` (for queries and dashboards). `time` = board clock + an offset per arm and per run between restarts. The offset is the smallest (arrival − board time) in the run: the least-delayed frame best shows the true offset, because Bluetooth only ever adds delay.
- Loading uses PostgreSQL COPY inside one transaction (all or nothing). Storing a session again replaces it. After loading, row counts are checked against the Parquet files.
- Measured: s01 (12 000 IMU, 23 929 PPG, 120 status rows) and s02 (6 040, 12 042, 60) stored with counts matching Parquet; both together load in about 1 s. s00 is frame format 1 and is skipped.
