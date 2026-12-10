# Data card: curl-band sessions

## Participants and consent
**Single participant: the author, recording themselves, with their own consent.** No other person appears in or contributed to the data. The pulse (PPG) and muscle (EMG) signals count as health data under UK GDPR Article 9, even without a name attached. The files therefore hold only sensor readings, counters and timestamps: no names, no faces, no video. Videos used for labelling stay on the author's machine, are gitignored and never committed. EMG was recorded only on battery power, with the laptop off mains.

## What was recorded
- **29 sessions over six days**, about 55 minutes of recording in total.
- Purposes: link tests, two-board sync tests, accelerometer calibration, two loaded curl sessions, seven scripted-fault sessions (including one fatigue session) and three live-coach tests.
- Each session's folder name in `data/raw/` says what it was for (link or sync test, calibration, curl session, scripted fault, live-coach test). Each labelled session has a YAML log in `data/labels/`, written before recording, with rep times and labels added afterwards.

| Stream | Sensor | Where | Rate | File |
|---|---|---|---|---|
| IMU | 2 × MPU6050 per arm (upper arm, wrist) | both arms | 100 Hz | `imu.parquet` |
| PPG | MAX30102, red + infrared | right biceps | 200 Hz | `ppg.parquet` |
| EMG raw / envelope | MyoWare 2.0 | right biceps | 1 kHz / 200 Hz | `emg_raw.parquet`, `emg_env.parquet` |
| Status | board counters (bad reads, dropped, resets) | both | 1 Hz | `status.parquet` |
| Sync | left-band send time, right-band arrival time | both | 1 Hz | `sync.parquet` |

## Format
`data/raw/<session>/` holds one Parquet file per stream plus `meta.json` (format version, sensor scales, nominal rates, start time, link summary).
- **Raw counts are stored losslessly.** Accelerometer: 8192 LSB per g. Gyro: 32.8 LSB per °/s.
- **IMU rows:** `arm, seq, t_us, upper_ok, wrist_ok, upper_ax..gz, wrist_ax..gz, host_t`. `t_us` is the board clock in µs, unwrapped. `host_t` is the laptop arrival time.
- **Batched rows (PPG, EMG):** `t_batch_us` (newest sample's board time), `idx`, `n`. A sample's time is `t_batch_us − (n − 1 − idx) × period`.
- The same sessions are also stored in TimescaleDB (`gateway/schema.sql`) for queries.

## Labels
- 87 reps are labelled: 48 unloaded scripted-fault reps (the development set), 31 loaded reps (held-out) and 8 fatigued clean-form reps.
- Labels come from the author's spoken commentary, transcribed offline and aligned using clap pairs, then reviewed on video by the author.

## Known issues
- Session s15_curl_2 has no usable EMG (the electrodes lost contact).
- The left arm has no PPG (the sensor was damaged).
- Heart rate from the biceps PPG is mostly unreadable.
- Session s00 uses an older frame format and is not stored in the database.
