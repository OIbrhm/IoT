"""Tests for gateway.check_shake, on made-up recordings."""

import pandas as pd

from gateway import check_shake as cs
from gateway import frames as fr


def recording(upper_shake: range, wrist_shake: range, wrist_g: float = 1.0) -> pd.DataFrame:
    """20 s at 100 Hz. Gravity on z; a shaken sensor turns at 300 deg/s about x."""
    rows = []
    for i in range(2000):
        sec = i // 100
        row = {"arm": 0, "t_us": i * 10_000}
        for site, shake, g in (("upper", upper_shake, 1.0), ("wrist", wrist_shake, wrist_g)):
            row |= {f"{site}_ax": 0, f"{site}_ay": 0, f"{site}_az": round(g * fr.ACCEL_LSB_PER_G)}
            row |= {f"{site}_gx": round(300 * fr.GYRO_LSB_PER_DPS) if sec in shake else 0}
            row |= {f"{site}_gy": 0, f"{site}_gz": 0}
        rows.append(row)
    return pd.DataFrame(rows)


def test_good_shake_test_passes():
    imu = recording(range(5, 10), range(13, 18))
    checks = cs.verdict(cs.per_second(imu), cs.still_g(imu), lost=0)
    assert all(ok for ok, _ in checks)


def test_swapped_labels_and_low_g_fail():
    imu = recording(range(13, 18), range(5, 10), wrist_g=0.87)
    failed = [msg for ok, msg in cs.verdict(cs.per_second(imu), cs.still_g(imu), lost=0) if not ok]
    assert any("moved first" in m for m in failed)
    assert any("wrist reads 0.870 g" in m for m in failed)


def test_dead_sensor_fails():
    imu = recording(range(5, 10), range(0))
    failed = [msg for ok, msg in cs.verdict(cs.per_second(imu), cs.still_g(imu), lost=3) if not ok]
    assert "frames lost: 3" in failed
    assert any("wrist IMU moved for 0 s" in m for m in failed)
