# Report notes

Things to make sure the report covers. Tick them off as sections get written. Rubric weights: **Technical/DSP 40 %** · **Reporting 30 %** · **Solution depth 20 %** · **HW/SW integration 10 %**. Main text is ≤ 6 pages and must stand alone without appendices.

## Design rationale (solution depth, 20 %)
- [ ] **Feedback channel change:** the vibration motors arrived faulty and were returned. The on-band haptic motor stays the design goal (ADR-008); for the build, cues play as sounds on the laptop and as vibration/sound on the phone through the web app. State this plainly as an outside constraint, and note the extra delay (band → Bluetooth → laptop → phone).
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
- [ ] **Data fusion, all three levels** (key for the DSP mark; none of it is written yet):
  1. Sensor level: accelerometer + gyro in each IMU → orientation (complementary filter vs Madgwick vs camera; ADR-012). Two IMUs per arm → elbow angle. Two arms, clock-synced over ESP-NOW → asymmetry (#5).
  2. Feature level: the activation model takes PPG features **plus IMU features** (elbow speed, rep phase) so it can tell muscle effort from motion artefact (ADR-006).
  3. Decision level: fusion fault #6 combines IMU evidence of momentum (swing, faster or shorter reps) with PPG-estimated activation that is falling, i.e. momentum standing in for a tiring muscle. Runs on the band (ADR-005).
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
- [ ] **Data declaration** (here, in the data card and in the README): single participant, the author, own consent. EMG/PPG count as health data under UK GDPR Art. 9 even without a name; the files hold only sensor readings, counters and timestamps (no names, no faces, no video).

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

### Sensor bring-up
| Check | Result |
|---|---|
| At rest, total acceleration | Upper 0.99–1.00 g; wrist 1.02–1.04 g → wrist has a ≈ 3 % scale/offset error, to calibrate |
| At rest, gyro offset | ≈ −2.4, +0.3, −0.5 °/s (median magnitude ≈ 2.4 °/s) |
| PPG rate | 198.4–199.6 per 1 s window; 199.37–199.40 per 5 s window |
| PPG level | ≈ 15–30k without a finger in the first test (≈ 540 in s00); ≈ 86–99k with a finger |

### Timing (85 s on the board)
- IMU **100.00/s**; every gap exactly 10 000 µs; 0 failed reads; 0 dropped.
- Caveat: one crystal drives both the 10 ms beat and the timestamps, so this alone can't show clock error. The laptop comparison below does.

### Session s00_usb_test (185 s, USB)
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

Fixes (planned): keep each sensor's reading with a valid flag; 5 ms read limit; count errors silently; re-initialise a sensor that fails or reads all zeros; secure the wiring with strain relief before sessions.

### Session s01_usb_fix_test (120 s, USB, firmware with recovery)

- IMU 12 000 readings at exactly 100.000 Hz (gaps 9 999 to 10 001 µs). PPG 199.41 Hz. 0 lost frames of 3 000 IMU, 2 400 PPG and 120 status. 0 dropped.
- ESP32 clock −18.8 ppm against the laptop (s00: −22.9 ppm). Small drift that changes between runs, so it must be measured per session, not fixed as a constant.
- Wire pulled at about 65 s: the upper-arm IMU was invalid for 55 readings (64.72 to 65.93 s, so 0.46 % of the session). 5 bad reads, 1 automatic sensor reset, and valid data came back with no restart. The PPG on the same bus and the wrist IMU stayed 100 % valid.
- A bug found on the way: I²C time limits are converted to FreeRTOS ticks and rounded down, so 5 ms became 0 ticks at the default 100 Hz tick and every read failed. Fixed with `CONFIG_FREERTOS_HZ=1000` and a compile-time check in each driver.

### Session s02_ble_test (36 s, Bluetooth, no encryption yet)

- MTU 256 agreed (an IMU frame needs 124). IMU 3 580 readings at 100.000 Hz (gaps 9 990 to 10 011 µs). PPG 199.41 Hz. 0 lost frames of 895 IMU, 716 PPG and 36 status.
- Frames arrive in bursts: median 44 ms between arrivals, worst 90 ms. The delay from sampling to arrival varied by about 70 ms. Fine for recording; this is the figure to quote for live-feedback latency.
- The clock-error estimate from first and last arrival is noisy over Bluetooth (−33 ppm here; +548 and −464 ppm in 10–20 s test runs), because arrival times jitter by tens of ms. Needs a better method (fit over the whole session) in the clock-sync step.
- Problems met: Windows had the band saved from "Add device" while the band kept no keys, so each connection dropped at once (MTU stuck at 23, "Unreachable"). Fixed by removing the device; keys are now saved (bonding).

### Bluetooth security check

- The frames characteristic needs an encrypted **and** passkey-checked link before anyone can subscribe (NimBLE `NOTIFY_INDICATE_ENC` + `NOTIFY_INDICATE_AUTHEN`). LE Secure Connections, bonding, 6-digit random passkey shown only on the USB log.
- Unpaired laptop test: connected, but subscribing failed with "GATT Protocol Error: Insufficient Authentication"; no frames were sent and the band went back to advertising.

### Session s02_ble_test, second run (60 s, Bluetooth, encrypted and bonded)

(The first 36 s s02 run above was overwritten by this one; its numbers are kept above. The recorders now refuse to overwrite a session.)

- Paired once with the passkey from the USB log: board reported `encrypted (passkey-checked 1, bonded 1)`.
- IMU 6 040 readings at 100.000 Hz, 0 lost frames of 1 510 IMU, 1 208 PPG and 60 status. Arrival gaps median 44 ms, worst 88 ms (no visible cost from encryption).
- Upper-arm IMU glitched at 43.8 s: 3 bad reads, 1 automatic reset, 53 readings (0.53 s) invalid, then normal. Second upper-arm glitch in two sessions: its wiring needs securing.
- PPG with a finger on: IR rose to about 129 000 counts (about 840 with no finger).
- After pressing EN (reset), the laptop reconnected over the encrypted link with no passkey: the bond survives a reset.

### Storage (ADR-010)

- TimescaleDB 2.32.2 on PostgreSQL 17, in Docker (`compose.yaml`, image pinned). Port bound to 127.0.0.1 only; password in git-ignored `.env`.
- Tables: `sessions` (one row per recording, meta.json kept as JSONB), and hypertables `imu`, `ppg`, `status` (one row per reading), chunked by day. View `imu_si` converts raw counts to g and °/s.
- Raw sensor counts are stored (smallint), not converted floats: lossless and half the size; conversion lives in one view.
- Each row keeps the board clock (`t_us`, used for analysis) and a wall-clock `time` (for queries and dashboards). `time` = board clock + an offset per arm and per run between restarts. The offset is the smallest (arrival − board time) in the run: the least-delayed frame best shows the true offset, because Bluetooth only ever adds delay.
- Loading uses PostgreSQL COPY inside one transaction (all or nothing). Storing a session again replaces it. After loading, row counts are checked against the Parquet files.
- Measured: s01 (12 000 IMU, 23 929 PPG, 120 status rows) and s02 (6 040, 12 042, 60) stored with counts matching Parquet; both together load in about 1 s. s00 is frame format 1 and is skipped.

### EMG (MyoWare 2.0; facts from the official Quick Start and Advanced Guide)

- Sensor: supply 2.27–5.47 V (run at 3.3 V from the ESP32). Gain ×200 for RAW/RECT; ENV gain = 200 × R/1 kΩ (GAIN screw, left at default). Band-pass 20.8–498.4 Hz (first-order each side); envelope 3.6 Hz first-order. CMRR 140 dB. RAW centred at Vs/2. Surface EMG is 0–10 mV, 10–500 Hz.
- Electrodes (bipolar): MID on the middle of the biceps belly, END 1–3 cm along the fibres, REF on a neutral spot (bony elbow). Clean skin with alcohol, snap electrodes on before sticking. Single-use.
- Safety: laptop off mains (or USB isolator) whenever electrodes are on; desktop always needs an isolator. Our band runs on battery and streams over Bluetooth.
- Acquisition: ADC1 only (ADC2 is shared with the radio). RAW on GPIO34 (ADC1 ch6), ENV on GPIO35 (ch7), 12 dB attenuation, 12-bit. Continuous (DMA) mode at 20 kHz total (the chip's minimum), so 10 kHz per pin; averaged ×10 to RAW 1 kHz (above Nyquist for 500 Hz) and ×50 to ENV 200 Hz. Averaging also acts as an extra low-pass (boxcar) filter before downsampling.
- Frames (format v3): EMG RAW (type 4) = 50 samples per 50 ms (109 bytes); EMG ENV (type 5) ≈ 10 samples per 50 ms. Each stamped with its newest sample's board time.
- Why RAW too: own envelope (rectify + chosen low-pass) instead of the sensor's fixed 3.6 Hz one; fatigue via the falling median frequency; a check on ENV saturation.
- To check: the ESP32's usable input range at 12 dB (the top few hundred mV of 3.3 V are not reliable); the real ADC rate (measure like the PPG's 199.4 Hz).
- Ethics: the coursework outline requires speaking to the module leader before work with human participants or their sensitive data (self-experimentation with EMG/PPG).

### Session s03_emg_idle (35 s, Bluetooth, EMG wired but no electrodes)

- All five streams at once over Bluetooth, 0 lost frames (875 IMU, 701 PPG, 701 EMG RAW, 701 EMG ENV, 35 status), 0 bad reads, 0 dropped, 0 ADC overflows. About 86 notifications/s with no loss, so the NimBLE buffer limit was not hit.
- Measured rates on the board clock: IMU 100.000 Hz (gaps 9 985–10 017 µs: adding EMG did not disturb IMU timing), PPG 199.34 Hz, EMG RAW 1000.001 Hz, ENV 200.000 Hz (exactly 10 per frame in all 701 frames). The ADC's real rate matches the 20 kHz setting.
- Idle levels with nothing on the skin: RAW mean 2015 counts (mid-scale, as expected for Vs/2), SD 14 counts; ENV about 276 counts.
- The test actions are visible in the data: upper IMU shaken at 10–15 s (peak 467 °/s), wrist IMU at 16–20 s (534 °/s), finger on the pulse sensor at 21–28 s (IR 640 → 121 000 counts). Idle gyro noise ≈ 3 °/s peak.
- While the wrist was shaken, EMG RAW SD rose to 39 and ENV to 962 with no electrodes on: moving cables and floating inputs pick up interference (motion artefact). Afterwards the baseline settled higher (RAW 2076, ENV 400) and stayed there. Implications: electrodes must always be on during recording, and cables need strain relief.
- RAW at rest is mostly two steady tones at about 203 Hz and 399 Hz (64% of RAW power in the first 15 s); 50 Hz mains is only 0.1% (laptop on USB). Source not yet known (candidates: another part on the shared 3.3 V supply, such as the pulse sensor's LED pulses, or the radio). Check with electrodes on; narrow fixed tones can be notched out in analysis.

### Session s04_emg_squeeze (60 s, Bluetooth, electrodes on the biceps, laptop off mains)

- Protocol: arm still, rest about 10 s, then squeeze (isometric biceps contraction) about 5 s, repeated. Electrodes MID on the biceps belly, END along the fibres, REF on the elbow.
- Link: 0 lost frames of 1 501 IMU, 1 200 PPG, 1 200 EMG RAW, 1 200 ENV and 60 status. EMG RAW 1000.000 Hz, ENV 200.000 Hz, IMU 100.000 Hz. Stored in TimescaleDB (60 000 RAW and 12 000 ENV rows).
- Contractions found from ENV crossing 500 counts: 6.2–11.0 s, 20.7–27.8 s, 40.3–45.5 s, a short one at 50.9–51.9 s, and 55.4 s to the end. A single threshold "chatters" at the edges (several crossings within 0.5 s), so onset detection needs hysteresis or smoothing.
- Rest vs contraction: RAW SD 5–6 counts at rest vs 210–420 during contraction (signal-to-noise about 33 dB). ENV about 80 counts at rest.
- With electrodes on, the rest noise is lower than with nothing connected (SD 5.7 vs 14). The ~203/399 Hz tones are still there at rest (16% of the small rest power) but under 0.3% during contraction, so they don't affect muscle measurements. Mains 50 Hz: 0.6% at rest, about 2% during contraction.
- RAW median frequency during contraction: 77–79 Hz, in the normal range for surface EMG of the biceps. This is the baseline for fatigue (median frequency falls as a muscle tires).
- **ENV saturates:** it sits flat at 3 840–3 856 counts during every hard squeeze, so the effort level above that is lost. RAW stays mostly in range (one sample of 60 000 hit 0). Fix: turn the MyoWare GAIN screw down (direction checked live on the ENV bar; ENV gain = 200 × R / 1 kΩ; RAW gain is fixed at 200) until a maximum squeeze peaks at about 70% of range. A maximum squeeze (MVC, maximum voluntary contraction) can then be the reference for expressing curl effort as %MVC.
- The arm barely moved: upper IMU peaks of 30–50 °/s only at the start and end of each squeeze, while EMG stays high for the whole squeeze. EMG measures muscle effort that the IMUs cannot see (an isometric hold has no motion).
- Pulse sensor: **not on the arm in this session**, so it says nothing about the biceps. Its IR level still fell about 2.4% in each squeeze (correlation −0.77 with ENV), most likely the squeeze moving or pressing on the sensor. Lesson: pressure and movement alone shift the PPG level as much as a contraction might, so the PPG → activation test needs the isometric holds (no movement) to tell the two apart.

### Hardware change

- The second MAX30102 was damaged. Arm 0 (right) keeps the PPG and the EMG; arm 1 (left) has two IMUs only. No effect on faults #1–#5 (IMU-based) or the PPG → EMG activation model (both sensors on arm 0). Recorded in ADR-015.

### Board 2 bring-up

- Boards: board 1 = arm 0 (right), COM5, MAC 6c:c8:40:35:27:30. Board 2 = arm 1 (left), COM4, MAC 6c:c8:40:35:01:94 (ESP-NOW peers are addressed by MAC).
- Same firmware on both; `ARM_ID` picks the arm, and `HAS_PPG`/`HAS_EMG` (true on arm 0 only) make the pulse sensor and EMG optional, so board 2 doesn't stop at boot without them.
- I2C scan on board 2: one IMU at 0x68 on each bus, no 0x57 (expected). IMU test: both found, steady readings.
- s05_board2_usb (30 s over USB, every frame): IMU 3 004 readings at 100.000 Hz, gaps 9 990–10 010 µs, 0 lost of 751 IMU and 30 status frames, 0 bad reads.
- s06_board1_check (15 s, Bluetooth): board 1 unchanged after the edit: IMU 100 Hz, PPG 199.4 Hz, EMG 1000/200 Hz, 0 lost.
- **Accelerometer offsets:** at rest, |a| should be 1 g. Board 1: upper 0.896 g, wrist 0.996 g. Board 2: upper 1.029 g, wrist 0.866 g. Two of four sensors read 10–13% low, a typical factory offset for these MPU6050 modules. The error depends on orientation: board 1's upper IMU read 1.003 g in s03 but 0.896 g in s04, lying at a different angle. That is the sign of a per-axis offset/scale error, not a single gain error. Tilt from the accelerometer would be wrong by several degrees, so each IMU needs an accelerometer calibration (still in several orientations) before the angle-based fault rules. Gyro bias at rest is up to 2.3 °/s per axis, removed by averaging a still period at the start of each session.
- Shake tests (s07_shake_arm0, s07_shake_arm1, checked with `gateway/check_shake.py`): every IMU responds, upper/wrist labels correct on both boards, 0 lost. A hard shake reached about 1 060 °/s, past the ±1 000 °/s gyro range (curls stay well inside it).

### ESP-NOW between the bands

- Design: the left band (arm 1) sends every frame to the right band (arm 0) over ESP-NOW (unicast, Wi-Fi channel 1, station mode, never joins a network). The right band forwards them over Bluetooth unchanged. Frames already carry the arm number and per-arm sequence numbers, so the gateway needed no protocol change. Arm 1 runs no Bluetooth.
- One firmware for both boards: each board finds its arm from its factory Wi-Fi MAC address (table in `espnow_link.c`), so `ARM_ID` no longer has to be edited before flashing, which removed the risk of flashing the wrong arm number. An unknown board stops with its MAC in the log.
- Wi-Fi plus Bluetooth made the program 1.01 MB, over the default 1 MB app partition. Switched to ESP-IDF's "single app, large" table (1.5 MB, 31% free); the settings area (NVS) stays at the same address, so the Bluetooth bond survived.
- First 60 s run: 3.1% of frames lost on **both** arms (identical counts, same 170 ms worst gap), so the loss was on the Bluetooth link, not ESP-NOW. Cause: NimBLE had 12 send buffers; with about 112 notifications/s (up from 86) and the radio shared with Wi-Fi (coexistence time-slicing), bursts ran out of buffers, and `ble_link_send` failures were silently ignored. Fix: 48 buffers (`CONFIG_BT_NIMBLE_MSYS_1_BLOCK_COUNT`, about 9 KB of RAM), and failed sends now count in "dropped".
- After the fix: s08_espnow_test (60 s) and **s09_espnow_3min (180 s): 0 lost of about 20 000 frames** (arm 0: 4 526 IMU, 3 621 PPG, 3 621 EMG RAW, 3 621 ENV, 179 status; arm 1: 4 527 IMU, 181 status). Worst IMU gaps 10.04 ms (arm 0) and 10.01 ms (arm 1). Both arms 100.000 Hz.
- Arm 1's "dropped" counter showed 509 frames sent before arm 0 was running (while it was being flashed); it didn't grow during recording. Start-up order matters: start the right band first, or ignore early losses.
- Encryption: ESP-NOW with a primary master key (PMK, protects the local key) and a per-peer local master key (LMK, encrypts each frame with AES-CCMP). Keys are 16 random bytes each, in a git-ignored `secrets.h` (template: `secrets.example.h`), the same way the database password is kept out of git.
- Security tests (board 2 deliberately mis-built, 15 s each): wrong LMK: 0 of its frames accepted. No encryption (correct MAC, plain frames, i.e. a forged sender): 0 accepted. Arm 0's own streams were unaffected both times. Restored build: arm 1 back, 0 lost.
- Limits for the report: keys are fixed at build time (no key rotation); a stolen board gives up the keys (flash encryption is not enabled); replaying captured frames was not tested.
- Gateway: summaries are now per arm (each board has its own clock), e.g. `arm1_imu_rate_esp_clock`; the live line shows each arm.

### Clock sync (ADR-016)

- Method: arm 1 stamps each status frame (1 per second) with its send time; arm 0 stamps its arrival in the ESP-NOW receive callback and sends both in a sync frame (type 6, format v4). The laptop keeps the least-delayed pair per 10 s window and fits arm 0 time = arm 1 time + offset + drift × arm 1 time (`gateway/clock_sync.py`, 3 tests).
- s10_sync_check (183 s, both arms): 0 lost, 0 dropped, 183 sync pairs. Drift between the two boards −3.5 ppm (0.21 ms per minute). Fit spread 61 µs rms; typical extra delay of a pair above the line 1.1 ms.
- The board-vs-laptop "clock error" figures from earlier sessions (−187, +191, −464, +548 ppm) were noise from Bluetooth arrival jitter: board-to-board over ESP-NOW the drift is only a few ppm.
- Laptop-arrival alignment (anchoring each arm to its own least-delayed Bluetooth arrival) differed from the ESP-NOW fit by 5.35 ms in s10, and can't follow drift. Physical check still to do: tap test (both bands tapped together; `clock_sync --taps`).
- A first attempt showed a 54 s stall with nothing arriving from either arm (no lost sequence numbers, no restart). Board 1's log showed NimBLE printing three "info" lines per notification (~110/s), more than the 115 200-baud console can carry, which can block the sender. NimBLE logging set to warnings; the 183 s run afterwards was clean. The stall's cause is not fully proven (a Windows Bluetooth pause is also possible).
- Limitation: the smallest one-way ESP-NOW delay stays in the offset (one-way messages can't measure it); it is well under 1 ms, under a tenth of the 10 ms IMU period.
- s11_shake_both (after rehousing): 0 lost on both arms; drift −3.1 ppm, spread 16 µs. Board counters in the summary now count only what happened during the recording (they run from power-on).
- **Tap test s12: the method was too coarse, not the sync.** 15 taps; synced median |difference| 6.4 ms (worst 26 ms), laptop-only 10.8 ms. The sync fit itself was tight (spread 10 µs, drift −2.0 ppm). The cause: a tap lasts less than one 10 ms reading (one reading at 4–6 g, its neighbours near 1 g), and the two boards read about 4 ms out of step, so a tap's time is only known to about ±5 ms. Interpolating a peak needs a peak spread over several readings. The wrist IMUs (on cables) didn't feel the taps at all.
- Fix, as the spec says: **cross-correlation of smooth motion**. With the housings taped together, every point of the rigid pair turns at the same angular velocity, so both upper gyros see the same smooth turn-rate curve. `clock_sync --motion` cross-correlates it on a 1 ms grid in 5 s windows, with a parabola on the correlation peak; on simulated data with the arms reading 4 ms apart it recovers a known lag to about 20 µs (3 tests). Re-test recording to do.

### Curl sessions
- Protocol per session (`data/labels/TEMPLATE.yaml`, one YAML log per session written before recording): double wrist tap, on-arm pose calibration (5 poses, 5 s each), MVC (EMG sessions), 3 calibration reps, set A (8 strict), set B (8 with scripted faults), 30 s isometric hold at 90°, double tap. Block names spoken aloud on the video.
- **Limitation (activation model):** graded isometric holds at 0–100 % load were not feasible with the weights available. EMG sessions have one isometric hold at the working load (5 kg) plus the MVC, so the PPG–activation relationship is tested at two effort levels plus the dynamic curls, not as a full load–response curve.
- **Accelerometer calibration** (`analysis/calibration.py`, s14_calib six-face recording): per IMU, offset and scale per axis fitted by least squares so every still pose reads 1 g (7–9 poses each, 4–5 of 6 axis directions covered). Checked on **independent** still moments in s15_curl_1 (12–18 per IMU): rms error of |a| before → after: arm0 upper 0.147 → 0.001 g, arm0 wrist 0.049 → 0.030 g, arm1 upper 0.025 → 0.002 g, arm1 wrist 0.097 → 0.012 g. Arm 0 wrist improves least (its fit has the fewest axis directions); a longer six-face recording would help.
- s15_curl_1: no tap was filmed, so the video was aligned to the recording from the 5 calibration poses (video = recording + 16 s, all 5 within 1 s); the MVC was done as three bursts of maximal pushes; the load was a backpack.
- s15_curl_2 (419 s): **0.06 % lost** on both arms (board 1's Bluetooth no longer backed up), no bad reads, no sensor resets. IMU and PPG good; the PPG IR dips clearly with the reps. **EMG not usable:** RAW sat flat at its mid-level (rms about 4 counts) for the whole session, with only about 15 isolated spikes (contact or cable knocks), and no muscle bursts in the MVC or the sets (session 1 showed clear bursts). The electrodes were most likely not making contact (an electrode or the cable off, or dry gel). So session 2 counts for faults and IMU work but not for the activation model.

### Fault rules and their evaluation (`analysis/faults.py`, `analysis/evaluate_faults.py`)
- **Labelled data.** Six unloaded fault sessions (s15_fault_1 to 5b; each: poses, 3 calibration reps, then normal and fault reps alternating, every fault named aloud before the rep) = **development set**, 48 labelled reps; thresholds were chosen on these only. The two loaded sessions (s15_curl_1/2, 5 kg, faults scripted into set B) = **held-out test**, 31 labelled reps. Labels come from the spoken commentary (offline speech-to-text) lined up with the video; the video-to-recording offset per session from the clap pairs and the pose-hold onsets (YAML `video_offset_s`).
- **Same code as live.** The evaluation feeds each recording through the replay's angle tracker → rep finder → rules, and takes as calibration the first 3 reps after the calibration cue, exactly as the live coach must (taking the reps picked out from the video instead gives identical numbers).
- **Rules (personalised, ADR-007):** drift = upper arm forward > calibration + 30°; swing = the same with a lift under 0.8 s; partial = the hand rises < 0.80 of the calibration rise; fast lowering = lowering < 0.45 s and < half the calibration lowering; asymmetry = one arm starts > 0.25 s after the other (named for the later arm). One label per rep by priority: swing > drift > asymmetry > partial > fast lowering.
- **What changed while tuning, and why (development set only):**
  - Partial: the elbow bend at the top did **not** separate partial reps (partial 111–129° vs normal 107–126°). On a full curl the upper arm also comes 20–48° forward at the top; on the partials it stayed back (3–13°). So the rule uses the forearm's rise against gravity (elbow bend + upper-arm angle = how high the hand got): partials 0.65–0.79 of calibration, normals ≥ 0.82. Partial recall 1/4 → 4/4.
  - Drift margin 25 → 30°: a normal rep in the partial session reached +27°.
  - Asymmetry: the range-difference test was dropped (normal reps differed between arms by up to 33° in the partial session, because the calibration reps weren't representative), leaving the start-lag test, lowered 0.35 → 0.25 s (faulty arm 0.27–0.32 s late in the asymmetry sessions).
- **Results.** Development: **83 %** (40/48) correct; drift 4/4, swing 4/4, partial 4/4, fast lowering 3/4, normal 22/24. Held-out loaded: **77 %** (24/31); drift 3/4 (the 4th called swing: right arm lift 0.39 s), partial 2/2, normal 18/22. Figure: `data/processed/fault_confusion.png`; per-rep table: `data/processed/fault_eval.csv`.
- **Honest weak spot: asymmetry** (dev 3/8, test 1/3). The filmed asymmetry reps were one-sided versions of other faults (one arm late, partial, drifting forward, drifting sideways). Two of them are named as the one-arm fault on the correct arm (drift right, partial left), which we count as wrong in the matrix but is arguably more useful feedback. Sideways drift can't be seen: the upper-arm angle is measured in the forward plane only. Four normal reps start > 0.25 s apart (false asymmetry alarms).
- Label review (author on the video): drift session 2:07.7 is a drift rep and fast-lowering session 2:07.4 is a fast-lowering rep (the rule misses it: the IMU measured 0.7 s lowering, above the 0.45 s limit). In s15_curl_2 both asymmetry reps had the right arm leading and the left lagging, so both are now labelled asymmetry_left (the label names the late arm). After the review: development **83 %**, held-out loaded **81 %** (25/31), fatigued 88 %; pose-free calibration 73 % / 81 % / 100 %. The IMU still disagrees on s15_curl_2 6:26.2 (right arm started 0.40 s after the left).
- **Data fusion pays off (sensor level).** Same rules, same reps, angles from the accelerometer alone (2 Hz causal low-pass, the earlier stand-in) instead of the complementary filter (gyro + accelerometer): development 69 % vs **83 %**, held-out 68 % vs **77 %**. Biggest difference: swing 0/4 vs 4/4 (the low-pass smooths away the quick throw of the upper arm, so it never looks far enough forward) and loaded drift 1/4 vs 3/4. Caveat: the thresholds were chosen with the filter on, which favours it somewhat. Reproduce: swap `ComplementaryGravity` for `GravityEstimate` in `AngleTracker` and run `analysis.evaluate_faults`.

### Live coach (`gateway/live_coach.py`)
- Same angle → rep → rule code as the replay; new is only the live plumbing: frames go through the recorder's `Session` (clock unwrapping, loss counting, and the session is saved for later labelling); the left board's clock is linked live from the sync frames (smallest arrival-minus-sent gap of the last 20 pairs, as in lesson 20; drift ignored, ~0.2 ms/min); the pose calibration is timed by the voice (each pose marked after the words finish + 1 s to move, 5 s hold, stillest second used).
- **Check:** a recorded session (s15_fault_2_swing) fed frame by frame through the live path gives the same 8 cues, in the same order, as the replay.

### Fatigue, fault #6 (`analysis/fatigue.py`) — decision-level fusion
- Two votes from different sensors: **IMU "slowing"** (median lift time of a set's last 3 clean reps ≥ 20 % longer than its first 3: velocity loss, the standard sign of fatigue) and **PPG "heart"** (heart rate in the still 8 s after a set ≥ 15 bpm above resting). Either vote raises the cue (missing fatigue risks injury; a false alarm costs a rest), and the cue says which.
- Faulty reps are left out of the slowing vote: in the swing session, thrown first reps made the set look 83 % "slower".
- **Heart rate from the biceps PPG is unreliable.** Spectral peak estimates jumped 48–96 bpm with the arm still; autocorrelation is steadier (59–75 bpm in a normal session's still windows) and now refuses readings whose beat-to-beat similarity is under 0.3, but most windows fail that check. A fingertip or wrist PPG would be needed for a dependable heart vote. State this as a limitation.
- **The fatigue session** (s15_fault_6_fatigue: fatigued before recording, 3 calibration reps + 8 reps, all clean form): lift slowing −9 %, heart rate not readable → **not flagged (a miss)**. IMU and EMG markers didn't separate it from fresh sessions either (EMG median frequency 75 Hz vs 68 Hz fresh, tremor and rep time no different), because there's no fresh-to-fatigued change within the recording to measure. **No false fatigue alarms** in the 11 other sets. One session can't validate the rule: say so plainly.
- Fault rules on the 8 fatigued clean-form reps: 7/8 called normal, 1 fast-lowering false alarm.

### Activation model (`analysis/activation.py`) — feature-level fusion
- EMG is the teacher only. Answer to learn: EMG envelope ÷ its median in that session's calibration reps (reference voluntary contraction; electrode placement changes between sessions, and only one session had an MVC). 8 sessions with working EMG, 2 599 one-second windows (0.5 s apart, past data only, so it could run live).
- Features: PPG (infrared and red level relative to the previous 10 s, their slope over the second, the pulse-band wobble) and IMU (elbow angle, elbow speed, upper-arm angle, wrist jolt).
- **Test: leave one session out** (train on 7, predict the unseen 8th). Median over the 8 sessions, boosted trees: PPG only r = 0.52, R² = −0.08; IMU only r = 0.74, R² = 0.18; **PPG + IMU r = 0.74, R² = 0.14**; always guessing the mean R² = −0.08. Linear model: fusion helps (R² 0.03 IMU only → 0.11 both).
- Honest reading: the estimates follow the shape of activation well (r ≈ 0.75) but the level is often off between sessions (R² low, negative for two). The PPG carries some activation information on its own (r = 0.52) but adds little on top of the IMU. Where it should matter is static effort the IMU can't see: in the MVC pushes of s15_curl_1 (100–200 s) the EMG is high and both estimates stay low, so not yet.
- Two feature versions were tried (PPG level against the session's resting level, then against the previous 10 s); more tries against the same held-out sessions would quietly fit them, so tuning stopped there.
- Files: `data/processed/activation_model.png` (figure), `activation_scores.csv`, `activation_windows.csv`, `activation_model.joblib` (fitted on all 8 sessions).

### Numbers added (for the final report)
- **Fault results re-run on current labels (same code as live, live-style calibration).** Complementary filter: development 40/48 = 83 % (95 % Wilson CI 70–91 %), held-out loaded 25/31 = 81 % (64–91 %), fatigued clean form 7/8 = 88 % (53–98 %). Accelerometer only: 33/48 = 69 % (55–80 %), 22/31 = 71 % (53–84 %), 1/8 = 12 %. **These replace the older 77 % / 68 % ablation figures** (computed before the label review).
- Per class, filter vs accelerometer only: swing 4/4 vs 0/4; loaded drift 3/4 vs 1/4; development normal 22/24 vs 19/24; partial 4/4 vs 3/4 (dev), 2/2 vs 1/2 (loaded); fast lowering 3/4 vs 4/4; asymmetry 3/8 both (dev), 2/3 both (loaded).
- **Paired test** over all 87 labelled reps: filter right and accelerometer-only wrong on 18 reps, the reverse on 2; exact McNemar p = 0.0004. Sensor-level fusion improves fault detection beyond chance, on the same reps.
- **Curl motion spectrum** (wrist |gyro|, Welch, s15_curl_1/2): 95 % of power below 3.0–5.6 Hz, 99 % below 6.4–14.5 Hz, under 0.7 % above 20 Hz. So 100 Hz sampling (Nyquist 50 Hz) with the ≈44 Hz on-chip low-pass leaves a wide margin; 50 Hz sampling would also have worked, 100 Hz kept for rep timing (10 ms resolution on 0.4–2 s phases).
- **Session size:** s15_curl_2 (419 s, both arms, with EMG) = 4.8 MB of Parquet; rows: IMU 83 836, PPG 83 463, EMG RAW 419 200, ENV 83 840, status 835. Without EMG (the product), about 400 rows/s for two arms.
- **Live end-set call:** now needs at least 6 reps (it fired at rep 4 in a demo replay: too early to trust). Decision-level actions (end-set call, rest timer, next load, estimated RPE) are implemented and shown with their reasons, **not validated** against ground truth.
- **Not done:** battery life not measured; the C port of the fault rules to the band was not done (edge processing stays the design, ADR-005).
