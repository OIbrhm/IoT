"""The live loop: angles -> reps -> (fault rules) -> sounds and speech on the laptop.

Replay a recorded session as if it were arriving from the bands, and hear what the
laptop thinks is happening. Times are VIDEO times, so you can play the video alongside:

    uv run python -m gateway.coach s15_curl_2 --from 5:15            set B, real speed
    uv run python -m gateway.coach s15_curl_2 --from 4:15 --to 5:00 --say reps
    uv run python -m gateway.coach s15_curl_2 --speed 0 --quiet      as fast as possible, print only

--say states  says relaxed / lifting / lowering on every change (chatty: for checking reps)
--say reps    says each finished rep's number and arm
--say faults  only the fault cues (the default when coaching)

Fault rules (analysis/faults.py): the first 3 reps on each arm after the calibration cue
set that arm's baseline; after that each rep is paired with the other arm's (or waits
PAIR_WINDOW_S for it), checked, and the first fault in priority order is beeped with the
planned vibration pattern for the arm at fault and named aloud (gateway/speaker.py).
"""

from __future__ import annotations

import argparse
import time
from collections import deque
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd

from analysis.arm_angles import (
    AngleTracker,
    RepCalibration,
    gyro_bias,
    load_accel_calibration,
    pose_axes,
)
from analysis.fatigue import MIN_HR_WINDOW_S, PPG_FS, FatigueVerdict, fatigue, heart_rate_bpm
from analysis.faults import PAIR_WINDOW_S, SIDE_NAME, Baseline, Fault, classify, main_fault
from analysis.labels import load_log, video_seconds
from analysis.reps import Rep, RepTracker
from gateway.clock_sync import load
from gateway.speaker import SIDE, Speaker

DATA = Path("data/raw")
CALIBRATION_REPS = 3
SET_GAP_S = 8.0  # no rep for this long ends a set; the pulse is read over this still gap
MIN_SET_REPS = 4  # shorter "sets" (a stray rep or two) aren't judged for fatigue


class Coach:
    """Per-arm angle and rep trackers; speaks what it sees."""

    def __init__(self, trackers: dict[int, AngleTracker], speaker: Speaker | None, say: str,
                 video_offset_s: float = 0.0, calibration_s: float | None = None,
                 rest_bpm: float | None = None):
        self.angles = trackers
        self.video_offset_s = video_offset_s  # only for printing video times
        self.reps = {arm: RepTracker(arm) for arm in trackers}
        self.speaker, self.say = speaker, say
        self.finished: list[Rep] = []
        # Reps starting after calibration_s (None = not cued yet) set the baselines
        self.calibration_s = calibration_s
        self.calibration: dict[int, list[Rep]] = {arm: [] for arm in trackers}
        self.base: dict[int, Baseline] = {}
        self.waiting: dict[int, Rep] = {}  # a rep whose partner on the other arm may come
        self.verdicts: list[tuple[Rep | None, Rep | None, list[Fault]]] = []
        # Fatigue (#6): the right arm's reps in the current set, and the latest PPG
        self.rest_bpm = rest_bpm
        self.set_reps: list[Rep] = []
        self.faulty: set[int] = set()  # ids of reps in this set that had a fault
        self.ppg: deque[float] = deque(maxlen=int(PPG_FS * 12))
        self.fatigue: list[FatigueVerdict] = []
        # The app server listens here: listener(kind, data) for "rep", "calibrated",
        # "verdict" and "set_end". The terminal tools leave it unset.
        self.listener = None
        self.latest: dict[int, object] = {}  # each arm's latest ArmAngles

    def _emit(self, kind: str, data: dict) -> None:
        if self.listener is not None:
            self.listener(kind, data)

    def on_ppg(self, ir: float) -> None:
        """One PPG infrared reading (right band), in order."""
        self.ppg.append(ir)

    def on_imu(self, arm: int, t_s: float, row) -> None:
        a = self.angles[arm].update(row)
        self.latest[arm] = a
        tracker = self.reps[arm]
        before = tracker.state
        rep = tracker.update(t_s, a.flexion_deg, a.upper_deg)
        if self.say == "states" and tracker.state != before:
            self._speak_state(f"{tracker.state} {SIDE[arm]}")
        if rep is not None:
            self.on_rep(rep)
        if arm == 0 and self.set_reps and t_s - self.set_reps[-1].end_s > SET_GAP_S:
            self._end_set()
        # A rep that waited long enough for a partner is checked alone
        for other, old in list(self.waiting.items()):
            if t_s - old.end_s > PAIR_WINDOW_S:
                del self.waiting[other]
                self._check(old if other == 0 else None, old if other == 1 else None)

    def on_rep(self, rep: Rep) -> None:
        self.finished.append(rep)
        v = rep.start_s + self.video_offset_s
        back = rep.upper_min_deg - rep.upper_start_deg
        print(
            f"{int(v // 60)}:{v % 60:04.1f} rep {rep.number:2d} {SIDE[rep.arm]:5s} "
            f"top {rep.top_deg:4.0f} deg  lift {rep.lift_s:3.1f} s  lower {rep.lower_s:3.1f} s  "
            f"upper arm +{rep.upper_forward_deg:3.0f} / {back:4.0f} deg"
        )
        if self.say == "reps" and self.speaker is not None:
            self.speaker.say(f"{rep.number} {SIDE[rep.arm]}")
        self._emit("rep", {**rep_dict(rep), "calibrating": len(self.base) < len(self.angles)})
        if len(self.base) < len(self.angles):
            self._calibrate(rep)
            return
        if rep.arm == 0:
            self.set_reps.append(rep)
        other = 1 - rep.arm
        partner = self.waiting.pop(other, None)
        if partner is not None and abs(partner.start_s - rep.start_s) <= PAIR_WINDOW_S:
            pair = (rep, partner) if rep.arm == 0 else (partner, rep)
            self._check(*pair)
            return
        if partner is not None:  # too far apart to be the same rep
            self._check(partner if other == 0 else None, partner if other == 1 else None)
        if other in self.angles:
            self.waiting[rep.arm] = rep
        else:  # one band only
            self._check(rep if rep.arm == 0 else None, rep if rep.arm == 1 else None)

    def _end_set(self) -> None:
        """A set just ended: combine the slowing vote (IMU) and the heart vote (PPG)."""
        reps, self.set_reps = self.set_reps, []
        if len(reps) < MIN_SET_REPS:
            return
        print(">> Set done.")
        if self.speaker is not None and self.say != "none":
            self.speaker.say("Set done.")
        # Slowing compares clean reps only: a thrown (swing) rep is fast for another reason
        clean = [r for r in reps if id(r) not in self.faulty]
        self.faulty = set()
        heart = None
        need = int(MIN_HR_WINDOW_S * PPG_FS)
        if len(self.ppg) >= need:  # the last 8 s: the still gap after the set
            heart = heart_rate_bpm(np.array(self.ppg)[-need:])
        v = fatigue(clean, heart, self.rest_bpm)
        self.fatigue.append(v)
        slow = "n/a" if v.slowing is None else f"{v.slowing:+.0%}"
        hr = "n/a" if heart is None else f"{heart:.0f} bpm"
        rest = "" if self.rest_bpm is None else f" (rest {self.rest_bpm:.0f})"
        verdict = f"FATIGUE ({v.reason})" if v.fatigued else "not fatigued"
        print(f"   set of {len(reps)} reps ({len(clean)} clean): lift slowing {slow}, "
              f"heart {hr}{rest} -> {verdict}")
        if v.fatigued and self.speaker is not None and self.say != "none":
            self.speaker.cue("fatigue", 0)
        self._emit("set_end", {"reps": [rep_dict(r) for r in reps], "clean": len(clean),
                               "heart_bpm": heart, "rest_bpm": self.rest_bpm,
                               "slowing": v.slowing, "slowing_vote": v.slowing_vote,
                               "heart_vote": v.heart_vote, "fatigued": v.fatigued,
                               "reason": v.reason})

    def _calibrate(self, rep: Rep) -> None:
        if self.calibration_s is None or rep.start_s < self.calibration_s:
            return
        reps = self.calibration[rep.arm]
        if len(reps) < CALIBRATION_REPS:
            reps.append(rep)
            if len(reps) == CALIBRATION_REPS:
                self.base[rep.arm] = Baseline.from_reps(reps)
                b = self.base[rep.arm]
                print(f"   calibrated {SIDE[rep.arm]}: hand rise {b.hand_rise_deg:.0f} deg, "
                      f"upper arm +{b.upper_forward_deg:.0f} deg, lift {b.lift_s:.1f} s, "
                      f"lower {b.lower_s:.1f} s")
                self._emit("baseline", {"arm": rep.arm, **asdict(b)})
                if len(self.base) == len(self.angles):
                    self._emit("calibrated", {})
                    print(">> Calibrated. Start set.")
                    if self.speaker is not None:
                        self.speaker.say("Calibrated. Start set.")

    def _check(self, right: Rep | None, left: Rep | None) -> None:
        faults = classify(right, left, self.base)
        self.verdicts.append((right, left, faults))
        if faults and right is not None:
            self.faulty.add(id(right))
        top = main_fault(faults)
        self._emit("verdict", {
            "right": None if right is None else rep_dict(right),
            "left": None if left is None else rep_dict(left),
            "faults": [{"name": f.name, "arm": f.arm, "label": f.label} for f in faults],
            "main": None if top is None else {"name": top.name, "arm": top.arm,
                                              "label": top.label},
        })
        if top is None:
            return
        found = ", ".join(f"{f.name} {SIDE_NAME[f.arm]}" for f in faults)
        print(f"   -> {top.name} {SIDE_NAME[top.arm]}   (all: {found})")
        if self.speaker is not None and self.say in ("faults", "reps"):
            self.speaker.cue(top.name, top.arm)

    def _speak_state(self, text: str) -> None:
        if self.speaker is not None:
            self.speaker.state(text)


POSE_FREE_LEAD_S = 8.0  # pose-free calibration starts this long before the calibration cue


def rep_dict(rep: Rep) -> dict:
    """A rep as plain numbers, for the app and the database."""
    return {"arm": rep.arm, "number": rep.number, "start_s": rep.start_s, "end_s": rep.end_s,
            "top_deg": rep.top_deg, "hand_rise_deg": rep.hand_rise_deg,
            "lift_s": rep.lift_s, "lower_s": rep.lower_s,
            "upper_forward_deg": rep.upper_forward_deg}


def prepare(session: str, pose_free: bool = False
            ) -> tuple[pd.DataFrame, dict[int, AngleTracker], float]:
    """Session readings with rec_s (recording seconds, both arms on one clock) and trackers.

    pose_free: find the strap directions from a still moment and the 3 calibration curls
    (as the live coach does) instead of the 5 poses."""
    imu, _clock, _meta = load(DATA / session)
    log = load_log(session)
    arm0 = imu[imu["arm"] == 0]
    # Line the synced board clock up with the laptop clock that the video offset refers to
    shift = float(np.median(arm0["host_t"] - imu["host_t"].min() - arm0["t_sync_us"] / 1e6))
    imu["rec_s"] = imu["t_sync_us"] / 1e6 + shift
    imu = imu.sort_values("rec_s", kind="stable").reset_index(drop=True)
    cal = load_accel_calibration()
    poses = {k: v for k, v in log.block_s.items() if k.startswith("pose")}
    trackers = {}
    for arm in sorted(imu["arm"].unique()):
        one = imu[imu["arm"] == arm]
        if pose_free:
            # Live, the voice asks for arms hanging still before the curls. The recordings
            # went from the last pose straight into the curls, so "down" is taken from the
            # arms-hanging pose here, then "forward" from the curls as live.
            rc = RepCalibration(cal[arm], keep_first_still=True)
            down = poses["pose_down"]
            hang = one[(one["rec_s"] >= down) & (one["rec_s"] < down + 8)]
            for row in hang.to_dict("records"):
                rc.update(row["rec_s"], row)
                if rc.down is not None:
                    break
            start = log.block_s["calibration"] - POSE_FREE_LEAD_S
            for row in one[one["rec_s"] >= start].to_dict("records"):
                if rc.update(row["rec_s"], row):
                    break
            if not rc.done:
                raise ValueError(f"{session} arm {arm}: no still moment + 3 curls found")
            trackers[arm] = AngleTracker(rc.axes(), cal[arm], rc.bias)
            continue
        axes = pose_axes(one, "rec_s", poses, cal[arm])
        trackers[arm] = AngleTracker(axes, cal[arm], gyro_bias(one, "rec_s", poses))
    return imu, trackers, log.video_offset_s


def replay(session: str, start: str | None, stop: str | None, speed: float, coach_say: str,
           quiet: bool, rest_bpm: float | None = None) -> list[Rep]:
    imu, trackers, offset = prepare(session)
    speaker = None if quiet else Speaker()
    calibration = load_log(session).block_s.get("calibration")
    coach = Coach(trackers, speaker, coach_say, offset,
                  None if calibration is None else calibration - 1.0, rest_bpm)
    # The right band's PPG, on the same clock as the IMU (arrival time; latency ~ms)
    ppg = pd.read_parquet(DATA / session / "ppg.parquet")
    ppg = ppg[ppg["arm"] == 0]
    ppg_s = (ppg["host_t"] - imu["host_t"].min()).to_numpy()
    ppg_ir = ppg["ir"].to_numpy(float)
    k = 0
    t_from = video_seconds(start) - offset if start else -np.inf
    t_to = video_seconds(stop) - offset if stop else np.inf
    warm = imu[imu["rec_s"] < t_from]  # settle the filters on the 3 s before the start
    for row in warm[warm["rec_s"] >= t_from - 3].to_dict("records"):
        trackers[row["arm"]].update(row)
    part = imu[(imu["rec_s"] >= t_from) & (imu["rec_s"] < t_to)]
    if speaker is not None:
        speaker.say("starting")
    wall0, rec0 = time.perf_counter(), None
    try:
        for row in part.to_dict("records"):
            if speed > 0:
                rec0 = row["rec_s"] if rec0 is None else rec0
                wait = (row["rec_s"] - rec0) / speed - (time.perf_counter() - wall0)
                if wait > 0.002:
                    time.sleep(wait)
            while k < len(ppg_s) and ppg_s[k] <= row["rec_s"]:
                if ppg_s[k] >= t_from:
                    coach.on_ppg(ppg_ir[k])
                k += 1
            coach.on_imu(row["arm"], row["rec_s"], row)
    finally:
        if speaker is not None:
            speaker.close()
    return coach.finished


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("session", help="folder in data/raw with a YAML log in data/labels")
    ap.add_argument("--from", dest="start", help="video time to start at, e.g. 5:15")
    ap.add_argument("--to", dest="stop", help="video time to stop at")
    ap.add_argument("--speed", type=float, default=1.0, help="1 = real time, 0 = no waiting")
    ap.add_argument("--say", choices=("faults", "states", "reps", "none"), default="faults")
    ap.add_argument("--quiet", action="store_true", help="print only, no sound")
    ap.add_argument("--rest-hr", type=float, help="your resting heart rate (bpm), for fatigue")
    args = ap.parse_args()
    reps = replay(args.session, args.start, args.stop, args.speed, args.say, args.quiet,
                  args.rest_hr)
    print(f"{len(reps)} reps")


if __name__ == "__main__":
    main()
