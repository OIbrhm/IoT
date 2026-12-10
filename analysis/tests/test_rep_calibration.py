"""Pose-free calibration: "down" from a still moment, "forward" from three curls.

The arm is simulated: both sensors sit with x pointing forward-ish and z along the limb, so
tilting a segment forward by a turns the gravity reading (0, 0, 1) into (sin a, 0, cos a),
and the gyro reads -da/dt about y (gravity seen from the sensor turns the opposite way).
"""

import math

import numpy as np

from analysis.arm_angles import RepCalibration
from analysis.calibration import ACCEL_LSB_PER_G, GYRO_LSB_PER_DPS

FS = 100
CAL = {s: {"offset_g": [0, 0, 0], "scale": [1, 1, 1]} for s in ("upper", "wrist")}


def reading(t_us: int, upper_deg: float, forearm_deg: float, upper_dps: float,
            forearm_dps: float) -> dict:
    row = {"t_us": t_us, "upper_ok": True, "wrist_ok": True}
    for site, a, rate in (("upper", upper_deg, upper_dps), ("wrist", forearm_deg, forearm_dps)):
        acc = (math.sin(math.radians(a)), 0.0, math.cos(math.radians(a)))
        for axis, g in zip("xyz", acc, strict=True):
            row[f"{site}_a{axis}"] = round(g * ACCEL_LSB_PER_G)
        for axis, w in zip("xyz", (0.0, -rate, 0.0), strict=True):
            row[f"{site}_g{axis}"] = round(w * GYRO_LSB_PER_DPS)
    return row


def arm_moves(plan: list[tuple[float, float, float]], start_s: float = 0.0) -> list[dict]:
    """plan: (seconds, upper_deg, forearm_deg) targets, eased into in order from hanging."""
    rows, t, upper, fore = [], start_s, 0.0, 0.0
    for secs, up_to, fore_to in plan:
        n = int(secs * FS)
        for i in range(n):
            ease = (1 - math.cos(math.pi * (i + 1) / n)) / 2
            rate = math.pi / (2 * secs) * math.sin(math.pi * (i + 1) / n)  # d(ease)/dt
            u = upper + (up_to - upper) * ease
            f = fore + (fore_to - fore) * ease
            rows.append(reading(round(t * 1e6), u, f, (up_to - upper) * rate,
                                (fore_to - fore) * rate))
            t += 1 / FS
        upper, fore = up_to, fore_to
    return rows


CURL = [(1.0, 15, 125), (1.0, 0, 0)]  # up in 1 s, elbow drifting 15 deg forward; down in 1 s


def feed(rc: RepCalibration, rows: list[dict]) -> None:
    for row in rows:
        rc.update(row["t_us"] / 1e6, row)


def test_still_then_three_curls_gives_down_and_forward():
    rc = RepCalibration(CAL)
    feed(rc, arm_moves([(2.0, 0, 0)] + CURL * 3))
    assert rc.done and rc.restarts == 0
    assert np.allclose(rc.down["wrist"], [0, 0, 1], atol=0.035)  # within 2 deg: the still
    # second can catch the slow start of the first curl
    axes = rc.axes()
    # forward is the sensor's x for both segments (the plane the curl swings through)
    for site in ("upper", "wrist"):
        assert np.allclose(axes[site].forward, [1, 0, 0], atol=0.05)
    assert not rc.upper_is_weak()


def test_two_curls_is_not_enough():
    rc = RepCalibration(CAL)
    feed(rc, arm_moves([(2.0, 0, 0)] + CURL * 2))
    assert not rc.done and len(rc.tops) == 2


def test_arms_parked_out_front_then_dropped_starts_again():
    # Held still with both arms out in front: taken as "down" (it can't know yet). Dropping
    # to hanging is a long "lift" that comes to rest, so "down" is taken again there.
    rc = RepCalibration(CAL)
    rows = arm_moves([(0.01, 90, 90), (2.0, 90, 90), (1.0, 0, 0), (6.5, 0, 0)] + CURL * 3)
    feed(rc, rows)
    assert rc.restarts == 1 and rc.done
    assert np.allclose(rc.down["wrist"], [0, 0, 1], atol=0.035)  # within 2 deg: the still
    # second can catch the slow start of the first curl


def test_a_held_position_is_not_a_curl():
    rc = RepCalibration(CAL)
    feed(rc, arm_moves([(2.0, 0, 0), (1.0, 0, 90), (7.0, 0, 90), (1.0, 0, 0)] + CURL))
    assert len(rc.tops) == 1  # only the real curl


def test_quick_reps_that_dont_fully_straighten_still_count():
    quick = [(0.7, 12, 120), (0.7, 3, 45)]  # back down only to 45 deg, then straight up again
    rc = RepCalibration(CAL)
    feed(rc, arm_moves([(2.0, 0, 0)] + quick * 3 + [(0.7, 0, 0)]))
    assert rc.done and len(rc.curls) == 3


def test_a_pause_after_a_curl_keeps_the_proven_down():
    # One curl, then the forearm parked half-up for 8 s (as in s16_live_2), then 3 curls.
    rc = RepCalibration(CAL)
    feed(rc, arm_moves([(2.0, 0, 0)] + CURL + [(1.0, 10, 70), (8.0, 10, 70), (1.0, 0, 0)]
                       + CURL * 3))
    assert rc.restarts == 0 and rc.done
    assert np.allclose(rc.down["wrist"], [0, 0, 1], atol=0.035)


def test_curls_must_be_back_to_back():
    rc = RepCalibration(CAL)
    feed(rc, arm_moves([(2.0, 0, 0)] + CURL * 2 + [(8.0, 0, 0)] + CURL))
    assert not rc.done and len(rc.curls) == 1  # the gap started the count again
