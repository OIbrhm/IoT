# ADR-014: Frame format, and sending over USB then Bluetooth

- **Status:** Proposed (draft)
- **Date:** 2026-12-05
- **Builds on:** ADR-003 (timestamps), ADR-004 (raw streaming)

## Context
The band must send raw, timestamped readings to the laptop (ADR-004). The laptop must be able to detect lost data, tell the two arms apart, and recover each reading's ESP32 time. The same data has to travel over USB first (Bluetooth wasn't ready) and over Bluetooth later, so the format shouldn't depend on the link.

## Decision
**One binary frame format for every link.** All numbers little-endian.

| Part | Contents |
|---|---|
| Header, 5 bytes | type (1 IMU, 2 PPG, 3 status), arm (0 right/master, 1 left/follower), sequence number (16-bit, one counter per type), count |
| IMU frame | 4 readings (one frame per 40 ms). Each: time (32-bit µs), then 6 values for the upper-arm IMU and 6 for the wrist (16-bit each). |
| PPG frame | Time the batch was read (32-bit µs), then each sample's red and IR (24-bit each) |
| Status frame | Once a second: time, failed reads, dropped readings |

- **Version 2 (built 5 Dec, with the robustness fixes):** each IMU reading gets one extra **flags** byte after its time: bit 0 = upper-arm reading valid, bit 1 = wrist reading valid. A failed sensor's values are sent as 0 with its flag cleared, so the other sensor's data is kept. IMU frame: 121 bytes. The status frame also gains a fourth number: how many times a sensor was set up again after a reset (21 bytes).
- **Time:** 32-bit µs wraps every 71.6 minutes; the gateway unwraps it.
- **Lost data:** the gateway counts gaps in each type's sequence number (16-bit wrap handled).
- **USB:** each frame is sent as one text line, `F ` + base64. The USB line also carries log text, and base64 can't be confused with it.
- **Bluetooth:** each frame is one notification, sent as raw bytes (Bluetooth already keeps messages separate).
- `firmware/main/main.c` writes the format; `gateway/frames.py` reads it. **They must change together**, with a test.

## Consequences
- Measured on USB (s00, 185 s): 0 lost frames out of 5982.
- ≈ 4.3 kB/s per arm (version 1) and ≈ 8.6 kB/s for two arms, inside ADR-004's 8–9 kB/s estimate. Version 2 adds 100 B/s per arm.
- USB at 115200 baud runs at ≈ 51 % load. Raising the console speed by editing `sdkconfig` didn't take (ESP-IDF reset it), so base64 at 115200 was used instead.
- The format is fixed by hand, byte by byte, rather than copying C structs, because C may add padding and the laptop must read exactly what was sent.
- Bluetooth needs notifications of at least 121 bytes, so the link must agree a larger packet size (MTU) than the 23-byte default.

- **Version 4 (6 Dec):** adds the sync frame (type 6: arrival time on arm 0's clock, send time on arm 1's clock), made by arm 0 for each status frame from arm 1. See ADR-016.

## Alternatives considered
- **Copying the C structs directly:** simpler, but padding and field sizes are up to the compiler, and the time field is 8 bytes instead of 4.
- **Text (CSV) lines:** easy to read by eye, but about three times larger; it wouldn't fit USB at 115200 or the Bluetooth budget.
- **Hex lines over USB:** simpler than base64, but 2 characters per byte would use ≈ 76 % of the USB link.
- **Raw binary over USB with start markers and checksums:** most compact, but more code for a link that's only temporary.
