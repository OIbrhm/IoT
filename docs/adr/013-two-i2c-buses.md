# ADR-013: Two I²C buses on each board

- **Status:** Proposed (draft)
- **Date:** 2026-12-05
- **Changes:** ADR-001 ("one short I²C bus" per board). The rest of ADR-001 stands.

## Context
Each board reads two MPU6050s and one MAX30102. ADR-001 planned one shared bus. During wiring (3 Dec), the wrist IMU was put on its own pins. The classic ESP32 has two hardware I²C controllers, so this costs no extra parts.

The wrist cable is the longest and moves the most. In session s00 (5 Dec) it pulled out during jerky movement. That caused a run of failed reads and a power glitch that reset every sensor.

## Decision
- **Bus 0:** wrist IMU only. GPIO19 = SDA, GPIO21 = SCL.
- **Bus 1:** upper-arm IMU and PPG. GPIO22 = SDA, GPIO23 = SCL.
- Both at 400 kHz, internal pull-ups on, as well as the modules' own pull-ups.
- The firmware finds each IMU at whichever address answers (0x68 or 0x69), so AD0 wiring doesn't matter.

## Consequences
- A wiring fault on the wrist cable can't corrupt the data lines of the upper-arm IMU or PPG.
- The upper-arm IMU and PPG share a bus. Estimated bus time is ≈ 0.9 ms per 10 ms tick, which leaves plenty of room.
- Both I²C controllers are now used, so a fourth I²C device would have to share a bus.
- **Power isn't separated:** all sensors share 3V3 and GND. s00 showed that a pulled cable can still glitch the power to every sensor, so the firmware must detect and re-initialise reset sensors (fix planned 5 Dec), and the wiring needs strain relief.
- Physical layout must be the same on both boards, so one firmware works on both.

## Alternatives considered
- **One shared bus (ADR-001's plan):** fewer pins, but one bad cable can hold the data line and block every sensor.
- **A bus per sensor:** would need three controllers; the classic ESP32 has two (software I²C would cost CPU time and timing accuracy).
