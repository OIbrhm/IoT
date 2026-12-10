"""Upper-arm and elbow angles from the two IMUs on an arm (ADR-012).

Each sensor's gravity direction comes from the complementary filter (`ComplementaryGravity`:
gyro for quick turns, accelerometer for the long run), the default in `AngleTracker`.
`GravityEstimate` (accelerometer alone, causal low-pass: blurs fast movement) is kept for
the comparison in the report: with it the fault rules score 69 % instead of 83 %.

How the angles are measured
1. Accelerometer calibration (analysis/calibration.py) corrects each sensor's offset and scale.
2. Pose calibration, each session (the straps move): with the arm hanging, gravity in each
   sensor's frame points down that segment ("down"); with the segment pointing forward,
   gravity gives the second direction ("forward"). Upper arm: the pose_forward pose.
   Forearm: the pose_90 pose (upper arm down, forearm forward).
3. A segment's angle = the angle of measured gravity within that down/forward plane:
   0 = hanging, 90 = pointing forward, 180 = pointing up. Positive = forward.
4. Elbow flexion = forearm angle - upper-arm angle (0 = straight, about 140 = fully curled).
   This assumes the arm moves in the forward plane, which is true for a curl.
Only past readings are used (causal), so the same code can run live and be ported to C.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from analysis.calibration import ACCEL_LSB_PER_G, GYRO_LSB_PER_DPS, SITES, apply

FS = 100.0  # IMU readings per second
CUTOFF_HZ = 2.0  # gravity low-pass: curls are under ~1 Hz, the jolts of a rep are faster
POSE_SEARCH_S = 10.0  # look for the stillest second this long after a pose is called
CALIBRATION_FILE = Path("data/processed/calibration.json")
TAU_S = 0.5          # how long the gyro is trusted alone before the accelerometer pulls it back
TRUST_BAND_G = 0.15  # use the accelerometer only when |a| is within this of 1 g (not jolting)


def accel_g(row, site: str) -> np.ndarray:
    """One reading's acceleration in g, raw (before calibration)."""
    return np.array([row[f"{site}_a{x}"] for x in "xyz"], dtype=float) / ACCEL_LSB_PER_G


def gyro_dps(row, site: str) -> np.ndarray:
    """One reading's turn rate in deg/s, raw (gyro offset not yet removed)."""
    return np.array([row[f"{site}_g{x}"] for x in "xyz"], dtype=float) / GYRO_LSB_PER_DPS


@dataclass(frozen=True)
class SegmentAxes:
    """A segment's 'down' and 'forward' directions in its sensor's frame (unit vectors)."""

    down: np.ndarray
    forward: np.ndarray  # made at right angles to down

    @classmethod
    def from_poses(cls, hanging: np.ndarray, pointing_forward: np.ndarray) -> SegmentAxes:
        down = hanging / np.linalg.norm(hanging)
        fwd = pointing_forward - (pointing_forward @ down) * down
        return cls(down=down, forward=fwd / np.linalg.norm(fwd))

    def angle_deg(self, gravity: np.ndarray) -> float:
        """0 = hanging, 90 = forward, 180 = up."""
        return math.degrees(math.atan2(gravity @ self.forward, gravity @ self.down))


class GravityEstimate:
    """Causal estimate of the gravity direction for one sensor.

    Accelerometer only: a first-order low-pass on the calibrated accelerometer. Kept as
    the baseline the complementary filter is compared against.
    """

    def __init__(self, offset, scale, gyro_bias_dps=(0.0, 0.0, 0.0),
                 cutoff_hz: float = CUTOFF_HZ, fs: float = FS) -> None:
        self.offset, self.scale = offset, scale
        self.alpha = 1.0 - math.exp(-2.0 * math.pi * cutoff_hz / fs)
        self.g: np.ndarray | None = None

    def update(self, acc_g: np.ndarray, gyro_dps: np.ndarray | None = None) -> np.ndarray:
        a = apply(acc_g, self.offset, self.scale)
        self.g = a if self.g is None else self.g + self.alpha * (a - self.g)
        return self.g


class ComplementaryGravity:
    """Gravity direction in one sensor's frame: gyro for quick turns, accelerometer long term."""

    def __init__(self, offset, scale, gyro_bias_dps=(0.0, 0.0, 0.0), tau_s=TAU_S, fs=FS):
        self.offset, self.scale = offset, scale
        self.bias = np.asarray(gyro_bias_dps, dtype=float)
        self.dt = 1.0 / fs
        self.k = self.dt / (tau_s + self.dt)  # accelerometer's share each step (about 0.02)
        self.g = None

    def update(self, acc_g, gyro_dps=None):
        a = apply(acc_g, self.offset, self.scale)
        size = np.linalg.norm(a)
        if self.g is None:  # first reading: start from the accelerometer
            self.g = a / size
            return self.g
        # 1. Predict with the gyro. Seen from the sensor, a fixed direction (gravity)
        #    turns the opposite way to the sensor: dg/dt = g x w  (w in rad/s)
        w = np.radians(np.asarray(gyro_dps, dtype=float) - self.bias)
        g = self.g + np.cross(self.g, w) * self.dt
        g /= np.linalg.norm(g)
        # 2. Correct a little towards the accelerometer, but only when it is reading
        #    about 1 g; during a jolt it measures the jolt, not gravity.
        if abs(size - 1.0) < TRUST_BAND_G:
            g = (1 - self.k) * g + self.k * (a / size)
            g /= np.linalg.norm(g)
        self.g = g
        return g


@dataclass
class ArmAngles:
    upper_deg: float  # upper arm from hanging, + forward (elbow drift shows here)
    forearm_deg: float  # forearm from hanging, + forward
    flexion_deg: float  # elbow bend: 0 straight


class AngleTracker:
    """Feed one arm's IMU readings in order; get its angles after each."""

    def __init__(self, axes: dict[str, SegmentAxes], accel_cal: dict[str, dict],
                 gyro_bias: dict[str, np.ndarray] | None = None,
                 estimator: type = None) -> None:
        self.axes = axes
        bias = gyro_bias or {s: np.zeros(3) for s in SITES}
        make = estimator or ComplementaryGravity
        self.gravity = {
            s: make(accel_cal[s]["offset_g"], accel_cal[s]["scale"], bias[s]) for s in SITES
        }

    def update(self, row) -> ArmAngles:
        g = {s: self.gravity[s].update(accel_g(row, s), gyro_dps(row, s)) for s in SITES}
        upper = self.axes["upper"].angle_deg(g["upper"])
        forearm = self.axes["wrist"].angle_deg(g["wrist"])
        flexion = (forearm - upper + 180.0) % 360.0 - 180.0  # keep within +-180 (no wrap jumps)
        return ArmAngles(upper, forearm, flexion)


# ---------------------------------------------------------------- calibration inputs
def load_accel_calibration(path: Path = CALIBRATION_FILE) -> dict[int, dict[str, dict]]:
    """{arm: {site: {"offset_g", "scale"}}} from analysis/calibration.py's output."""
    imus = json.loads(path.read_text())["imus"]
    out: dict[int, dict[str, dict]] = {}
    for key, r in imus.items():  # "arm0_upper"
        arm, site = int(key[3]), key.split("_")[1]
        out.setdefault(arm, {})[site] = {"offset_g": r["offset_g"], "scale": r["scale"]}
    return out


def stillest_mean(imu_arm: pd.DataFrame, t_col: str, start_s: float, stop_s: float,
                  kind: str = "a") -> dict:
    """Mean raw reading per site over the stillest 1 s between start and stop:
    acceleration in g (kind "a") or turn rate in deg/s (kind "g", the gyro offset)."""
    win = imu_arm[(imu_arm[t_col] >= start_s) & (imu_arm[t_col] < stop_s)]
    if len(win) < FS:
        raise ValueError(f"no readings between {start_s:.0f} and {stop_s:.0f} s")
    speed = sum(
        np.linalg.norm(win[[f"{s}_g{x}" for x in "xyz"]].to_numpy(float), axis=1)
        for s in SITES
    ) / GYRO_LSB_PER_DPS
    moving = np.convolve(speed, np.ones(int(FS)) / FS, mode="valid")  # 1 s average
    i = int(np.argmin(moving))
    still = win.iloc[i : i + int(FS)]
    unit = ACCEL_LSB_PER_G if kind == "a" else GYRO_LSB_PER_DPS
    return {
        s: still[[f"{s}_{kind}{x}" for x in "xyz"]].to_numpy(float).mean(axis=0) / unit
        for s in SITES
    }


def gyro_bias(imu_arm: pd.DataFrame, t_col: str, pose_times: dict[str, float]) -> dict:
    """Gyro offset per site (deg/s): its average while the arm hangs still in pose_down."""
    start = pose_times["pose_down"]
    return stillest_mean(imu_arm, t_col, start, start + POSE_SEARCH_S, kind="g")


def pose_axes(
    imu_arm: pd.DataFrame, t_col: str, pose_times: dict[str, float], accel_cal: dict[str, dict]
) -> dict[str, SegmentAxes]:
    """Segment axes for one arm from the pose_down, pose_forward and pose_90 times (s)."""

    def pose(name: str) -> dict:
        start = pose_times[name]
        later = [t for t in pose_times.values() if t > start]
        stop = min([start + POSE_SEARCH_S, *later])
        raw = stillest_mean(imu_arm, t_col, start, stop)
        return {s: apply(raw[s], accel_cal[s]["offset_g"], accel_cal[s]["scale"]) for s in SITES}

    down, forward, ninety = pose("pose_down"), pose("pose_forward"), pose("pose_90")
    return {
        "upper": SegmentAxes.from_poses(down["upper"], forward["upper"]),
        "wrist": SegmentAxes.from_poses(down["wrist"], ninety["wrist"]),
    }


# ---------------------------------------------------------------- calibration without poses
STILL_DPS = 8.0  # both sensors turning slower than this on average for a second = still
REP_UP_DEG, REP_DOWN_DEG, REP_TOP_DEG = 60.0, 35.0, 80.0  # forearm tilt from hanging
REBOUND_DEG = 15.0  # rising this far from a dip under REP_UP_DEG: the next curl has begun
CALIBRATION_CURLS = 3
# A curl moves the upper arm little (10-39 deg in the recorded calibration reps, the most
# under load); 60-98 deg means "down" was taken with the arms parked elsewhere.
UPPER_MAX_DEG = 50.0
MAX_CURL_S = 6.0  # longer than this is a held position, not a curl: ignored
CURL_GAP_S = 5.0  # calibration curls further apart than this aren't one go
WEAK_UPPER = math.sin(math.radians(4))  # elbow moved forward less than ~4 deg: direction weak


class RepCalibration:
    """Strap directions for one arm without poses, from a still moment and 3 curls.

    1. "Down": the last still second before the first curl, arm hanging (also the gyro
       offset, since the arm isn't turning). It keeps updating until a curl is counted;
       after that it is trusted ("proven": a full curl went out from it and came back).
    2. Curls are found from the forearm's tilt away from "down" (unsigned, so it needs no
       "forward" yet): above 60 deg starts one, back under 35 deg ends it (or, in quick
       reps that don't fully straighten, turning back up from a dip under 60 deg ends it
       at the bottom of the dip and starts the next). A curl counts
       if it went past 80 deg within 6 s. The 3 must be back to back (under 5 s apart);
       a longer gap starts the count again from the next curl.
    3. "Forward": where gravity points at the top of each curl. A curl swings the forearm
       through exactly the down/forward plane; the elbow drifts a little forward too
       (10-39 deg in the calibration reps), which gives the upper arm's forward.
    4. Before any curl has counted, "down" may be wrong (arms parked, not hanging):
       - a "curl" that moves the upper arm over 50 deg starts everything again;
       - a "lift" over 6 s that comes to rest takes "down" again from that rest.
       (`restarts` counts these.) Once "down" is proven, both are just skipped. With
       keep_first_still (offline: "down" given from the hanging pose) they are skipped too.
    Feed readings in order; `done` is True while the last 3 curls are back to back.
    """

    def __init__(self, accel_cal: dict[str, dict], keep_first_still: bool = False) -> None:
        self.cal = accel_cal
        self.keep_first_still = keep_first_still  # True: the first still second is "down"
        self.window: list[tuple[dict, dict, float]] = []  # last second: acc, gyro, speed
        self.down: dict[str, np.ndarray] | None = None
        self.bias: dict[str, np.ndarray] | None = None
        self.still_s: float | None = None  # when the "down" second ended
        self.gravity: dict[str, ComplementaryGravity] | None = None
        self.curls: list[tuple[float, float, dict[str, np.ndarray]]] = []  # start, end, top g
        self.proven = False  # a curl has counted from this "down"
        self.lifting = False
        self.top: tuple[float, dict[str, np.ndarray]] | None = None
        self.low: tuple[float, float] | None = None  # lowest tilt since the top, and when
        self.lift_start_s = 0.0
        self.restarts = 0

    @property
    def tops(self) -> list[dict[str, np.ndarray]]:
        return [g for *_, g in self.curls]

    @property
    def done(self) -> bool:
        return len(self.curls) >= CALIBRATION_CURLS

    @property
    def first_curl_s(self) -> float:
        return self.curls[0][0]

    @property
    def last_curl_s(self) -> float:
        return self.curls[-1][1]

    def _restart(self) -> None:
        self.window, self.curls, self.proven = [], [], False
        self.down = self.bias = self.gravity = self.still_s = None
        self.lifting, self.top = False, None
        self.restarts += 1

    def update(self, t_s: float, row) -> bool:
        acc = {s: accel_g(row, s) for s in SITES}
        gyr = {s: gyro_dps(row, s) for s in SITES}
        self.window.append((acc, gyr, sum(float(np.linalg.norm(gyr[s])) for s in SITES)))
        if len(self.window) > FS:
            self.window.pop(0)
        still = len(self.window) == FS and self._still()
        fixed = self.proven or (self.keep_first_still and self.down is not None)
        if still and not fixed and not self.lifting:  # before the first curl
            self._set_down(t_s)
        elif still and not fixed and self.lifting and t_s - self.lift_start_s > MAX_CURL_S:
            window = self.window  # parked away from "down" for long: "down" was wrong
            self._restart()
            self.window = window
            self._set_down(t_s)
        if self.gravity is None:
            return False
        g = {s: self.gravity[s].update(acc[s], gyr[s]) for s in SITES}
        tilt = math.degrees(math.acos(float(np.clip(g["wrist"] @ self.down["wrist"], -1, 1))))
        if not self.lifting and tilt > REP_UP_DEG:
            self.lifting, self.top, self.low, self.lift_start_s = True, (tilt, g), None, t_s
        elif self.lifting:
            if self.low is None and tilt > self.top[0]:
                self.top = (tilt, g)
            elif self.low is None and tilt < self.top[0] - REBOUND_DEG:
                self.low = (tilt, t_s)  # on the way down
            elif self.low is not None and tilt < self.low[0]:
                self.low = (tilt, t_s)
            if tilt < REP_DOWN_DEG:
                self.lifting = False
                self._curl_ended(t_s)
            elif (self.low is not None and self.low[0] < REP_UP_DEG
                  and tilt > self.low[0] + REBOUND_DEG):  # quick rep: back up before straight
                low_s = self.low[1]
                self._curl_ended(low_s)
                if self.gravity is not None:  # (a restart clears it)
                    self.lifting, self.top, self.low = True, (tilt, g), None
                    self.lift_start_s = low_s
        return self.done

    def _curl_ended(self, t_s: float) -> None:
        top_tilt, top_g = self.top
        upper = math.degrees(math.acos(float(np.clip(
            top_g["upper"] @ self.down["upper"], -1, 1))))
        if upper > UPPER_MAX_DEG:
            if not (self.proven or self.keep_first_still):
                self._restart()
            return
        if top_tilt <= REP_TOP_DEG or t_s - self.lift_start_s > MAX_CURL_S:
            return
        if self.curls and self.lift_start_s - self.curls[-1][1] > CURL_GAP_S:
            self.curls = []  # not back to back: count again from this one
        self.curls = [*self.curls, (self.lift_start_s, t_s, top_g)][-CALIBRATION_CURLS:]
        self.proven = True

    def _still(self) -> bool:
        return np.mean([speed for *_, speed in self.window]) < STILL_DPS * len(SITES)

    def _set_down(self, t_s: float) -> None:
        mean_acc = {s: np.mean([a[s] for a, *_ in self.window], axis=0) for s in SITES}
        self.down = {}
        for s in SITES:
            a = apply(mean_acc[s], self.cal[s]["offset_g"], self.cal[s]["scale"])
            self.down[s] = a / np.linalg.norm(a)
        self.bias = {s: np.mean([gy[s] for _, gy, _ in self.window], axis=0) for s in SITES}
        self.gravity = {s: ComplementaryGravity(self.cal[s]["offset_g"], self.cal[s]["scale"],
                                                self.bias[s]) for s in SITES}
        self.still_s = t_s

    def axes(self) -> dict[str, SegmentAxes]:
        top = {s: np.mean([t[s] for t in self.tops], axis=0) for s in SITES}
        return {s: SegmentAxes.from_poses(self.down[s], top[s]) for s in SITES}

    def upper_is_weak(self) -> bool:
        """True if the elbow hardly moved forward, so the upper arm's forward is a guess."""
        top = np.mean([t["upper"] for t in self.tops], axis=0)
        side = top - (top @ self.down["upper"]) * self.down["upper"]
        return float(np.linalg.norm(side)) < WEAK_UPPER
