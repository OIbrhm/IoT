# ADR-001: One ESP32 per arm, linked by ESP-NOW

- **Status:** Proposed (draft)
- **Date:** 2026-11-17

## Context
Four MPU6050s (two addresses available: 0x68/0x69) and two MAX30102s (fixed 0x57) must be read. A single central board would need ~1.5 m of I²C wiring across the back, and I²C is designed for on-board distances: cable capacitance degrades edges, and moving cables make it worse. A multiplexer would also serialise reads of all four IMUs, adding inter-sensor skew of 15–20 % of a 10 ms sample period, which directly corrupts inter-arm timing.

## Decision
One ESP32 per arm. Each board reads its own upper-arm IMU (0x68), wrist IMU (0x69) and biceps PPG (0x57) on one short I²C bus, and drives its own motor. Boards communicate over encrypted **ESP-NOW**; the master forwards combined data to the gateway over BLE.

## Consequences
- No long I²C runs, no multiplexer, no address conflicts.
- One-arm-first development: build board A, then clone it.
- Inter-arm analysis becomes a **clock synchronisation** problem between two boards (follower timestamps must be mapped onto the master's clock).
- Two batteries to manage.

## Alternatives considered
- Single ESP32 + TCA9548A multiplexer: long cables, sequential-read skew.
- Single ESP32 using both hardware I²C buses: removes the multiplexer but keeps the long cables.
- Arduino Mega for one arm: no wireless, 5 V logic, physically too large.
