"""Tests for gateway.live_view: bars per arm and IMU from made-up frames."""

import struct

from gateway import frames as fr
from gateway import live_view as lv


def imu_frame(arm, upper_gx_dps, wrist_gx_dps=0.0):
    """One reading; only the gyro x axis turns, at the given rate."""
    values = dict.fromkeys(fr.IMU_COLUMNS, 0)
    values["upper_gx"] = round(upper_gx_dps * fr.GYRO_LSB_PER_DPS)
    values["wrist_gx"] = round(wrist_gx_dps * fr.GYRO_LSB_PER_DPS)
    body = struct.pack("<IB12h", 0, 0b11, *(values[c] for c in fr.IMU_COLUMNS))
    return struct.pack("<BBHB", fr.FRAME_IMU, arm, 0, 1) + body


def test_each_arm_and_imu_gets_its_own_bar():
    peaks = lv.Peaks()
    peaks.add(imu_frame(arm=1, upper_gx_dps=300))
    peaks.add(imu_frame(arm=1, upper_gx_dps=120))  # the peak is kept, not the latest
    peaks.add(imu_frame(arm=0, upper_gx_dps=0, wrist_gx_dps=60))
    line = peaks.line((0, 1))
    assert "a0 wrist   60 #" in line
    assert "a1 upper  300 ######" in line


def test_silent_arm_shows_dashes_and_bars_reset():
    peaks = lv.Peaks()
    peaks.add(imu_frame(arm=0, upper_gx_dps=100))
    assert "a1 upper   --" in peaks.line((0, 1))
    assert "a0 upper   --" in peaks.line((0, 1))  # nothing new since the last line


def test_bad_bytes_are_ignored():
    peaks = lv.Peaks()
    peaks.add(b"\x01\x00")
    assert peaks.peak == {}
