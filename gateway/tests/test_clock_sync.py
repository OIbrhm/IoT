"""Tests for gateway.clock_sync, on made-up clocks with known offset and drift."""

import numpy as np
import pandas as pd
import pytest

from gateway import clock_sync as cs
from gateway import frames as fr

OFFSET_US = -3_456_789.0  # arm 0's clock is behind arm 1's by about 3.5 s
DRIFT_PPM = 40.0


def sync_rows(seconds=120, seed=1):
    """One status frame a second; each arrives after 300 µs plus a random extra delay."""
    rng = np.random.default_rng(seed)
    t1 = 10_000_000 + np.arange(seconds) * 1_000_000
    delay = 300 + rng.exponential(2_000, seconds)
    t0 = t1 + OFFSET_US + DRIFT_PPM * 1e-6 * t1 + delay
    return pd.DataFrame({"t_us": t0.astype(np.int64), "peer_t_us": t1})


def test_fit_finds_offset_and_drift_despite_random_delays():
    clock = cs.fit(sync_rows())
    assert clock.drift_ppm == pytest.approx(DRIFT_PPM, abs=2)
    # The offset includes the smallest delay (300 µs), which one-way messages can't remove,
    # plus a little more: the best of 10 pairs in a window is still slightly delayed
    assert OFFSET_US + 300 <= clock.offset_us <= OFFSET_US + 300 + 500
    assert clock.windows == 12


def test_short_session_falls_back_to_offset_only():
    clock = cs.fit(sync_rows(seconds=5))
    assert clock.drift_ppm == 0 and clock.windows == 1


def imu_with_taps(arm, tap_times_us, clock=lambda t: t):
    """10 s at 100 Hz on this arm's clock, resting at 1 g, with a 3 g jolt at each tap."""
    t = np.arange(0, 10_000_000, 10_000)
    rows = pd.DataFrame({"arm": arm, "t_us": clock(t)})
    for site in ("upper", "wrist"):
        az = np.full(len(t), fr.ACCEL_LSB_PER_G)
        for tap in tap_times_us:
            az[np.argmin(np.abs(t - tap))] = 3 * fr.ACCEL_LSB_PER_G
        rows[f"{site}_ax"], rows[f"{site}_ay"], rows[f"{site}_az"] = 0, 0, az
    return rows


def test_taps_line_up_after_converting_arm_1_times():
    taps = [2_000_000, 4_000_000, 6_000_000]
    arm0 = imu_with_taps(0, taps)
    arm1 = imu_with_taps(1, taps, clock=lambda t: t + 7_000_000)  # arm 1's clock is 7 s ahead
    imu = pd.concat([arm0, arm1])
    imu["t_sync_us"] = np.where(imu["arm"] == 1, imu["t_us"] - 7_000_000, imu["t_us"])
    diffs = cs.tap_differences(imu, "t_sync_us")
    assert len(diffs) == 3
    assert np.all(np.abs(diffs) < 1_000)


def imu_turning(arm, phase_us, lag_us, seconds=20):
    """Both arms on one rigid object, turning smoothly; arm 1 reads on its own 10 ms beat
    (phase_us after arm 0's) and its clock shows the motion lag_us late."""
    t = np.arange(0, seconds * 1_000_000, 10_000) + phase_us
    true_t = t - (lag_us if arm == 1 else 0)  # when the reading really happened
    s = true_t / 1e6
    dps = 300 * np.sin(2 * np.pi * 4.0 * s) + 120 * np.sin(2 * np.pi * 2.3 * s + 1)  # flicks
    rows = pd.DataFrame({"arm": arm, "t_sync_us": t, "upper_ok": True})
    rows["upper_gx"] = np.round(dps * fr.GYRO_LSB_PER_DPS)
    rows["upper_gy"], rows["upper_gz"] = 0, 0
    return rows


def test_slow_motion_is_not_trusted():
    # Slow, smooth turning matches almost equally well at any nearby lag: no estimate
    t = np.arange(0, 20_000_000, 10_000)
    rows = []
    for arm, phase in ((0, 0), (1, 4_000)):
        dps = 60 * np.sin(2 * np.pi * 0.3 * (t + phase) / 1e6)
        df = pd.DataFrame({"arm": arm, "t_sync_us": t + phase, "upper_ok": True})
        df["upper_gx"], df["upper_gy"], df["upper_gz"] = np.round(dps * fr.GYRO_LSB_PER_DPS), 0, 0
        rows.append(df)
    assert len(cs.motion_lags(pd.concat(rows), "t_sync_us")) == 0


@pytest.mark.parametrize("lag_us", [0, 1_500, -3_000])
def test_motion_check_finds_the_lag_to_well_under_a_millisecond(lag_us):
    imu = pd.concat([imu_turning(0, 0, 0), imu_turning(1, 4_000, lag_us)])
    lags = cs.motion_lags(imu, "t_sync_us")
    assert len(lags) >= 2
    assert np.median(lags) == pytest.approx(lag_us, abs=300)
