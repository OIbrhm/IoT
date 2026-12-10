import math

import numpy as np

from analysis.arm_angles import SegmentAxes
from analysis.reps import RepTracker
from gateway.speaker import HIGH, LOW, beep_plan


def curls(n_reps, top=130.0, rest=0.0, period_s=3.0, fs=100):
    """Elbow bend going rest -> top -> rest n times, with a still second either side."""
    t = np.arange(0, n_reps * period_s, 1 / fs)
    bend = rest + (top - rest) * 0.5 * (1 - np.cos(2 * np.pi * t / period_s))
    still = np.full(fs, rest)
    return np.r_[still, bend, still]


def run(bend, upper=None, fs=100):
    tracker, reps = RepTracker(arm=0), []
    upper = np.zeros_like(bend) if upper is None else upper
    for i, (f, u) in enumerate(zip(bend, upper, strict=True)):
        rep = tracker.update(i / fs, f, u)
        if rep:
            reps.append(rep)
    return reps


def test_counts_each_curl_once():
    reps = run(curls(8))
    assert len(reps) == 8
    assert all(abs(r.top_deg - 130) < 1 for r in reps)


def test_arm_resting_bent_still_counts_reps():
    # Rests at 40 deg (never straightens): reps are counted from where it rests
    assert len(run(curls(5, top=140, rest=40))) == 5


def test_small_wobbles_are_not_reps():
    assert run(curls(5, top=25)) == []


def test_upper_arm_drift_is_measured():
    bend = curls(1)
    upper = np.r_[np.zeros(100), 20 * np.sin(np.linspace(0, np.pi, len(bend) - 200)), np.zeros(100)]
    (rep,) = run(bend, upper)
    assert 19 < rep.upper_max_deg <= 20  # the most forward it went
    assert rep.upper_forward_deg > 5  # measured from where the rep started (already 10 here)


def test_segment_angle_from_two_poses():
    axes = SegmentAxes.from_poses(np.array([0, 0, 1.0]), np.array([1.0, 0, 0.05]))
    assert abs(axes.angle_deg(np.array([0, 0, 1.0]))) < 1e-9  # hanging
    tilt = np.array([math.sin(math.radians(30)), 0, math.cos(math.radians(30))])
    assert abs(axes.angle_deg(tilt) - 30) < 1e-9  # 30 deg forward


def test_asymmetry_beeps_alternate_starting_with_the_arm_at_fault():
    assert [hz for hz, _ in beep_plan("asymmetry", 0)] == [HIGH, LOW, HIGH, LOW]
    assert [hz for hz, _ in beep_plan("asymmetry", 1)] == [LOW, HIGH, LOW, HIGH]
    assert len(beep_plan("partial_rom", 1)) == 2
