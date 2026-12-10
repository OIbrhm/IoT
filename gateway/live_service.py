"""One live band session for the app: bands (or a recorded session, in demo mode) -> the live
coach -> fusion actions -> events for the browser, and results into the database.

A band session covers one exercise: calibrate once, then every set the coach detects (8 s
without a rep ends one) is stored against the next set row of the workout.
"""

from __future__ import annotations

import asyncio
import json
import time
import traceback
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from analysis.fatigue import MIN_HR_WINDOW_S, PPG_FS, heart_rate_bpm
from analysis.faults import SIDE_NAME
from gateway import app_db
from gateway import frames as fr
from gateway.fusion import (
    LiveEffort,
    RestTimer,
    end_set_call,
    estimated_rpe,
    next_load,
)
from gateway.live_coach import COUNT, NUDGE_S, LiveCoach, wait_ready
from gateway.session import Session
from gateway.store import PPG_PERIOD_US

FAULT_WORDS = {
    "drift": "Elbow drift", "swing": "Swing", "partial_rom": "Partial range",
    "fast_lowering": "Lower slower", "asymmetry": "Arms out of sync", "fatigue": "Fatigue",
}
DEMO_SESSION = "s16_live_2"
DEMO_START_S = 32.5  # just before the arms-hanging still moment and the calibration curls


class EventSpeaker:
    """Stands in for gateway.speaker.Speaker: sends cues to the browser when one is open
    (it plays the beeps and speaks), otherwise to the laptop's own voice."""

    def __init__(self, service: LiveService) -> None:
        self.service = service
        self.local = None
        self.busy_until = 0.0

    def _use_browser(self) -> bool:
        device = self.service.settings.get("cue_device", "browser")
        return bool(self.service.clients) and device == "browser"

    def _local(self):
        if self.local is None:
            from gateway.speaker import Speaker

            self.local = Speaker()
        return self.local

    def say(self, text: str) -> None:
        self.busy_until = max(self.busy_until, time.monotonic()) + 0.6 + 0.33 * len(text.split())
        self.service.broadcast({"type": "say", "text": text})
        if not self._use_browser():
            self._local().say(text)

    def cue(self, fault: str, arm: int, say: bool = True) -> None:
        words = FAULT_WORDS.get(fault, fault)
        self.busy_until = max(self.busy_until, time.monotonic()) + 1.5
        self.service.broadcast({"type": "cue", "fault": fault, "arm": arm,
                                "side": SIDE_NAME[arm], "words": words})
        if not self._use_browser():
            self._local().cue(fault, arm, say)

    def state(self, text: str) -> None:
        self.say(text)

    def quiet(self) -> bool:
        if not self._use_browser() and self.local is not None:
            return self.local.quiet()
        return time.monotonic() >= self.busy_until

    def close(self) -> None:
        if self.local is not None:
            self.local.close()


class AppLiveCoach(LiveCoach):
    """LiveCoach that hands the coach's events to the service."""

    def __init__(self, service: LiveService, *args, **kwargs) -> None:
        self.service = service
        super().__init__(*args, **kwargs)

    def _start_coach(self, trackers, calibration_s: float) -> None:
        super()._start_coach(trackers, calibration_s)
        self.coach.listener = self.service.on_coach_event

    def _reading(self, row: dict) -> None:
        super()._reading(row)
        coach = self.coach
        if row["arm"] == 0 and coach is not None and 0 in coach.latest:
            a = coach.latest[0]
            acc = float(np.sqrt(sum(float(row[f"wrist_a{x}"]) ** 2 for x in "xyz"))) / 8192.0
            self.service.effort.add_imu(row["t_us"] / 1e6, a.flexion_deg, a.upper_deg, acc)

    def _ppg(self, row: dict) -> None:
        super()._ppg(row)
        self.service.effort.add_ppg(ppg_time_s(row), row["ir"], row["red"])


class LiveService:
    def __init__(self) -> None:
        self.clients: set[asyncio.Queue] = set()
        self.settings: dict = {}
        self.reset()

    def reset(self) -> None:
        self.state = "idle"  # idle, connecting, calibrating, ready, in_set, resting, ended
        self.live: AppLiveCoach | None = None
        self.speaker: EventSpeaker | None = None
        self.tasks: list[asyncio.Task] = []
        self.workout_id: int | None = None
        self.exercise = "Dumbbell curl"
        self.weight: float | None = None
        self.set_id: int | None = None
        self.demo = False
        self.session: Session | None = None
        self.effort = LiveEffort()
        self.set_verdicts: list[dict] = []
        self.set_reps: list[dict] = []  # both arms, this set
        self.calib_reps: list[dict] = []
        self.efforts: list[float | None] = []  # per right rep in this set
        self.end_call_fired = False
        self.actions: list[dict] = []
        self.baselines: dict[int, dict] = {}
        self.rest: RestTimer | None = None
        self.heart_bpm: float | None = None
        self.last_hr_s = 0.0
        self.sets_done: list[dict] = []
        self.error: str | None = None
        self.log: list[str] = []

    # ------------------------------------------------------------------ browser link
    def broadcast(self, msg: dict) -> None:
        text = json.dumps(msg, default=_plain)
        for q in list(self.clients):
            if q.qsize() < 500:
                q.put_nowait(text)

    def note(self, text: str) -> None:
        self.log.append(text)
        self.broadcast({"type": "log", "text": text})

    # ------------------------------------------------------------------ control
    async def start(self, conn, workout_id: int, exercise: str, weight: float | None,
                    demo: bool, settings: dict) -> None:
        if self.state not in ("idle", "ended"):
            raise RuntimeError("a band session is already running")
        self.reset()
        self.settings = settings
        self.conn, self.workout_id, self.exercise, self.weight = conn, workout_id, exercise, weight
        self.demo = demo
        self.state = "connecting"
        name = None
        if not demo:
            name = datetime.now().strftime("s17_app_%Y%m%d_%H%M%S")
            self.session = Session(name)
        self.speaker = EventSpeaker(self)
        say = settings.get("cue_mode", "faults")
        self.live = AppLiveCoach(self, self.session, self.speaker, say,
                                 rest_bpm=settings.get("rest_bpm"))
        self.set_id = self._new_set_row(name)
        loop = asyncio.get_running_loop()
        source = self._demo_source() if demo else self._ble_source()
        self.tasks = [loop.create_task(self._guard(source)),
                      loop.create_task(self._guard(self._guide())),
                      loop.create_task(self._guard(self._ticker()))]
        self.note("Demo: replaying " + DEMO_SESSION if demo else f"Recording {name}")

    async def stop(self) -> dict:
        if self.live is not None and self.live.coach is not None and self.live.coach.set_reps:
            self.live.coach._end_set()  # judge the last set
        for t in self.tasks:
            t.cancel()
        self.state = "ended"
        if self.speaker is not None:
            self.speaker.close()
        # A set row created for a set that never happened is removed
        if self.set_id is not None:
            row = self.conn.execute("SELECT done FROM workout_sets WHERE id = %s",
                                    (self.set_id,)).fetchone()
            if row is not None and not row["done"]:
                app_db.delete_set(self.conn, self.set_id)
        saved = None
        if self.session is not None and not self.demo and self.session.rows["imu"]:
            folder = self.session.save(Path("data/raw"), source="ble arm-0 (Spotter app)")
            saved = str(folder)
            try:
                from gateway.store import try_store

                await asyncio.to_thread(try_store, folder)
            except Exception:  # noqa: BLE001 - the Parquet copy is safe either way
                traceback.print_exc()
        self.broadcast({"type": "ended", "saved": saved, "sets": self.sets_done})
        return {"saved": saved, "sets": len(self.sets_done)}

    async def redo_calibration(self) -> None:
        """Throw the calibration away and listen for a still moment and 3 curls again."""
        live = self.live
        if live is None:
            return
        from analysis.arm_angles import RepCalibration

        live.coach = None
        live.rep_cal = {arm: RepCalibration(live.cal[arm]) for arm in (0, 1)}
        live.buffer = {0: [], 1: []}
        self.baselines, self.calib_reps = {}, []
        self.state = "calibrating"
        for t in self.tasks[1:2]:
            t.cancel()
        self.tasks[1] = asyncio.get_running_loop().create_task(self._guard(self._guide()))

    def apply_load(self, change_kg: float) -> None:
        if self.weight is not None:
            self.weight = round(self.weight + change_kg, 2)
        if self.set_id is not None:
            app_db.update_set(self.conn, self.set_id, weight_kg=self.weight)
        self.broadcast({"type": "weight", "weight": self.weight})

    async def _guard(self, coro) -> None:
        try:
            await coro
        except asyncio.CancelledError:
            raise
        except (Exception, SystemExit) as e:  # noqa: BLE001 - shown to the user, not swallowed
            # record_ble raises SystemExit when a band is missing; that must not stop the server.
            traceback.print_exc()
            self.error = f"{type(e).__name__}: {e}"
            self.broadcast({"type": "error", "text": self.error})

    # ------------------------------------------------------------------ sources
    async def _ble_source(self) -> None:
        from gateway.record_ble import stream  # needs bleak

        def on_data(data: bytes) -> None:
            try:
                self.live.feed(fr.decode(data), time.perf_counter())
            except fr.FrameError:
                self.live.session.bad_frames += 1

        async with stream(self.settings.get("band_name", "arm-0"), on_data) as lost:
            while not lost.is_set():
                await asyncio.sleep(0.5)
        self.broadcast({"type": "error", "text": "Lost the Bluetooth link to the bands."})

    async def _demo_source(self) -> None:
        folder = Path("data/raw") / DEMO_SESSION
        imu = pd.read_parquet(folder / "imu.parquet")
        ppg = pd.read_parquet(folder / "ppg.parquet")
        sync = pd.read_parquet(folder / "sync.parquet")
        live = self.live
        live.offset_us = int((sync.t_us - sync.peer_t_us).iloc[:20].min())
        t0 = imu[imu.arm == 0].t_us.min() / 1e6
        imu = imu.assign(kind=0, t=np.where(imu.arm == 0, imu.t_us,
                                            imu.t_us + live.offset_us) / 1e6 - t0)
        ppg = ppg[ppg.arm == 0]
        ppg = ppg.assign(kind=1, t=[ppg_time_s(r) - t0 for r in ppg.to_dict("records")])
        rows = pd.concat([imu, ppg]).sort_values("t")
        rows = rows[rows.t >= DEMO_START_S].to_dict("records")
        start_wall, start_t = time.monotonic(), rows[0]["t"]
        speed = float(self.settings.get("demo_speed", 1.0))
        i = 0
        while i < len(rows):
            now = start_t + (time.monotonic() - start_wall) * speed
            while i < len(rows) and rows[i]["t"] <= now:
                row = rows[i]
                if row["kind"] == 1:
                    live._ppg(row)
                else:
                    live._reading({k: row[k] for k in row if k not in ("kind", "t")})
                i += 1
            await asyncio.sleep(0.02)
        self.note("Demo recording finished. End the session to see the debrief.")

    # ------------------------------------------------------------------ guidance
    async def _guide(self) -> None:
        live, speaker = self.live, self.speaker
        await wait_ready(live)
        self.state = "calibrating"
        self.broadcast({"type": "state", "state": self.state})
        await self._say_wait("Calibration. Arms by your sides, hold still, then three clean reps.")
        live.listening = True
        waited, restarts, said = 0.0, 0, 0
        while live.coach is None:
            await asyncio.sleep(0.2)
            waited += 0.2
            count = live.curls_in_one_go()
            if live.coach is not None:
                break  # the third curl finished calibration: the coach says so itself
            if count > said and count in COUNT:
                speaker.say(COUNT[count])
            said = count
            found = [rc.down is not None for rc in live.rep_cal.values()]
            now = sum(rc.restarts for rc in live.rep_cal.values())
            if now > restarts:
                restarts, waited = now, 0.0
                await self._say_wait("Again please. Arms by your sides, hold still, "
                                     "then three clean reps.")
            elif waited > NUDGE_S and not all(found):
                await self._say_wait("Hold still for a moment with your arms by your sides.")
                waited = 0.0

    async def _say_wait(self, words: str) -> None:
        self.speaker.say(words)
        await asyncio.sleep(0.2)
        while not self.speaker.quiet():
            await asyncio.sleep(0.05)

    async def _ticker(self) -> None:
        """About 5 times a second: band status, calibration progress, angles, heart rate."""
        while True:
            await asyncio.sleep(0.2)
            self._update_heart()
            self.broadcast({"type": "status", **self.snapshot()})

    def _update_heart(self) -> None:
        live = self.live
        if live is None or live.now_s is None or live.now_s - self.last_hr_s < 2.0:
            return
        self.last_hr_s = live.now_s
        need = int(MIN_HR_WINDOW_S * PPG_FS)
        ppg = list(live.coach.ppg) if live.coach is not None else live.cal_ppg
        if len(ppg) >= need:
            bpm = heart_rate_bpm(np.array(ppg[-need:]))
            if bpm is not None:
                self.heart_bpm = bpm
        if self.rest is not None:
            self.rest.update(live.now_s, self.heart_bpm)
            st = self.rest.state(live.now_s)
            if st["ready"] and not getattr(self.rest, "announced", False):
                self.rest.announced = True
                self.speaker.say("Rested. Go when ready.")
                self._action("rest_ready", st["reason"])

    def snapshot(self) -> dict:
        live = self.live
        out = {"state": self.state, "demo": self.demo, "exercise": self.exercise,
               "weight": self.weight, "set_id": self.set_id, "workout_id": self.workout_id,
               "heart_bpm": self.heart_bpm, "error": self.error,
               "rest_bpm": live.rest_bpm if live else None,
               "sets_done": len(self.sets_done)}
        if live is None:
            return out
        out["arms"] = {str(a): a in live.seen for a in (0, 1)}
        out["clock_linked"] = live.offset_us is not None
        out["calibration"] = {
            "listening": live.listening,
            "still": {str(a): rc.down is not None for a, rc in live.rep_cal.items()},
            "curls": {str(a): len(rc.curls) for a, rc in live.rep_cal.items()},
            "together": live.curls_in_one_go(),
            "done": live.coach is not None and len(live.coach.base) == 2,
        }
        coach = live.coach
        if coach is not None:
            out["angles"] = {str(a): {"flexion": v.flexion_deg, "upper": v.upper_deg}
                             for a, v in coach.latest.items()}
            out["rep_state"] = {str(a): t.state for a, t in coach.reps.items()}
            out["set_reps"] = {str(a): sum(1 for r in self.set_reps if r["arm"] == a)
                               for a in (0, 1)}
        out["baselines"] = self.baselines
        out["fusion"] = self.fusion_state()
        if self.rest is not None and live.now_s is not None:
            out["rest"] = self.rest.state(live.now_s)
        return out

    def fusion_state(self) -> dict:
        right = [r for r in self.set_reps if r["arm"] == 0]
        last = self.set_verdicts[-1] if self.set_verdicts else None
        faults = [f["name"] for f in last["faults"]] if last else []
        call = end_set_call(right, self.efforts, faults)
        effort = next((e for e in reversed(self.efforts) if e is not None), None)
        return {
            "angles": {"ok": not faults, "faults": faults},
            "tempo": {"lifts": [r["lift_s"] for r in right], "vote": call.votes["slowing"]},
            "heart": {"bpm": self.heart_bpm, "rest": self.live.rest_bpm if self.live else None},
            "effort": {"last": effort, "vote": call.votes["effort"],
                       "available": self.effort.model is not None},
            "momentum": {"vote": call.votes["momentum"]},
            "end_set": {"fire": call.fire, "reason": call.reason},
        }

    # ------------------------------------------------------------------ coach events
    def on_coach_event(self, kind: str, data: dict) -> None:
        if kind == "rep":
            if data["calibrating"]:
                self.calib_reps.append({**data, "calibration": True})
            else:
                if self.state in ("ready", "resting"):
                    self._set_started()
                self.set_reps.append(data)
                if data["arm"] == 0:
                    self.efforts.append(self._rep_effort(data))
            self.broadcast({"type": "rep", **data})
        elif kind == "baseline":
            self.baselines[data["arm"]] = data
        elif kind == "calibrated":
            self.state = "ready"
            self.broadcast({"type": "calibrated", "baselines": self.baselines,
                            "rest_bpm": self.live.rest_bpm})
            self.broadcast({"type": "state", "state": self.state})
        elif kind == "verdict":
            if data.get("right"):
                pos = sum(1 for r in self.set_reps if r["arm"] == 0) - 1
                data["effort"] = self.efforts[pos] if 0 <= pos < len(self.efforts) else None
            self.set_verdicts.append(data)
            self.broadcast({"type": "verdict", **data})
            self._check_end_call(data)
        elif kind == "set_end":
            self._finish_set(data)

    def _set_started(self) -> None:
        if self.rest is not None and self.live.now_s is not None:
            self.rest_taken = self.live.now_s - self.rest.started_s
        self.rest = None
        self.state = "in_set"
        self.end_call_fired = False
        self.broadcast({"type": "state", "state": self.state})

    def _rep_effort(self, rep: dict) -> float | None:
        vals = [self.effort.estimate(t) for t in np.arange(rep["start_s"] + 0.5,
                                                           rep["end_s"] + 0.01, 0.5)]
        vals = [v for v in vals if v is not None]
        return float(np.mean(vals)) if vals else None

    def _check_end_call(self, verdict: dict) -> None:
        if self.end_call_fired or not verdict.get("right"):
            return
        right = [r for r in self.set_reps if r["arm"] == 0]
        call = end_set_call(right, self.efforts, [f["name"] for f in verdict["faults"]])
        if call.fire:
            self.end_call_fired = True
            self.speaker.say("Last rep. Rack it.")
            self._action("end_set", call.reason, votes=call.votes)

    def _action(self, kind: str, reason: str, **extra) -> None:
        item = {"kind": kind, "reason": reason, "t": self.live.now_s if self.live else None,
                **extra}
        self.actions.append(item)
        self.broadcast({"type": "action", **item})

    def _finish_set(self, data: dict) -> None:
        right = [r for r in data["reps"]]
        faulty = sum(1 for v in self.set_verdicts if v.get("main"))
        load = next_load(right, data["fatigued"], faulty)
        rpe, rpe_why = estimated_rpe(right, data["heart_bpm"], data["rest_bpm"])
        if data["fatigued"]:
            self._action("fatigue", data["reason"])
        self._action("next_load", load.reason, change_kg=load.change_kg)
        if rpe is not None:
            self._action("estimated_rpe", rpe_why, rpe=rpe)
        result = {"fatigue": {k: data[k] for k in ("heart_bpm", "rest_bpm", "slowing",
                                                    "slowing_vote", "heart_vote", "fatigued",
                                                    "reason")},
                  "load_change": load.change_kg, "load_reason": load.reason,
                  "rpe_reason": rpe_why, "rest_s": getattr(self, "rest_taken", None),
                  "actions": self.actions, "baseline": self.baselines}
        reps = self.calib_reps + self.set_reps
        try:
            app_db.update_set(self.conn, self.set_id, reps=len(right), estimated_rpe=rpe,
                              done=True, weight_kg=self.weight)
            app_db.save_band_set(self.conn, self.set_id, reps, self.set_verdicts, result)
        except Exception:  # noqa: BLE001 - keep coaching even if the database hiccups
            traceback.print_exc()
            self.note("Couldn't save this set to the database.")
        summary = {"set_id": self.set_id, "reps": len(right), "faulty": faulty,
                   "fatigue": result["fatigue"], "load_change": load.change_kg,
                   "load_reason": load.reason, "estimated_rpe": rpe, "rpe_reason": rpe_why,
                   "verdicts": self.set_verdicts, "actions": self.actions}
        self.sets_done.append(summary)
        self.broadcast({"type": "set_end", **summary})
        # Next set: a new row, the rest timer, fresh per-set state
        self.set_id = self._new_set_row(self.session.name if self.session else None)
        self.set_reps, self.set_verdicts, self.efforts, self.calib_reps = [], [], [], []
        self.actions = []
        if self.live.now_s is not None:
            self.rest = RestTimer(self.live.rest_bpm, self.live.now_s)
        self.state = "resting"
        self.broadcast({"type": "state", "state": self.state})

    def _new_set_row(self, session_name: str | None) -> int:
        fields = {"exercise": self.exercise, "weight_kg": self.weight, "spotted": True,
                  "session_id": session_name}
        empty = app_db.trailing_empty_set(self.conn, self.workout_id, self.exercise)
        if empty is not None:  # an empty row the athlete added for this set: fill it
            app_db.update_set(self.conn, empty, **fields)
            return empty
        return app_db.add_set(self.conn, self.workout_id, **fields)


def ppg_time_s(row: dict) -> float:
    """A pulse sample's board time: batches carry their newest sample's time (store.py)."""
    return (row["t_batch_us"] - (row["n"] - 1 - row["idx"]) * PPG_PERIOD_US) / 1e6


def _plain(o):
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    if isinstance(o, np.bool_):
        return bool(o)
    return str(o)
