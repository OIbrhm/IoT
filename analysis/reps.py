"""Find curl reps as they happen, from one arm's elbow angle (causal, so it can run live).

A rep is: the elbow bends START_DEG past its resting bend (lifting), reaches its top, and
comes back to within END_DEG of where it started, or has come down END_FRACTION of the
way from its top (so an arm that doesn't fully straighten between reps still ends its rep).
The start and end thresholds differ (hysteresis) so a wobble around one angle doesn't
count as many reps. The resting bend follows the arm down at once but creeps up only
slowly (REST_RISE_DPS), so an arm that rests slightly bent still counts its reps from
where it actually rests. It never goes below REST_FLOOR_DEG: an elbow can't straighten
far past straight, so lower readings are sensor error (seen when putting the dumbbell
down). Each finished rep is summarised (its range, timings, how far the upper arm moved),
which is what the fault rules look at.

States, for the spoken debug mode: relaxed -> lifting -> lowering -> relaxed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

START_DEG = 30.0  # bend this far past resting starts a rep
END_DEG = 20.0  # back within this of the starting bend ends it
END_FRACTION = 0.6  # ... or back down this fraction of the way from the top
TOP_DROP_DEG = 10.0  # once this far below the highest bend so far, the arm is lowering
MIN_RANGE_DEG = 45.0  # a rep must bend at least this far; less is a wobble, not a rep
MIN_REP_S = 0.6  # anything quicker is a twitch, not a rep
REST_RISE_DPS = 5.0  # how fast the resting bend may creep up (deg/s)
REST_FLOOR_DEG = -15.0  # the resting bend is never taken as lower than this


@dataclass
class Rep:
    arm: int
    number: int
    rest_deg: float  # resting bend before the rep
    start_s: float  # crossed START_DEG past resting on the way up
    top_s: float  # highest bend
    end_s: float  # back below END_DEG
    top_deg: float  # highest elbow bend
    upper_start_deg: float  # upper arm angle when the rep started
    upper_max_deg: float  # most forward the upper arm went during the rep
    upper_min_deg: float  # most backward (a swing throws the upper arm back, then forward)
    samples: list[tuple[float, float, float]] = field(repr=False, default_factory=list)

    @property
    def lift_s(self) -> float:
        return self.top_s - self.start_s

    @property
    def lower_s(self) -> float:
        return self.end_s - self.top_s

    @property
    def upper_forward_deg(self) -> float:
        """How far the elbow drifted forward during the rep."""
        return self.upper_max_deg - self.upper_start_deg

    @property
    def hand_rise_deg(self) -> float:
        """How far the forearm rose against gravity: elbow bend plus upper arm, so it says
        how high the hand got. A full curl brings the elbow slightly forward at the top,
        which the elbow bend alone doesn't see; a partial rep stops short on both."""
        if not self.samples:
            return self.top_deg - self.rest_deg
        return max(f + u for _, f, u in self.samples) - (self.rest_deg + self.upper_start_deg)


class RepTracker:
    """Feed (time, elbow bend, upper-arm angle) for one arm; returns a Rep when one ends."""

    def __init__(self, arm: int) -> None:
        self.arm = arm
        self.state = "relaxed"
        self.count = 0
        self._rep: dict | None = None
        self.rest: float | None = None
        self._t: float | None = None

    def update(self, t_s: float, flexion: float, upper: float) -> Rep | None:
        dt = 0.0 if self._t is None else t_s - self._t
        self._t = t_s
        rest = flexion if self.rest is None else min(flexion, self.rest + REST_RISE_DPS * dt)
        self.rest = max(rest, REST_FLOOR_DEG)
        if self._rep is None:
            if flexion > self.rest + START_DEG:
                self.state = "lifting"
                self._rep = {
                    "rest_deg": self.rest, "start_s": t_s, "top_s": t_s, "top_deg": flexion,
                    "upper_start_deg": upper, "upper_max_deg": upper, "upper_min_deg": upper,
                    "samples": [],
                }
            return None
        rep = self._rep
        rep["samples"].append((t_s, flexion, upper))
        rep["upper_max_deg"] = max(rep["upper_max_deg"], upper)
        rep["upper_min_deg"] = min(rep["upper_min_deg"], upper)
        if flexion > rep["top_deg"]:
            rep["top_deg"], rep["top_s"] = flexion, t_s
        elif flexion < rep["top_deg"] - TOP_DROP_DEG:
            self.state = "lowering"
        lowered = rep["top_deg"] - END_FRACTION * (rep["top_deg"] - rep["rest_deg"])
        if flexion < max(rep["rest_deg"] + END_DEG, lowered):
            self._rep, self.state = None, "relaxed"
            too_small = rep["top_deg"] - rep["rest_deg"] < MIN_RANGE_DEG
            if too_small or t_s - rep["start_s"] < MIN_REP_S:
                return None
            self.count += 1
            return Rep(arm=self.arm, number=self.count, end_s=t_s, **rep)
        return None
