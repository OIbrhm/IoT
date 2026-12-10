"""The app's fusion actions: decisions made from more than one sensor, each with its reason.

Spotter's sensor fusion, by level (report: "data fusion"):
1. Sensor level: gyro + accelerometer -> arm angles (analysis/arm_angles.py). Drives every
   fault cue.
2. Feature level: pulse (PPG) + motion features -> muscle effort estimate
   (analysis/activation.py, LiveEffort below). Weak on its own (R^2 near zero on several
   held-out sessions), so it is only ever one vote.
3. Decision level: separate verdicts combined into one action:
   - End set call: effort falling + reps slowing + momentum (swing/drift); any 2 of the
     3, but effort alone can never fire it.
   - Fatigue: reps slowing OR heart rate up (analysis/fatigue.py).
   - Rest timer: the pulse decides when the next set can start.
   - Next load: rep speed loss + the fatigue votes + faults.
   - Estimated RPE: rep speed loss (velocity-based training) + heart-rate rise.
Every function returns its reason as plain words, so the app can show why it fired.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from statistics import median

import numpy as np

EDGE = 3  # reps at each end of a set compared for slowing (as analysis/fatigue.py)
SLOW_VOTE = 1.25  # last reps' lift this many times the first reps' = slowing vote
MIN_CALL_REPS = 6  # no last-rep call before this many reps: early reps are still warming up
EFFORT_DROP = 0.80  # last reps' effort below this fraction of the first reps' = effort vote
MOMENTUM = ("swing", "drift")
REST_EXTRA_BPM = 20  # ready to go when heart rate is back within rest + this
REST_MIN_S, REST_MAX_S = 45.0, 180.0
LOAD_STEP_KG = 1.0
MODEL_FILE = Path("data/processed/activation_model.joblib")


def _lifts(reps: list[dict]) -> list[float]:
    return [r["lift_s"] for r in reps]


def loss_words(loss: float | None) -> str:
    if loss is None:
        return "speed loss n/a"
    if loss < 0:
        return f"last reps {-loss:.0%} faster than the first"
    return f"speed loss {loss:.0%}"


def speed_loss(reps: list[dict]) -> float | None:
    """How much slower the last reps lifted than the first ones, as a fraction of speed.

    Speed is taken as 1 / lift time (the same angle each rep), so a lift going 1.0 s -> 1.25 s
    is a 20 % speed loss. None with fewer than 4 reps.
    """
    lifts = _lifts(reps)
    if len(lifts) < 4:
        return None
    n = min(EDGE, len(lifts) // 2)
    first, last = median(lifts[:n]), median(lifts[-n:])
    return 1 - first / last


@dataclass
class EndSetCall:
    fire: bool
    votes: dict[str, bool]
    reason: str


def end_set_call(reps: list[dict], efforts: list[float | None],
                 last_faults: list[str]) -> EndSetCall:
    """Should the lifter stop after this rep? reps: this set's right-arm reps so far;
    efforts: the effort estimate per rep (None if unknown); last_faults: the last rep's."""
    votes = {"slowing": False, "effort": False, "momentum": False}
    words = []
    lifts = _lifts(reps)
    if len(lifts) < MIN_CALL_REPS:
        return EndSetCall(False, votes, f"waiting for {MIN_CALL_REPS} reps")
    if len(lifts) >= 4:
        n = min(EDGE, len(lifts) // 2)
        ratio = median(lifts[-2:]) / median(lifts[:n])
        votes["slowing"] = ratio >= SLOW_VOTE
        words.append(f"lift {ratio - 1:+.0%}")
    known = [e for e in efforts if e is not None]
    if len(known) >= 4:
        n = min(EDGE, len(known) // 2)
        ratio = median(known[-2:]) / max(median(known[:n]), 1e-6)
        votes["effort"] = ratio <= EFFORT_DROP
        words.append(f"effort {ratio - 1:+.0%}")
    moved = [f for f in last_faults if f in MOMENTUM]
    votes["momentum"] = bool(moved)
    if moved:
        words.append(" + ".join(moved))
    count = sum(votes.values())
    fire = count >= 2 and (votes["slowing"] or votes["momentum"])
    reason = ", ".join(words) if words else "too few reps yet"
    return EndSetCall(fire, votes, reason)


@dataclass
class RestTimer:
    """Between sets: ready when the heart rate is back near resting, or after 3 min."""

    rest_bpm: float | None
    started_s: float
    heart: list[tuple[float, float]] = field(default_factory=list)  # (time, bpm)

    def update(self, t_s: float, bpm: float | None) -> None:
        if bpm is not None:
            self.heart.append((t_s, bpm))

    def state(self, t_s: float) -> dict:
        waited = t_s - self.started_s
        bpm = self.heart[-1][1] if self.heart else None
        target = None if self.rest_bpm is None else self.rest_bpm + REST_EXTRA_BPM
        if waited >= REST_MAX_S:
            ready, reason = True, f"{REST_MAX_S / 60:.0f} min rested"
        elif waited < REST_MIN_S:
            ready, reason = False, f"rest at least {REST_MIN_S:.0f} s"
        elif bpm is None or target is None:
            ready, reason = False, "no heart rate: resting the full 3 min"
        elif bpm <= target:
            ready, reason = True, f"heart rate {bpm:.0f} bpm, back under {target:.0f}"
        else:
            ready, reason = False, f"heart rate {bpm:.0f} bpm, waiting for {target:.0f}"
        return {"waited_s": waited, "bpm": bpm, "target_bpm": target, "ready": ready,
                "reason": reason, "max_s": REST_MAX_S}


@dataclass
class LoadSuggestion:
    change_kg: float
    reason: str


def next_load(reps: list[dict], fatigued: bool, fault_count: int) -> LoadSuggestion:
    """+1 kg, same or -1 kg for the next set, from speed loss, fatigue and faults."""
    loss = speed_loss(reps)
    loss_txt = loss_words(loss)
    share = fault_count / max(len(reps), 1)
    if fatigued or (loss is not None and loss > 0.30) or share > 0.4:
        why = "fatigued" if fatigued else (loss_txt if loss is not None and loss > 0.30
                                           else f"{fault_count} faulty reps")
        return LoadSuggestion(-LOAD_STEP_KG, why)
    if loss is not None and loss < 0.10 and fault_count <= 1 and len(reps) >= 6:
        return LoadSuggestion(LOAD_STEP_KG, f"{loss_txt}, form held")
    return LoadSuggestion(0.0, f"{loss_txt}, {fault_count} faulty reps")


def estimated_rpe(reps: list[dict], heart_bpm: float | None,
                  rest_bpm: float | None) -> tuple[float | None, str]:
    """RPE from rep speed loss (about 10 % speed loss per rep in reserve, from
    velocity-based training) plus half a point if the heart rate rose over 25 bpm."""
    loss = speed_loss(reps)
    if loss is None:
        return None, "too few reps"
    in_reserve = max(0.0, 4.0 - max(loss, 0.0) / 0.10)  # 0 % -> 4 RIR, 40 % -> 0 RIR
    rpe = 10 - in_reserve
    why = f"{loss_words(loss)} → about {in_reserve:.0f} reps in reserve"
    if heart_bpm is not None and rest_bpm is not None and heart_bpm - rest_bpm > 25:
        rpe += 0.5
        why += f", heart +{heart_bpm - rest_bpm:.0f} bpm"
    return float(np.clip(round(rpe * 2) / 2, 6, 10)), why


class LiveEffort:
    """The activation model, run live on the right band's last seconds of PPG and motion.

    Same features as analysis/activation.py (1 s window, PPG relative to the 10 s before).
    """

    WINDOW_S, BASE_S, KEEP_S = 1.0, 10.0, 12.0

    def __init__(self, model_file: Path = MODEL_FILE) -> None:
        self.model = None
        if model_file.exists():
            import joblib

            saved = joblib.load(model_file)
            self.model, self.features = saved["model"], saved["features"]
        self.ppg: list[tuple[float, float, float]] = []  # (t, ir, red)
        self.imu: list[tuple[float, float, float, float]] = []  # (t, flexion, upper, |acc|)

    def add_ppg(self, t_s: float, ir: float, red: float) -> None:
        self.ppg.append((t_s, ir, red))
        if len(self.ppg) > 3000:
            self.ppg = [p for p in self.ppg if p[0] > t_s - self.KEEP_S]

    def add_imu(self, t_s: float, flexion: float, upper: float, acc_g: float) -> None:
        self.imu.append((t_s, flexion, upper, acc_g))
        if len(self.imu) > 1500:
            self.imu = [p for p in self.imu if p[0] > t_s - self.KEEP_S]

    def estimate(self, end_s: float) -> float | None:
        """Effort (EMG relative to the calibration reps, 1.0 = calibration level) for the
        second ending at end_s; None without the model or enough data."""
        if self.model is None:
            return None
        from scipy.signal import butter, sosfiltfilt

        p = np.array([x for x in self.ppg if end_s - self.BASE_S <= x[0] < end_s])
        m = np.array([x for x in self.imu if end_s - self.WINDOW_S <= x[0] < end_s])
        if len(p) < 400 or len(m) < 50:
            return None
        win = p[:, 0] >= end_s - self.WINDOW_S
        ir, red = p[:, 1], p[:, 2]
        ir0, red0 = np.median(ir), np.median(red)
        pulse = sosfiltfilt(butter(2, [0.7, 3.5], btype="band", fs=200, output="sos"),
                            ir - ir.mean())
        irw, redw = ir[win], red[win]
        q = max(len(irw) // 4, 1)
        row = {
            "ir_level": 100 * (irw.mean() / ir0 - 1),
            "ir_slope": 100 * (irw[-q:].mean() - irw[:q].mean()) / ir0,
            "ir_pulse": 100 * pulse[win].std() / ir0,
            "red_level": 100 * (redw.mean() / red0 - 1),
            "red_slope": 100 * (redw[-q:].mean() - redw[:q].mean()) / red0,
            "flexion": m[:, 1].mean(),
            "flexion_speed": np.abs(np.diff(m[:, 1])).mean() * 100,
            "upper": m[:, 2].mean(),
            "wrist_jolt": np.abs(m[:, 3] - 1).mean(),
        }
        import pandas as pd

        x = pd.DataFrame([row])[self.features]
        return float(max(self.model.predict(x)[0], 0.0))
