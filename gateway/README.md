# gateway

The **gateway role**: receives BLE data from the master band and bridges it to storage and the API. Today a Python program on a laptop (`bleak`); later, the Android app fills the same role.

Planned components (M1 → M3): BLE client → TimescaleDB → FastAPI (JWT, athlete/coach roles, share grants) → Grafana (live) + Streamlit (session app).
