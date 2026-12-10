"""Fault #6, fatigue: decision-level fusion of the IMU and the pulse sensor (PPG).

Two independent votes, each from a different sensor, combined into one decision:
  IMU vote  "slowing": within a set, the last reps lift more slowly than the first ones.
            Losing lifting speed is the standard sign of a muscle tiring (velocity loss).
  PPG vote  "heart":   between sets, standing still, the heart rate is well above your
            resting rate.
Either vote raises the fatigue cue, and the cue says which. Missing fatigue risks injury,
while a false alarm only costs an extra rest, so the decision leans towards warning.

Heart rate needs the arm still (moving the arm moves the blood under the sensor and
swamps the pulse), so it's measured between sets, not during reps.
"""

from __future__ import annotations

from dataclasses import dataclass
from statistics import median

import numpy as np
from scipy.signal import butter, sosfiltfilt

from analysis.reps import Rep

PPG_FS = 200.0  # PPG readings per second
HR_BAND_HZ = (0.8, 2.5)  # 48-150 beats per minute (standing, between sets)
MIN_PULSE_QUALITY = 0.3  # how alike one beat is to the next (0-1); below this, no reading
MIN_HR_WINDOW_S = 8.0  # shorter windows can't resolve the pulse reliably
SLOWING_FRACTION = 0.20  # last reps' lift 20 % longer than the first reps'
HEART_EXTRA_BPM = 15.0  # heart rate this far above resting
SET_EDGE_REPS = 3  # compare the first 3 and the last 3 reps of a set


def heart_rate_bpm(ir: np.ndarray, fs: float = PPG_FS) -> float | None:
    """Heart rate from a still stretch of PPG infrared readings, or None if the pulse
    isn't clear enough to trust.

    1. Keep only rhythms between 48 and 150 beats per minute (band-pass).
    2. Slide the signal against itself (autocorrelation): it matches itself best when
       shifted by one beat. The shift with the best match is the beat length.
    3. How well it matches (0-1) is the pulse quality. On the biceps the pulse is weak,
       so readings under MIN_PULSE_QUALITY are refused rather than guessed.
    """
    ir = np.asarray(ir, dtype=float)
    if len(ir) < MIN_HR_WINDOW_S * fs:
        raise ValueError(f"need at least {MIN_HR_WINDOW_S:.0f} s of PPG for a heart rate")
    sos = butter(3, HR_BAND_HZ, btype="band", fs=fs, output="sos")
    x = sosfiltfilt(sos, ir - ir.mean())
    ac = np.correlate(x, x, "full")[len(x) - 1:]
    if ac[0] <= 0:
        return None
    ac /= ac[0]
    lo, hi = int(fs / HR_BAND_HZ[1]), int(fs / HR_BAND_HZ[0])
    lag = lo + int(np.argmax(ac[lo:hi]))
    if ac[lag] < MIN_PULSE_QUALITY:
        return None
    return float(60.0 * fs / lag)


def slowing(set_reps: list[Rep]) -> float | None:
    """How much longer the last reps' lifts took than the first reps' (0.25 = 25 % longer).
    None if the set is too short to compare (fewer than 2 x SET_EDGE_REPS reps)."""
    if len(set_reps) < 2 * SET_EDGE_REPS:
        return None
    first = median(r.lift_s for r in set_reps[:SET_EDGE_REPS])
    last = median(r.lift_s for r in set_reps[-SET_EDGE_REPS:])
    return last / first - 1.0


@dataclass(frozen=True)
class FatigueVerdict:
    slowing: float | None  # fraction, None if the set was too short
    heart_bpm: float | None  # between-set heart rate, None if not measured
    rest_bpm: float | None
    slowing_vote: bool
    heart_vote: bool

    @property
    def fatigued(self) -> bool:
        return self.slowing_vote or self.heart_vote

    @property
    def reason(self) -> str:
        votes = [name for name, v in (("slowing", self.slowing_vote),
                                      ("heart rate", self.heart_vote)) if v]
        return " and ".join(votes) or "none"


def fatigue(set_reps: list[Rep], heart_bpm: float | None = None,
            rest_bpm: float | None = None) -> FatigueVerdict:
    """Combine the two votes for one set (one arm's reps, in order)."""
    s = slowing(set_reps)
    heart_vote = (heart_bpm is not None and rest_bpm is not None
                  and heart_bpm - rest_bpm >= HEART_EXTRA_BPM)
    return FatigueVerdict(s, heart_bpm, rest_bpm,
                          slowing_vote=s is not None and s >= SLOWING_FRACTION,
                          heart_vote=heart_vote)
