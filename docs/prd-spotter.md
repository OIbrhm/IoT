# PRD: Spotter

Spotter is the app for the curl bands. You log your workout as usual, and for curls you can switch on **Spot this set**: the bands watch your form, cue faults as they happen, and use the fused sensor readings to decide when to end a set, how long to rest and what to lift next.

Agreed with the author in a grilling session on 10 Dec 2026. Decisions here are settled unless the author reopens them.

## 1. Problem and goal

- Lifters training alone get no feedback on form. The curl's common faults (elbow drift, swinging, partial range, fast lowering, one arm lagging, form breaking down with fatigue) are hard to see in yourself.
- The bands already detect these live on the laptop (`gateway/live_coach.py`), but only from a terminal, with spoken cues and printed text.
- **Goal:** a user-facing app that turns the live system into something a lifter would use: start a session, calibrate, get cues, see the decisions the fused sensors make, review the session afterwards and track progress.

## 2. Users

- **Athlete** (primary): one person, the band wearer. Logs workouts, runs live sessions, reviews them.
- **Coach** (read-only, secondary): sees one session through a share link the athlete creates, can't change anything, loses access when the link expires or is revoked.
- Full coach accounts, programmes and multi-athlete views are out of scope (Next steps).

## 3. Scope

### Built tonight (the laptop version, fully working)
A responsive web app served by the laptop gateway and opened in the laptop's browser. Dark and light mode; kg only.

### Prototype only (looks-like, not built)
A phone app with 7 screens: Today, Live session (calibration → set → rest), Debrief, History, Progress, Fault guide, Settings. Long term the phone replaces the laptop: the bands connect to the phone over Bluetooth and the app is installed from Google Play. No QR pairing. This is a report Next-steps item.

### Out of scope
- Paying for anything (services, fonts, hosting). Everything is free and open-licence.
- Cloud hosting / a relay server (Next steps: lets the app work across any network).
- Coach accounts, training plans, units other than kg.
- ElevenLabs voice (tomorrow; Settings has the hook).

## 4. Architecture

```
bands --Bluetooth (LESC)--> laptop gateway (Python)
                              |- live coach: angles, reps, fault rules, fatigue, activation (existing, tested)
                              |- fusion actions: end set, rest timer, next load, estimated RPE (new)
                              |- FastAPI server: REST + WebSocket, serves the app
                              '- TimescaleDB: raw readings (existing) + workouts, sets, reps, verdicts, shares (new)
browser (laptop) <--WebSocket / REST (localhost)-- gateway
```

- The gateway is the hub (edge gateway pattern). The coaching code is reused, not rewritten.
- The app starts and stops sessions; the gateway connects to the bands, records (Parquet + database, as now) and coaches.
- The terminal tools (`gateway.live_coach`, `gateway.coach`) keep working unchanged for data collection.
- **Cues:** the browser plays them (Web Audio beeps in the existing patterns + speech). If no browser is connected, the Python speaker plays them, as now.
- **Network:** the server listens on the laptop only (127.0.0.1). It opens to the local network only while a share link is active. Works on any Wi-Fi, or none, because the phone isn't needed tonight.

## 5. Features

### 5.1 Today and workout logging
- Week strip: done (green), today (gold), missed (red), future (grey), as in the reference design.
- Start a workout: pick exercises from a short list (curl variants, squat, bench, deadlift, row, press…) or type your own. **Repeat last workout** copies the previous one.
- Per set: weight (kg), reps, RPE (1–10, half steps), note.
- **Spot this set** (curl variants only, since only curls are validated): starts band tracking for that set. Reps fill in from the bands; the form verdict, the fusion decisions and the estimated RPE appear beside the set.

### 5.2 Live session (Spot this set)
1. **Bands**: both arms streaming, clock link, frames lost, battery/health from the status frames. Start is disabled until both are ready.
2. **Calibration**: "Calibration. Arms by your sides, hold still, then three clean reps." The screen shows: still moment found per arm, then curls counted together ("one, two"), then "Calibrated. Start set." Then it shows the baseline it captured (hand rise, elbow drift, lift and lowering times) with **Redo calibration** if it looks wrong.
3. **Set**: live rep counter per arm; each rep appears with its verdict. Faults beep (right arm high, left arm low, existing patterns) and are named.
4. **Fusion strip** (always visible during a set): each input's state and the decision it feeds:
   - Angles (gyro + accelerometer, complementary filter) → form verdict
   - Tempo (rep speed vs the first reps) → fatigue vote and next load
   - Heart rate (PPG) → fatigue vote and rest timer
   - Effort (PPG + IMU activation model, beta) → one vote for End set
5. **End set call**: when activation falls, reps slow down, and swing or drift appears, it cues "Last rep, rack it". Activation alone never triggers it (the model is weak); it is one vote among three.
6. **Set end**: 8 s with no rep. Set summary: reps, faults per arm, fatigue verdict and why.
7. **Rest timer** driven by heart rate: "Go" when heart rate is back within rest + 20 bpm, or after 3 min at most. Shows the current heart rate and its trend.
8. **Next load suggestion**: +1 kg / same / −1 kg, from rep speed loss and the fatigue votes, with the reason.
9. **Estimated RPE** (stretch): from rep speed loss (velocity-based training: speed loss → reps in reserve → RPE) plus heart-rate rise. Shown beside your logged RPE ("you said 8, the bands say 7.5"). Your logged RPEs are stored, so they can train a model later.
10. Every action shows **why** it fired, e.g. "heart rate 128 bpm → keep resting", "speed −24 % + swing → end set".

### 5.3 Debrief (after each workout)
- Every set; for spotted sets, every rep with its verdict, per arm.
- Faults by arm, fatigue verdict, rest times, load suggestions, muscle effort per set (marked beta, with one line on its accuracy).
- **Relabel**: tap a rep to change its verdict ("that wasn't drift"). Stored as the athlete's label next to the coach's; becomes new labelled data.

### 5.4 History
- Past workouts, newest first; spotted sets marked. Includes the recorded sessions (s15_*, s16_*) imported by replaying them through the coach; scripted-fault sessions are tagged **test session**.

### 5.5 Progress
- Fault rate per session over time, range of motion (hand rise) and tempo trends, top curl weight.

### 5.6 Fault guide
- Each fault: what it is, why it matters, how to fix it, and its beep (playable).

### 5.7 Settings
- Cue mode (faults / every rep / silent), cues from browser or laptop, resting heart rate (or measure it), theme (dark / light), voice (ElevenLabs hook, inactive tonight), passphrase change.

### 5.8 Demo mode
- Replays a recorded session (s16_live_2) through the live screen in real time, without the bands: calibration, cues, fusion strip, rest timer. For the video and for marking.

### 5.9 Sharing (first to cut if time is short)
- **Share link**: random token, expiry, revocable, read-only, one session, access checked in the database. Only reachable on the same network while the laptop is on (stated limitation).
- **Export debrief**: one self-contained HTML file to send to anyone.

## 6. Security and privacy

- Health data (PPG, EMG, heart rate) is special-category data under UK GDPR Article 9; the data is from one participant, the author, with their own consent.
- Passphrase set on first run (hashed); a signed session token in an HTTP-only cookie, remembered for 30 days.
- Server bound to 127.0.0.1; opened to the local network only while a share link is active.
- Share links: random 128-bit tokens, expiry, revocable, read-only, scoped to one session.
- Existing: Bluetooth LE Secure Connections with bonding; ESP-NOW encrypted between bands; database password in a git-ignored `.env`.
- Plain HTTP on localhost; HTTPS is a Next step (needed once the phone or a cloud relay talks to it).

## 7. Data (TimescaleDB, new tables next to the raw readings)

| Table | Holds |
|---|---|
| `workouts` | id, date, name, notes, is_test, source session ids |
| `workout_sets` | workout, exercise, order, weight_kg, reps, rpe, note, spotted, session_id, estimated_rpe |
| `reps` | session, arm, number, start/top/end times, top angle, hand rise, upper-arm drift, lift and lowering times |
| `rep_verdicts` | rep pair, coach faults, main fault, athlete label |
| `set_results` | set, fatigue verdict and reasons, heart rate, rest seconds, load suggestion, effort (beta), actions fired |
| `app_settings` | passphrase hash, cue mode, rest heart rate, theme |
| `share_links` | token hash, workout, expiry, revoked |

Why TimescaleDB: one store for the time series and the app's records, SQL joins between them, already running and tested. The trade-offs (vs JSON files, SQLite, a document store, a cloud database) go in a lesson and the report.

## 8. Design

- Strong inspiration from the workout tracking app in `docs/Workout tracking app design/`: dark, gradient headers on main pages (three colours #2478b8, #c2564b, #e5b986, positions rotated per page), flat sub-pages, 4/14 px asymmetric corners on main cards, square chips and rows, Archivo body text, Martian Mono labels and figures, the week strip colours.
- **Change:** main titles in an elegant, regal serif (Cormorant Garamond at 600–700 or Gloock; picked by setting both).
- **Never** a smaller subtitle above or below a title.
- Light mode designed too, not just inverted.
- Phone layout designed (prototype); desktop layout built.

## 9. Success criteria

- A full session runs from the app with the bands: start → calibration → sets with cues → fusion actions → debrief, saved to the database.
- Demo mode runs the same flow without the bands.
- History and Progress show the imported sessions.
- Every fusion action shows its inputs and reason.
- Tests pass for the new server code and the fusion rules; the existing 78 still pass.
- Nothing paid for.

## 10. Next steps (for the report)

1. Phone app (prototype designed): bands connect straight to the phone over Bluetooth; Google Play install; vibration cues.
2. Cloud relay / hosting with HTTPS so the app works across any network.
3. Coach accounts with per-session or date-range grants (Postgres row-level security).
4. Training plans and programmes.
5. RPE model trained on logged RPEs; activation model retrained on more EMG data.
6. On-band haptics (motors returned faulty).
7. ElevenLabs custom coach voice.
