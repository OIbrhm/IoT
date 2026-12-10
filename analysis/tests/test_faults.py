"""The fault rules on made-up reps: each fault fires on its own, and a clean rep is clean."""

from analysis.faults import Baseline, Fault, classify, main_fault, pair_reps
from analysis.reps import Rep

BASE = Baseline(hand_rise_deg=150.0, upper_forward_deg=20.0, lift_s=1.2, lower_s=1.0)


def rep(arm=0, start=10.0, lift=1.2, lower=1.0, top=130.0, upper_fwd=20.0, hand=None):
    """A rep with the given shape; hand rise defaults to elbow range + upper arm."""
    rest, up0 = 0.0, 0.0
    hand = top + upper_fwd if hand is None else hand
    samples = [(start + lift, top, hand - top)]
    return Rep(arm=arm, number=1, rest_deg=rest, start_s=start, top_s=start + lift,
               end_s=start + lift + lower, top_deg=top, upper_start_deg=up0,
               upper_max_deg=up0 + upper_fwd, upper_min_deg=up0, samples=samples)


BOTH = {0: BASE, 1: BASE}


def test_a_rep_like_the_calibration_reps_is_clean():
    assert classify(rep(0), rep(1), BOTH) == []
    assert main_fault([]) is None


def test_slow_forward_elbow_is_drift_and_quick_is_swing():
    assert classify(rep(0, upper_fwd=60, lift=1.5), rep(1), BOTH) == [Fault("drift", 0)]
    assert classify(rep(0), rep(1, upper_fwd=60, lift=0.5), BOTH) == [Fault("swing", 1)]


def test_hand_not_rising_far_is_partial_even_if_elbow_bend_looks_normal():
    # same elbow bend as a full rep, but the upper arm stayed back so the hand rose less
    short = rep(0, top=130, upper_fwd=0, hand=110)
    assert classify(short, rep(1), BOTH) == [Fault("partial_rom", 0)]


def test_fast_lowering_needs_both_quick_and_much_quicker_than_calibration():
    assert classify(rep(0, lower=0.3), rep(1), BOTH) == [Fault("fast_lowering", 0)]
    slow_base = {0: Baseline(150.0, 20.0, 1.2, 0.5), 1: BASE}
    assert classify(rep(0, lower=0.3), rep(1), slow_base) == []  # 0.3 s isn't half of 0.5 s


def test_asymmetry_names_the_later_arm():
    found = classify(rep(0, start=10.0), rep(1, start=10.4), BOTH)
    assert found == [Fault("asymmetry", 1)]
    assert found[0].label == "asymmetry_left"


def test_main_fault_follows_priority():
    faults = [Fault("partial_rom", 1), Fault("asymmetry", 0), Fault("drift", 0)]
    assert main_fault(faults) == Fault("drift", 0)


def test_pairing_matches_reps_starting_close_together():
    r = [rep(0, start=10.0), rep(0, start=20.0)]
    lf = [rep(1, start=10.2), rep(1, start=30.0)]
    pairs = pair_reps(r, lf)
    assert [(a and a.start_s, b and b.start_s) for a, b in pairs] == [
        (10.0, 10.2), (20.0, None), (None, 30.0)]
