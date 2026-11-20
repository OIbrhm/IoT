# IoT
The codebase for my personal IoT module submission

Wearable bands that combine **IMU kinematics** and **PPG muscle-perfusion** signals to assess form and fatigue during single-joint arm exercises (starting with the standing dumbbell curl), with on-device haptic form cues.

## Repository layout

| Folder | Contents |
|---|---|
| [`firmware/`](firmware/) | ESP-IDF project for the ESP32 bands (drivers, sampling, edge logic, BLE / ESP-NOW) |
| [`tools/cv/`](tools/cv/) | Computer-vision pipeline: pose → joint angles → synthetic IMU (emulation) → validation |
| [`analysis/`](analysis/) | Signal-processing reference implementations (Python) + notebooks |
| [`gateway/`](gateway/) | BLE gateway → TimescaleDB → FastAPI; Streamlit session app |
| [`data/`](data/) | Session data (Parquet) + data card. **No video, ever.** |
| [`docs/`](docs/) | Architecture Decision Records, report notes, UI notes, timeline |

## Setup (Windows)

```powershell
# 1. Install uv (Python package/project manager)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# 2. From the repo root: install Python 3.12 + all dependencies
uv python install 3.12
uv sync

# 3. Enable the git pre-commit hooks
uv run pre-commit install

# 4. Check everything works
uv run ruff check .
uv run pytest
```

Firmware toolchain setup: see [`firmware/README.md`](firmware/README.md).
