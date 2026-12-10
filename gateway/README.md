# gateway

The **gateway role**: receives BLE data from the master band and bridges it to storage and the API. Today a Python program on a laptop (`bleak`); later, the Android app fills the same role.

Components: BLE/USB recorders → TimescaleDB; `server.py` (FastAPI + WebSocket: passphrase sign-in, laptop-only, expiring read-only share links) → the web app in `app/`; `live_service.py` runs the live coach for the app (bands or a demo replay); `fusion.py` holds the decision-level actions (end-of-set call, heart-rate rest timer, next load, estimated RPE).

## Commands

| What | Command |
|---|---|
| Start the database (once per boot; Docker Desktop must be running) | `docker compose up -d` |
| Record over Bluetooth (also stores in the database) | `uv run python -m gateway.record_ble --session NAME --name arm-0 --seconds 120` |
| Record over USB | `uv run python -m gateway.record_usb --session NAME --port COM5 --seconds 120` |
| Store saved sessions in the database | `uv run python -m gateway.store --all` |
| See which IMU is moving (all four, over Bluetooth; `--port COM4` for one board over USB) | `uv run python -m gateway.live_view` |
| **Coach live** ("Calibration": arms hanging still, 3 clean curls; "Start set": fault cues; also records the session) | `uv run python -m gateway.live_coach --session s16_live_2` (add `--say states` to hear lifting/lowering, `--poses` for the old pose routine, `--no-record` to not save) |
| Replay a session as if live and hear the fault cues (beep + spoken; `--say states` for rep states) (video times, so play the video alongside) | `uv run python -m gateway.coach s15_curl_2 --from 5:15` |
| Train and test the activation model (PPG + IMU → EMG-scaled activation; leave one session out; `--save` keeps the model) | `uv run python -m analysis.activation` |
| Score the fault rules on every labelled session (confusion matrices, per-rep table, figure) | `uv run python -m analysis.evaluate_faults --plot` |
| Check the speakers: a test line and every beep pattern | `uv run python -m gateway.speaker` |
| Check a shake test (each IMU alive, labelled right, 1 g at rest; `--arm 0/1` for two-arm sessions) | `uv run python -m gateway.check_shake SESSION` |
| Fit the clocks between the arms (add `--taps` for a tap recording) | `uv run python -m gateway.clock_sync SESSION` |
| **Run the Spotter web app** (API + live coach + built app on http://127.0.0.1:8765; first open asks you to set a passphrase; opens the browser, `--dev` to skip that) | `uv run python -m gateway.server` |
| Put the recorded, labelled sessions into the app's training log (scripted sessions tagged as tests; `--redo` to rebuild) | `uv run python -m gateway.import_history` |
| Open a SQL prompt | `docker compose exec db psql -U curl -d curlbands` |

First time only: copy `.env.example` to `.env` and choose a password.
