# ADR-010: Gateway, storage and interfaces

- **Status:** Proposed (draft)
- **Date:** 2026-11-17

## Context
The handbook requires automated storage and/or API publishing plus basic time-series analysis. The long-term product is an Android app with coach sharing.

## Decision
- **Gateway role:** today a Python program on a laptop (`bleak` BLE client); later the Android app. The bands are unaware of which device fills the role.
- **Storage:** **TimescaleDB** (PostgreSQL + time-series). Sensor data, users, sessions and share grants in one database.
- **API:** **FastAPI** (REST + WebSocket): the single backend for all clients.
- **Interfaces:** **Grafana** for live signals (development and demo); **Streamlit** session app (athlete flow + coach view) via the API.
- **Segmentation:** reps and sets detected automatically, with manual override in the session app.
- **Data in the repo:** per-session Parquet + `DATASET.md` data card.

## Consequences
- The Android app later reuses the same API unchanged.
- PostgreSQL row-level security can enforce sharing rules (ADR-011).

## Alternatives considered
- InfluxDB: purpose-built for time-series, but separate from relational user/sharing data.
- Wi-Fi/MQTT from the bands directly: not the protocol the phone app will use.
