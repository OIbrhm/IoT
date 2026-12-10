"""Fault rules for one curl rep, personalised from the session's 3 calibration reps (ADR-007).

Each rule compares a finished rep (analysis/reps.py) with the same arm's calibration reps,
so "too far" means too far for this person, with the bands where they sit today.
Everything here uses only the finished rep and the baseline, so it can run live, after
each rep, and be ported to C for the band (ADR-005).

Faults (numbers as in the project plan), each reported with the arm at fault:
  #1 drift          the upper arm moves forward during the rep (elbow leaves the side)
  #2 swing          the same, but thrown: the upper arm moves forward AND the lift is quick
  #3 partial_rom    the hand doesn't rise as far as in the calibration reps
  #4 fast_lowering  the lowering takes much less time than in the calibration reps
  #5 asymmetry      one arm starts its rep clearly later than the other
  #6 fatigue        between sets, from PPG + IMU together: not in this file yet

A fault on one arm only (say the right elbow drifting) is named as that fault on that
arm, not as asymmetry: "right elbow drift" tells the lifter what to fix.
"""

from __future__ import annotations

from dataclasses import dataclass
from statistics import median
from typing import NamedTuple

from analysis.reps import Rep

# Thresholds (degrees, seconds). Chosen from what a fault means physically, then checked
# against the unloaded fault sessions only (the loaded sessions are kept for testing).
DRIFT_EXTRA_DEG = 30.0  # upper arm forward this much more than in calibration reps
SWING_LIFT_S = 0.8  # ... and lifted faster than this: thrown, so swing rather than drift
PARTIAL_FRACTION = 0.80  # hand rises less than this fraction of the calibration rise
FAST_LOWER_S = 0.45  # lowering quicker than this ...
FAST_LOWER_FRACTION = 0.5  # ... and under half the calibration lowering time
ASYM_LAG_S = 0.25  # one arm starts this much later than the other
PAIR_WINDOW_S = 1.0  # reps on the two arms starting within this are the same rep

SIDE_NAME = {0: "right", 1: "left"}


class Fault(NamedTuple):
    name: str  # drift, swing, partial_rom, fast_lowering, asymmetry
    arm: int  # 0 right, 1 left: the arm at fault

    @property
    def label(self) -> str:
        """The name used in the labels: asymmetry carries its side, the rest don't."""
        return f"asymmetry_{SIDE_NAME[self.arm]}" if self.name == "asymmetry" else self.name


@dataclass(frozen=True)
class Baseline:
    """One arm's calibration reps, summarised by medians."""

    hand_rise_deg: float
    upper_forward_deg: float
    lift_s: float
    lower_s: float

    @classmethod
    def from_reps(cls, reps: list[Rep]) -> Baseline:
        if not reps:
            raise ValueError("no calibration reps: can't personalise the thresholds")
        return cls(
            hand_rise_deg=median(r.hand_rise_deg for r in reps),
            upper_forward_deg=median(r.upper_forward_deg for r in reps),
            lift_s=median(r.lift_s for r in reps),
            lower_s=median(r.lower_s for r in reps),
        )


def arm_faults(rep: Rep, base: Baseline) -> list[Fault]:
    """Faults #1-#4 for one arm's rep, most important first."""
    found = []
    if rep.upper_forward_deg > base.upper_forward_deg + DRIFT_EXTRA_DEG:
        found.append(Fault("swing" if rep.lift_s < SWING_LIFT_S else "drift", rep.arm))
    if rep.hand_rise_deg < PARTIAL_FRACTION * base.hand_rise_deg:
        found.append(Fault("partial_rom", rep.arm))
    if rep.lower_s < FAST_LOWER_S and rep.lower_s < FAST_LOWER_FRACTION * base.lower_s:
        found.append(Fault("fast_lowering", rep.arm))
    return found


def asymmetry(right: Rep, left: Rep) -> Fault | None:
    """The later arm, if one arm starts its rep more than ASYM_LAG_S after the other."""
    lag = left.start_s - right.start_s  # + means the left arm started later
    if abs(lag) > ASYM_LAG_S:
        return Fault("asymmetry", 1 if lag > 0 else 0)
    return None


def classify(right: Rep | None, left: Rep | None, base: dict[int, Baseline]) -> list[Fault]:
    """All faults for one rep (either arm may be missing); empty list = a clean rep."""
    found: list[Fault] = []
    if right is not None and left is not None:
        side = asymmetry(right, left)
        if side:
            found.append(side)
    for rep in (right, left):
        if rep is not None:
            found += arm_faults(rep, base[rep.arm])
    return found


# One fault per rep, for the spoken cue and the confusion matrix: the one a coach would
# name first (the upper arm moving changes the whole lift, so it comes before the rest)
PRIORITY = ("swing", "drift", "asymmetry", "partial_rom", "fast_lowering")


def main_fault(faults: list[Fault]) -> Fault | None:
    for name in PRIORITY:
        for fault in faults:
            if fault.name == name:
                return fault
    return None


def pair_reps(right: list[Rep], left: list[Rep]) -> list[tuple[Rep | None, Rep | None]]:
    """Match each arm's reps into pairs that started within PAIR_WINDOW_S of each other."""
    pairs, used = [], set()
    for r in right:
        near = [lf for lf in left
                if id(lf) not in used and abs(lf.start_s - r.start_s) <= PAIR_WINDOW_S]
        best = min(near, key=lambda lf: abs(lf.start_s - r.start_s), default=None)
        if best is not None:
            used.add(id(best))
        pairs.append((r, best))
    pairs += [(None, lf) for lf in left if id(lf) not in used]
    return sorted(pairs, key=lambda p: (p[0] or p[1]).start_s)
