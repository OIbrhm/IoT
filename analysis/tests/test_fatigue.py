"""Fatigue (#6): the two votes and the heart-rate estimate."""

import numpy as np
import pytest

from analysis.fatigue import fatigue, heart_rate_bpm, slowing
from analysis.reps import Rep


def rep(lift: float, start: float = 0.0) -> Rep:
    return Rep(arm=0, number=1, rest_deg=0, start_s=start, top_s=start + lift,
               end_s=start + lift + 1, top_deg=130, upper_start_deg=0, upper_max_deg=10,
               upper_min_deg=0)


def test_heart_rate_from_a_clean_pulse():
    t = np.arange(0, 12, 1 / 200)
    noise = 50 * np.random.default_rng(1).normal(size=t.size)
    ir = 80_000 + 300 * np.sin(2 * np.pi * 1.25 * t) + noise
    assert heart_rate_bpm(ir) == pytest.approx(75, abs=4)


def test_heart_rate_refuses_noise():
    noise = np.random.default_rng(2).normal(size=200 * 12)
    assert heart_rate_bpm(80_000 + 300 * noise) is None


def test_heart_rate_needs_enough_readings():
    with pytest.raises(ValueError):
        heart_rate_bpm(np.zeros(200 * 3))


def test_slowing_compares_last_three_lifts_with_first_three():
    steady = [rep(1.0) for _ in range(8)]
    assert slowing(steady) == pytest.approx(0.0)
    tiring = [rep(x) for x in (1.0, 1.0, 1.0, 1.1, 1.2, 1.3, 1.3, 1.4)]
    assert slowing(tiring) == pytest.approx(0.3)
    assert slowing(steady[:5]) is None  # too short to compare


def test_either_vote_raises_fatigue_and_says_which():
    steady = [rep(1.0) for _ in range(8)]
    assert not fatigue(steady, heart_bpm=70, rest_bpm=60).fatigued
    v = fatigue(steady, heart_bpm=80, rest_bpm=60)
    assert v.fatigued and v.reason == "heart rate"
    tiring = [rep(x) for x in (1.0, 1.0, 1.0, 1.2, 1.3, 1.3, 1.4, 1.4)]
    assert fatigue(tiring).reason == "slowing"
