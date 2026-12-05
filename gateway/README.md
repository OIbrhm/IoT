# gateway

The **gateway role**: receives BLE data from the master band and bridges it to storage and the API. Today a Python program on a laptop (`bleak`); later, the Android app fills the same role.

Planned components (M1 → M3): BLE client → TimescaleDB → FastAPI (JWT, athlete/coach roles, share grants) → Grafana (live) + Streamlit (session app).

## Commands

| What | Command |
|---|---|
| Start the database (once per boot; Docker Desktop must be running) | `docker compose up -d` |
| Record over Bluetooth (also stores in the database) | `uv run python -m gateway.record_ble --session NAME --name arm-0 --seconds 120` |
| Record over USB | `uv run python -m gateway.record_usb --session NAME --port COM5 --seconds 120` |
| Store saved sessions in the database | `uv run python -m gateway.store --all` |
| See which IMU is moving | `uv run python -m gateway.live_view --port COM5` |
| Open a SQL prompt | `docker compose exec db psql -U curl -d curlbands` |

First time only: copy `.env.example` to `.env` and choose a password.
