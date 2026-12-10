"""Coach live from the bands: "Calibration", three clean reps, "Start set", then fault cues.

    uv run python -m gateway.live_coach --session s16_live_2
    uv run python -m gateway.live_coach --session s16_live_2 --say states   say lifting/lowering
    uv run python -m gateway.live_coach --session s16_live_2 --poses        the 3-pose routine
    uv run python -m gateway.live_coach --no-record                         coach without saving

What happens (follow the voice):
1. Connects to the right band (arm-0), which passes on the left band's frames, and waits
   until both arms are streaming and the two boards' clocks are linked.
2. "Calibration. Arms by your sides, hold still, then three clean reps."
   The still second gives each strap's "down" and the gyro offsets; the three curls give
   each strap's "forward" (analysis/arm_angles.py, RepCalibration) and your baseline.
3. "Calibrated. Start set." Every rep from then on is checked; a fault is beeped (right arm
   high, left arm low) and named. 8 s without a rep ends a set: "Set done", plus the
   fatigue cue if it applies. Start the next set whenever you like.
Ctrl+C ends. The session is saved like record_ble (data/raw/<session>, and the database
unless --no-db), so it can be replayed with gateway.coach and labelled later.

--poses uses the original routine instead (arms hanging, arms forward, elbows at 90):
slower, but slightly more accurate (fault rules 83 % vs 73 % on the unloaded sessions;
the same 81 % on the loaded ones).
"""

from __future__ import annotations

import argparse
import asyncio
import time
import traceback
from collections import deque
from pathlib import Path

import pandas as pd

from analysis.arm_angles import (
    AngleTracker,
    RepCalibration,
    gyro_bias,
    load_accel_calibration,
    pose_axes,
)
from analysis.fatigue import MIN_HR_WINDOW_S, PPG_FS, heart_rate_bpm
from gateway import frames as fr
from gateway.coach import Coach
from gateway.session import Session
from gateway.speaker import Speaker

POSES = (
    ("pose_down", "Arms hanging by your sides. Hold still."),
    ("pose_forward", "Both arms straight out in front. Hold still."),
    ("pose_90", "Upper arms down, elbows at ninety degrees, forearms forward. Hold still."),
)
REACT_S = 1.0  # after the words end, time to move into the pose
HOLD_S = 5.0  # then this long held (the stillest second in it is used)
SYNC_PAIRS = 20  # clock link: smallest gap among the last 20 sync pairs (about 20 s)
NUDGE_S = 15.0  # no still moment found for this long: ask again
SAME_GO_S = 3.0  # both arms' third calibration curls must end this close together
WARM_UP_S = 3.0  # readings replayed before the first calibration curl (the filter settles)
COUNT = {1: "one", 2: "two", 3: "three"}


class LiveCoach:
    """Takes decoded frames as they arrive; records them, and coaches once calibrated."""

    def __init__(self, session: Session | None, speaker: Speaker | None, say: str,
                 accel_cal: dict | None = None, rest_bpm: float | None = None,
                 poses: bool = False) -> None:
        self.session = session or Session("unsaved")
        self.speaker, self.say = speaker, say
        self.cal = accel_cal or load_accel_calibration()
        self.gaps: deque[int] = deque(maxlen=SYNC_PAIRS)
        self.offset_us: int | None = None  # arm 0 time = arm 1 time + offset
        self.now_s: float | None = None  # latest reading's time on arm 0's clock
        self.seen: set[int] = set()
        self.buffer: dict[int, list[dict]] = {0: [], 1: []}  # readings kept for calibration
        self.coach: Coach | None = None
        self.rest_bpm = rest_bpm  # given, or measured from the PPG while calibrating
        self.cal_ppg: list[float] = []
        self.poses = poses
        self.pose_times: dict[str, float] = {}
        self.listening = False  # True once "Calibration" has been said (pose-free mode)
        self.rep_cal = {arm: RepCalibration(self.cal[arm]) for arm in (0, 1)}
        self.errors = 0

    @property
    def ready(self) -> bool:
        """Both arms streaming and the clocks linked."""
        return {0, 1} <= self.seen and self.offset_us is not None

    def feed(self, frame: fr.Frame, host_t: float) -> None:
        rows = self.session.rows
        n_imu, n_sync, n_ppg = len(rows["imu"]), len(rows["sync"]), len(rows["ppg"])
        self.session.add(frame, host_t)  # unwraps the clocks and counts losses, as recording
        if frame.type == fr.FRAME_SYNC:
            for row in rows["sync"][n_sync:]:
                if row["arm"] == 0:  # arrival on arm 0's clock, sent time on arm 1's
                    self.gaps.append(row["t_us"] - row["peer_t_us"])
            if self.gaps:
                # The radio delay is never negative, so the smallest gap is the closest
                # to the true offset (lesson 20). Drift is ~0.2 ms a minute: ignored here.
                self.offset_us = min(self.gaps)
        elif frame.type == fr.FRAME_IMU:
            for row in rows["imu"][n_imu:]:
                self._reading(row)
        elif frame.type == fr.FRAME_PPG and frame.arm == 0:  # the right band has the PPG
            for row in rows["ppg"][n_ppg:]:
                self._ppg(row)

    def _ppg(self, row: dict) -> None:
        if self.coach is not None:
            self.coach.on_ppg(row["ir"])
        elif self.listening or self.pose_times:
            self.cal_ppg.append(row["ir"])

    def _reading(self, row: dict) -> None:
        arm = row["arm"]
        if arm == 1:
            if self.offset_us is None:
                return  # can't place it in time yet
            t = (row["t_us"] + self.offset_us) / 1e6
        else:
            t = row["t_us"] / 1e6
            self.now_s = t if self.now_s is None else max(self.now_s, t)
        self.seen.add(arm)
        if self.coach is not None:
            self.coach.on_imu(arm, t, row)
            return
        self.buffer[arm].append({**row, "rec_s": t})
        if self.listening:
            self.rep_cal[arm].update(t, row)
            if self.curls_in_one_go() >= 3:
                self._finish_from_curls()

    def curls_in_one_go(self) -> int:
        """Back-to-back calibration curls so far, counting only what both arms did together."""
        right, left = self.rep_cal[0], self.rep_cal[1]
        if not (right.curls and left.curls):
            return 0
        if abs(right.last_curl_s - left.last_curl_s) > SAME_GO_S:
            return 0
        return min(len(right.curls), len(left.curls))

    # ------------------------------------------------------------ pose-free calibration
    def _finish_from_curls(self) -> None:
        """Both arms did three curls together: build the trackers, then replay the buffered
        readings through the coach from just before those curls, so they become the
        baseline (the coach's first 3 reps on each arm)."""
        trackers = {arm: AngleTracker(rc.axes(), self.cal[arm], rc.bias)
                    for arm, rc in self.rep_cal.items()}
        for arm, rc in self.rep_cal.items():
            if rc.upper_is_weak():
                print(f"   note: the {'right' if arm == 0 else 'left'} elbow hardly moved in the "
                      "curls, so its drift direction is a guess")
        first = min(rc.first_curl_s for rc in self.rep_cal.values())
        self._start_coach(trackers, first - 1.0)  # a rep starts ~0.2 s before tilt hits 60
        both = sorted((r for arm in (0, 1) for r in self.buffer[arm]
                       if r["rec_s"] >= first - WARM_UP_S), key=lambda r: r["rec_s"])
        self.buffer = {0: [], 1: []}
        for r in both:
            self.coach.on_imu(r["arm"], r["rec_s"], r)

    # ------------------------------------------------------------ pose calibration
    def mark_pose(self, name: str) -> None:
        self.pose_times[name] = self.now_s

    def finish_poses(self) -> None:
        trackers = {}
        for arm in (0, 1):
            one = pd.DataFrame(self.buffer[arm])
            axes = pose_axes(one, "rec_s", self.pose_times, self.cal[arm])
            trackers[arm] = AngleTracker(axes, self.cal[arm],
                                         gyro_bias(one, "rec_s", self.pose_times))
        self._start_coach(trackers, self.now_s)
        self.buffer = {0: [], 1: []}

    def _start_coach(self, trackers: dict[int, AngleTracker], calibration_s: float) -> None:
        if self.rest_bpm is None and len(self.cal_ppg) >= MIN_HR_WINDOW_S * PPG_FS:
            self.rest_bpm = heart_rate_bpm(self.cal_ppg[-int(20 * PPG_FS):])
        rest = "not measured" if self.rest_bpm is None else f"{self.rest_bpm:.0f} bpm"
        print(f"Strap directions found. Resting heart rate: {rest} "
              "(give --rest-hr if you start tired)")
        # Reps starting after calibration_s set the baseline (the first 3 on each arm); the
        # coach then says "Calibrated. Start set."
        self.coach = Coach(trackers, self.speaker, self.say, 0.0, calibration_s=calibration_s,
                           rest_bpm=self.rest_bpm)


async def wait_said(speaker: Speaker | None, words: str, quiet_s: float = 3.0) -> None:
    """Say it and wait until it has been said (or, with no speaker, print and wait)."""
    print(f">> {words}")
    if speaker is None:
        await asyncio.sleep(quiet_s)
        return
    speaker.say(words)
    await asyncio.sleep(0.2)
    while not speaker.quiet():
        await asyncio.sleep(0.05)


async def wait_ready(live: LiveCoach) -> None:
    waited = 0.0
    while not live.ready:
        await asyncio.sleep(0.2)
        waited += 0.2
        if waited > 10 and int(waited * 5) % 50 == 0:
            print(f"   waiting: arms seen {sorted(live.seen)}, clock linked: "
                  f"{live.offset_us is not None}. Is the left band on?")
    print(f"Both arms streaming; clocks linked (offset {live.offset_us / 1e6:.3f} s).")


async def guide(live: LiveCoach, speaker: Speaker | None) -> None:
    await wait_ready(live)
    if live.poses:
        await guide_poses(live, speaker)
        return
    await wait_said(speaker, "Calibration. Arms by your sides, hold still, then three clean reps.")
    live.listening = True
    waited, restarts, said = 0.0, 0, 0
    while live.coach is None:
        await asyncio.sleep(0.2)
        waited += 0.2
        count = live.curls_in_one_go()
        if count > said and count in COUNT and speaker is not None:
            speaker.say(COUNT[count])  # don't wait: they're mid-set
        said = count
        found = [rc.down is not None for rc in live.rep_cal.values()]
        now = sum(rc.restarts for rc in live.rep_cal.values())
        if now > restarts:  # a "curl" moved the upper arm too far: arms weren't hanging
            restarts, waited = now, 0.0
            await wait_said(speaker, "Again please. Arms by your sides, hold still, "
                                     "then three clean reps.")
        elif waited > NUDGE_S and not all(found):
            await wait_said(speaker, "Hold still for a moment with your arms by your sides.")
            waited = 0.0
    curls = min(len(rc.tops) for rc in live.rep_cal.values())
    print(f"Calibration curls found ({curls} per arm).")


async def guide_poses(live: LiveCoach, speaker: Speaker | None) -> None:
    await wait_said(speaker, "Calibration.")
    for name, words in POSES:
        await wait_said(speaker, words)
        await asyncio.sleep(REACT_S)
        live.mark_pose(name)
        await asyncio.sleep(HOLD_S)
    live.finish_poses()
    await wait_said(speaker, "Now three clean reps.")


async def run(args: argparse.Namespace, live: LiveCoach, speaker: Speaker | None) -> None:
    from gateway.record_ble import stream  # needs bleak

    def on_data(data: bytes) -> None:
        try:
            live.feed(fr.decode(data), time.perf_counter())
        except fr.FrameError:
            live.session.bad_frames += 1
        except Exception:  # noqa: BLE001 - show it: an error in a callback is otherwise silent
            live.errors += 1
            if live.errors <= 3:
                traceback.print_exc()

    async with stream(args.name, on_data) as lost_link:
        task = asyncio.create_task(guide(live, speaker))
        start = time.perf_counter()
        while time.perf_counter() - start < args.seconds and not lost_link.is_set():
            await asyncio.sleep(0.5)
            if task.done() and not task.cancelled() and task.exception() is not None:
                traceback.print_exception(task.exception())
                await wait_said(speaker, "Calibration failed. Please restart.")
                return
        task.cancel()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--session", help="folder name to save to, e.g. s16_live_2")
    ap.add_argument("--no-record", action="store_true", help="coach without saving")
    ap.add_argument("--poses", action="store_true", help="calibrate with the 3-pose routine")
    ap.add_argument("--name", default="arm-0", help="the right band's Bluetooth name")
    ap.add_argument("--say", choices=("faults", "states", "reps", "none"), default="faults")
    ap.add_argument("--quiet", action="store_true", help="print only, no sound or voice")
    ap.add_argument("--seconds", type=float, default=1800)
    ap.add_argument("--rest-hr", type=float, help="resting heart rate (bpm) for the fatigue "
                    "cue; otherwise measured while calibrating")
    ap.add_argument("--out", type=Path, default=Path("data/raw"))
    ap.add_argument("--no-db", action="store_true", help="save Parquet only, not the database")
    args = ap.parse_args()
    if not args.no_record:
        if not args.session:
            ap.error("give --session NAME, or --no-record")
        if (args.out / args.session).exists():
            ap.error(f"{args.out / args.session} already exists. Pick a new --session name.")

    session = Session(args.session or "unsaved")
    speaker = None if args.quiet else Speaker()
    live = LiveCoach(session, speaker, args.say, rest_bpm=args.rest_hr, poses=args.poses)
    try:
        asyncio.run(run(args, live, speaker))
    except KeyboardInterrupt:
        print("Stopped.")
    finally:
        if speaker is not None:
            speaker.close()
    if live.coach is not None:
        if live.coach.set_reps:
            live.coach._end_set()  # judge the last set too
        print(f"{len(live.coach.finished)} reps, "
              f"{sum(1 for *_, f in live.coach.verdicts if f)} with a fault, "
              f"{sum(v.fatigued for v in live.coach.fatigue)} of {len(live.coach.fatigue)} "
              "sets flagged for fatigue")
    else:
        print("Not calibrated: no coaching happened.")
    if live.errors:
        print(f"{live.errors} errors while handling data (first ones printed above)")
    if not args.no_record:
        folder = session.save(args.out, source=f"ble {args.name} (live coach)")
        print(f"Saved to {folder}")
        if not args.no_db:
            from gateway.store import try_store

            try_store(folder)


if __name__ == "__main__":
    main()
