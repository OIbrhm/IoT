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
