"""Decode the frames the band sends (USB now, Bluetooth later).

Every frame starts with the same 5-byte header, lowest byte first (little-endian):

    type  u8    1 = IMU, 2 = PPG, 3 = status, 4/5 = EMG RAW/ENV, 6 = clock sync
    arm   u8    0 = right (master), 1 = left (follower)
    seq   u16   counts up by 1 per frame of this type, wraps 65535 -> 0
    count u8    how many samples follow

Then, by type:

    IMU     count x (t_us u32, flags u8, upper ax ay az gx gy gz, wrist ax ay az gx gy gz: 12 x i16)
            flags: bit 0 = upper reading valid, bit 1 = wrist reading valid (invalid = sent as 0)
    PPG     t_us u32 (when the batch was collected), then count x (red u24, ir u24)
    status  t_us u32, bad_reads u32, dropped u32, sensor resets u32
    EMG RAW t_us u32 (newest sample), then count x u16 ADC counts, 1 kHz (MyoWare RAW)
    EMG ENV t_us u32 (newest sample), then count x u16 ADC counts, 200 Hz (MyoWare ENV)
    sync    t_us u32 (when a status frame from arm 1 reached arm 0, on arm 0's clock),
            peer_t_us u32 (when arm 1 sent it, on arm 1's clock). Made by arm 0; count = 1.

This is format version 4 (ADR-014). Version 4 added the sync frame (type 6); version 3 the
two EMG frames (types 4 and 5); version 2 the IMU flags byte and the resets count.

t_us is the ESP32 clock in microseconds, cut to 32 bits, so it wraps every ~71.6 minutes.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

FRAME_IMU = 1
FRAME_PPG = 2
FRAME_STATUS = 3
FRAME_EMG_RAW = 4
FRAME_EMG_ENV = 5
FRAME_SYNC = 6
BATCH_TYPES = (FRAME_PPG, FRAME_EMG_RAW, FRAME_EMG_ENV)  # stamped once per batch

HEADER = struct.Struct("<BBHB")
FORMAT_VERSION = 4

IMU_SAMPLE = struct.Struct("<IB12h")
UPPER_OK = 1 << 0
WRIST_OK = 1 << 1
PPG_SAMPLE_BYTES = 6
U32 = struct.Struct("<I")
STATUS = struct.Struct("<IIII")  # t_us, bad_reads, dropped, resets
SYNC = struct.Struct("<II")  # t_us (arm 0 clock, arrival), peer_t_us (arm 1 clock, sent)
EMG_SAMPLE_BYTES = 2

IMU_AXES = ("ax", "ay", "az", "gx", "gy", "gz")
IMU_COLUMNS = tuple(f"{site}_{axis}" for site in ("upper", "wrist") for axis in IMU_AXES)

# Raw units -> physical units (must match firmware/components/mpu6050/mpu6050.h)
ACCEL_LSB_PER_G = 8192.0
GYRO_LSB_PER_DPS = 32.8


class FrameError(ValueError):
    """The bytes are not a valid frame."""


@dataclass(frozen=True)
class Frame:
    type: int
    arm: int
    seq: int
    rows: list[dict]


def _u24(b: bytes) -> int:
    return b[0] | (b[1] << 8) | (b[2] << 16)


def decode(data: bytes) -> Frame:
    """Turn one frame's bytes into rows (one dict per sample)."""
    if len(data) < HEADER.size:
        raise FrameError(f"too short: {len(data)} bytes")
    ftype, arm, seq, count = HEADER.unpack_from(data)
    body = data[HEADER.size :]

    if ftype == FRAME_IMU:
        _check_length(body, count * IMU_SAMPLE.size)
        rows = []
        for i in range(count):
            t_us, flags, *values = IMU_SAMPLE.unpack_from(body, i * IMU_SAMPLE.size)
            rows.append(
                {
                    "t_us": t_us,
                    "upper_ok": bool(flags & UPPER_OK),
                    "wrist_ok": bool(flags & WRIST_OK),
                    **dict(zip(IMU_COLUMNS, values, strict=True)),
                }
            )
    elif ftype == FRAME_PPG:
        _check_length(body, U32.size + count * PPG_SAMPLE_BYTES)
        (t_batch,) = U32.unpack_from(body)
        rows = []
        for i in range(count):
            at = U32.size + i * PPG_SAMPLE_BYTES
            rows.append(
                {
                    "t_batch_us": t_batch,
                    "idx": i,
                    "n": count,
                    "red": _u24(body[at : at + 3]),
                    "ir": _u24(body[at + 3 : at + 6]),
                }
            )
    elif ftype == FRAME_STATUS:
        _check_length(body, STATUS.size)
        t_us, bad, dropped, resets = STATUS.unpack_from(body)
        rows = [{"t_us": t_us, "bad_reads": bad, "dropped": dropped, "resets": resets}]
    elif ftype in (FRAME_EMG_RAW, FRAME_EMG_ENV):
        _check_length(body, U32.size + count * EMG_SAMPLE_BYTES)
        (t_batch,) = U32.unpack_from(body)
        values = struct.unpack_from(f"<{count}H", body, U32.size)
        rows = [
            {"t_batch_us": t_batch, "idx": i, "n": count, "adc": v} for i, v in enumerate(values)
        ]
    elif ftype == FRAME_SYNC:
        _check_length(body, SYNC.size)
        t_us, peer_t_us = SYNC.unpack_from(body)
        rows = [{"t_us": t_us, "peer_t_us": peer_t_us}]
    else:
        raise FrameError(f"unknown frame type {ftype}")

    return Frame(ftype, arm, seq, rows)


def _check_length(body: bytes, expected: int) -> None:
    if len(body) != expected:
        raise FrameError(f"body is {len(body)} bytes, expected {expected}")


class SeqTracker:
    """Counts frames that never arrived, using the 16-bit sequence number."""

    def __init__(self) -> None:
        self.last: int | None = None
        self.received = 0
        self.lost = 0

    def update(self, seq: int) -> int:
        """Record one frame; return how many were missed just before it."""
        missed = 0 if self.last is None else (seq - self.last - 1) & 0xFFFF
        self.last = seq
        self.received += 1
        self.lost += missed
        return missed


class Unwrapper:
    """Turns the 32-bit microsecond clock back into one that never wraps."""

    WRAP = 1 << 32

    def __init__(self) -> None:
        self.offset = 0
        self.last: int | None = None

    def __call__(self, t: int) -> int:
        value = t + self.offset
        if self.last is not None:
            if value < self.last - self.WRAP // 2:
                self.offset += self.WRAP
            elif value > self.last + self.WRAP // 2:
                self.offset -= self.WRAP
            value = t + self.offset
        self.last = value if self.last is None else max(self.last, value)
        return value
