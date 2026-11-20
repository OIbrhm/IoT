# ADR-002: ESP-IDF with self-written register-level drivers

- **Status:** Proposed (draft)
- **Date:** 2026-11-17

## Context
Firmware needs deterministic fixed-rate sampling, BLE, ESP-NOW and concurrent tasks. The project is also a learning exercise, and the report rewards technical depth.

## Decision
Use Espressif's native **ESP-IDF** (official VS Code extension + `idf.py`), using FreeRTOS directly. Write the **MPU6050 and MAX30102 drivers from their datasheets** at register level.

## Consequences
- Full control of timing, peripherals and the Bluetooth stack (NimBLE).
- Industry-standard toolchain.
- Slower start than Arduino. **Fallback rule:** if a driver costs more than one day, switch that chip to an existing component (e.g. esp-idf-lib) and record it in a new ADR.

## Alternatives considered
- Arduino framework on PlatformIO: faster start, less control and depth.
- PlatformIO with `framework = espidf`: its ESP-IDF version lags upstream.
