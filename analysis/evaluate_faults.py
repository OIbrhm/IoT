"""Run the fault rules on every labelled session and count hits and misses (confusion matrix).

    uv run python -m analysis.evaluate_faults            all sessions with labelled reps
    uv run python -m analysis.evaluate_faults --plot     also save the matrix figure

Each session goes through the same live code as the replay (angles -> reps -> rules),
so these numbers describe what the system would have said live.
Sessions are split by kind: the unloaded fault-classification sessions (one labelled rep
at a time, used while choosing the thresholds) and the loaded curl sessions (5 kg, faults
mixed into a set), reported separately.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from analysis.faults import SIDE_NAME, Baseline, classify, main_fault
from analysis.labels import LABELS, load_log, video_seconds
from analysis.reps import Rep, RepTracker

CLASSES = ["normal", "drift", "swing", "partial_rom", "fast_lowering", "asymmetry_left",
           "asymmetry_right"]
MATCH_S = 1.0  # a labelled rep matches a found rep starting within this
OUT = Path("data/processed")


POSE_FREE = False  # set by --pose-free: strap directions from the calibration curls


def session_reps(session: str) -> tuple[dict[int, list[Rep]], float]:
    from gateway.coach import prepare  # the replay's own set-up: same angles as live

    imu, trackers, offset = prepare(session, pose_free=POSE_FREE)
    reps: dict[int, list[Rep]] = {arm: [] for arm in trackers}
    finder = {arm: RepTracker(arm) for arm in trackers}
    for row in imu.to_dict("records"):
        a = trackers[row["arm"]].update(row)
        rep = finder[row["arm"]].update(row["rec_s"], a.flexion_deg, a.upper_deg)
        if rep is not None:
            reps[row["arm"]].append(rep)
    return reps, offset


def nearest(reps: list[Rep], t_s: float) -> Rep | None:
    best = min(reps, key=lambda r: abs(r.start_s - t_s), default=None)
    return best if best is not None and abs(best.start_s - t_s) <= MATCH_S else None


def evaluate(session: str, live_calibration: bool = False) -> pd.DataFrame:
    """live_calibration: take the first 3 reps after the calibration cue, as the live coach
    must, instead of the calibration reps picked out from the video."""
    log = load_log(session)
    reps, offset = session_reps(session)
    picked = [] if live_calibration else log.raw.get("calibration_reps") or []
    calib_times = [video_seconds(t) - offset for t in picked]
    base = {}
    for arm, found in reps.items():
        if calib_times:
            chosen = [r for t in calib_times if (r := nearest(found, t)) is not None]
        else:  # the first 3 reps after the calibration block starts
            chosen = [r for r in found if r.start_s >= log.block_s["calibration"] - 1][:3]
        base[arm] = Baseline.from_reps(chosen)
    rows = []
    for item in log.raw["reps"]:
        t = video_seconds(item["t"]) - offset
        right, left = nearest(reps[0], t), nearest(reps.get(1, []), t)
        faults = classify(right, left, base)
        top = main_fault(faults)
        rows.append({
            "session": session, "kind": log.raw.get("kind", "curl_session"), "video_t": item["t"],
            "label": item["label"], "predicted": top.label if top else "normal",
            "predicted_arm": SIDE_NAME[top.arm] if top else "",
            "all_found": " + ".join(f"{f.label}({SIDE_NAME[f.arm][0]})" for f in faults),
            "arms_found": ("R" if right else "-") + ("L" if left else "-"),
            "lag_s": round(left.start_s - right.start_s, 2) if right and left else np.nan,
            **{f"{side}_{k}": round(float(getattr(rep, k)), 2) if rep else np.nan
               for side, rep in (("R", right), ("L", left))
               for k in ("hand_rise_deg", "top_deg", "lift_s", "lower_s", "upper_forward_deg")},
            **{f"{side}_base_{k}": round(float(getattr(base[arm], k)), 2)
               for side, arm in (("R", 0), ("L", 1)) if arm in base
               for k in ("hand_rise_deg", "upper_forward_deg", "lower_s")},
        })
    return pd.DataFrame(rows)


def one_sided(df: pd.DataFrame) -> int:
    """Asymmetry reps where the rules named a one-arm fault (drift, partial...) on the
    arm the label said was at fault: the right arm, a more specific reason."""
    asym = df[df["label"].str.startswith("asymmetry") & (df["predicted"] != df["label"])]
    side = asym["label"].str.removeprefix("asymmetry_")
    return int(((asym["predicted"] != "normal") & (asym["predicted_arm"] == side)).sum())


def confusion(df: pd.DataFrame) -> pd.DataFrame:
    return pd.crosstab(df["label"], df["predicted"]).reindex(index=CLASSES, columns=CLASSES,
                                                             fill_value=0)


def per_class(m: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for c in m.index:
        tp = m.loc[c, c] if c in m.columns else 0
        support, said = m.loc[c].sum(), m[c].sum() if c in m.columns else 0
        if not support and not said:
            continue
        rows.append({"class": c, "n": int(support),
                     "recall": tp / support if support else np.nan,
                     "precision": tp / said if said else np.nan})
    return pd.DataFrame(rows).set_index("class").round(2)


def plot(mats: dict[str, pd.DataFrame], path: Path) -> None:
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, len(mats), figsize=(6.2 * len(mats), 5.2))
    for ax, (title, m) in zip(np.atleast_1d(axes), mats.items(), strict=True):
        share = m.div(m.sum(axis=1).replace(0, 1), axis=0)
        ax.imshow(share.to_numpy(), cmap="Blues", vmin=0, vmax=1)
        ax.set_xticks(range(len(m.columns)), m.columns, rotation=45, ha="right")
        ax.set_yticks(range(len(m.index)), m.index)
        for i in range(len(m.index)):
            for j in range(len(m.columns)):
                n = int(m.iat[i, j])
                if n:
                    ax.text(j, i, n, ha="center", va="center",
                            color="white" if share.iat[i, j] > 0.6 else "black")
        ax.set_xlabel("rules said")
        ax.set_ylabel("labelled")
        ax.set_title(title)
    fig.tight_layout()
    fig.savefig(path, dpi=150)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("sessions", nargs="*", help="default: every log in data/labels with reps")
    ap.add_argument("--plot", action="store_true")
    ap.add_argument("--live-calibration", action="store_true",
                    help="first 3 reps after the calibration cue, as live (not the video's)")
    ap.add_argument("--pose-free", action="store_true",
                    help="strap directions from the calibration curls, not the poses (as live)")
    args = ap.parse_args()
    global POSE_FREE
    POSE_FREE = args.pose_free
    import yaml

    names = args.sessions or sorted(
        p.stem for p in LABELS.glob("s*.yaml")
        if (yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("reps"))
    df = pd.concat([evaluate(s, args.live_calibration) for s in names], ignore_index=True)
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / "fault_eval.csv", index=False)
    mats = {}
    for kind, title in (("fault_classification", "Unloaded fault sessions"),
                        ("curl_session", "Loaded curl sessions (5 kg)"),
                        ("fatigue", "Fatigued, clean form")):
        part = df[df["kind"] == kind]
        if part.empty:
            continue
        m = confusion(part)
        mats[title] = m
        acc = (part["label"] == part["predicted"]).mean()
        print(f"\n== {title}: {len(part)} reps, {acc:.0%} labelled correctly; "
              f"{one_sided(part)} more asymmetry reps named as a one-arm fault on that arm")
        print(m.to_string())
        print(per_class(m).to_string())
    misses = df[df["label"] != df["predicted"]]
    if len(misses):
        print("\nMisses:")
        print(misses[["session", "video_t", "label", "predicted", "all_found", "lag_s"]]
              .to_string(index=False))
    print(f"\nSaved {OUT / 'fault_eval.csv'}")
    if args.plot:
        plot(mats, OUT / "fault_confusion.png")
        print(f"Saved {OUT / 'fault_confusion.png'}")


if __name__ == "__main__":
    main()
