"""Import the labelled recordings as past workouts, by replaying each through the coach.

    uv run python -m gateway.import_history          add any not imported yet
    uv run python -m gateway.import_history --redo   replace earlier imports

Each recording becomes one workout on its recorded date with its dumbbell weight. The
scripted-fault sessions are marked as test sessions. The coach and the fusion rules are the
same as live; the muscle-effort estimate isn't computed for imports.
"""

from __future__ import annotations

import argparse
from datetime import date

import pandas as pd
import yaml

from analysis.labels import load_log
from gateway import app_db
from gateway.coach import DATA, Coach, prepare
from gateway.fusion import estimated_rpe, next_load

NAMES = {"curl_session": "Arms", "fault_classification": "Fault test", "fatigue": "Arms to failure"}


def label_meta(session: str) -> dict:
    return yaml.safe_load((DATA.parent / "labels" / f"{session}.yaml").read_text())


def replay_events(session: str) -> list[tuple[str, dict]]:
    imu, trackers, offset = prepare(session)
    calibration = load_log(session).block_s.get("calibration")
    coach = Coach(trackers, None, "none", offset,
                  None if calibration is None else calibration - 1.0)
    events: list[tuple[str, dict]] = []
    coach.listener = lambda kind, data: events.append((kind, data))
    ppg = pd.read_parquet(DATA / session / "ppg.parquet")
    ppg = ppg[ppg["arm"] == 0]
    ppg_s = (ppg["host_t"] - imu["host_t"].min()).to_numpy()
    ppg_ir = ppg["ir"].to_numpy(float)
    k = 0
    for row in imu.to_dict("records"):
        while k < len(ppg_s) and ppg_s[k] <= row["rec_s"]:
            coach.on_ppg(ppg_ir[k])
            k += 1
        coach.on_imu(row["arm"], row["rec_s"], row)
    if coach.set_reps:
        coach._end_set()
    events.append(("done", {}))
    return events


def import_session(conn, session: str) -> int:
    meta = label_meta(session)
    kind = meta.get("kind", "curl_session")
    name = NAMES.get(kind, "Arms")
    if kind == "fault_classification":
        what = session.split("_", 3)[-1].replace("_", " ")
        what = {"a assymetry right": "asymmetry, right lags",
                "b assymetry left": "asymmetry, left lags"}.get(what, what)
        name = f"Fault test: {what}"
    day = meta.get("date") or date.today()
    if isinstance(day, str):
        day = date.fromisoformat(day)
    weight = meta.get("load_kg")
    workout = app_db.create_workout(conn, name, day, is_test=kind == "fault_classification",
                                    notes=f"Imported from the recording {session}.")
    reps, verdicts, baselines, calib = [], [], {}, []
    for kind_, data in replay_events(session):
        if kind_ == "rep":
            (calib if data["calibrating"] else reps).append(
                {**data, "calibration": data["calibrating"]})
        elif kind_ == "baseline":
            baselines[data["arm"]] = data
        elif kind_ == "verdict":
            verdicts.append(data)
        elif kind_ in ("set_end", "done") and verdicts:
            right = [r for r in reps if r["arm"] == 0]
            faulty = sum(1 for v in verdicts if v.get("main"))
            fat = None
            if kind_ == "set_end":
                fat = {k: data[k] for k in ("heart_bpm", "rest_bpm", "slowing", "slowing_vote",
                                            "heart_vote", "fatigued", "reason")}
            load = next_load(right, bool(fat and fat["fatigued"]), faulty)
            rpe, rpe_why = estimated_rpe(right, fat and fat["heart_bpm"], None)
            set_id = app_db.add_set(conn, workout, exercise="Dumbbell curl", weight_kg=weight,
                                    reps=len(right), spotted=True, session_id=session,
                                    estimated_rpe=rpe, done=True)
            actions = [{"kind": "next_load", "reason": load.reason, "change_kg": load.change_kg}]
            if rpe is not None:
                actions.append({"kind": "estimated_rpe", "reason": rpe_why, "rpe": rpe})
            if fat and fat["fatigued"]:
                actions.append({"kind": "fatigue", "reason": fat["reason"]})
            app_db.save_band_set(conn, set_id, calib + reps, verdicts, {
                "fatigue": fat or {}, "load_change": load.change_kg, "load_reason": load.reason,
                "rpe_reason": rpe_why, "actions": actions, "baseline": baselines})
            reps, verdicts, calib = [], [], []
    return workout


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--redo", action="store_true")
    args = ap.parse_args()
    conn = app_db.connect()
    done = {r["notes"].split()[-1].rstrip(".") for r in conn.execute(
        "SELECT notes FROM workouts WHERE notes LIKE 'Imported from the recording %'").fetchall()}
    if args.redo:
        conn.execute("DELETE FROM workouts WHERE notes LIKE 'Imported from the recording %'")
        done = set()
    sessions = sorted(p.stem for p in (DATA.parent / "labels").glob("s*.yaml"))
    for session in sessions:
        if session in done or not (DATA / session).exists():
            continue
        try:
            wid = import_session(conn, session)
            w = app_db.get_workout(conn, wid)
            n = sum(len(s["verdicts"]) for s in w["sets"])
            print(f"{session}: workout {wid}, {len(w['sets'])} sets, {n} checked reps")
        except Exception as e:  # noqa: BLE001 - one bad recording shouldn't stop the rest
            print(f"{session}: skipped ({type(e).__name__}: {e})")



if __name__ == "__main__":
    main()
