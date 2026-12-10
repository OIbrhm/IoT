"""Estimate biceps activation from the pulse sensor (PPG) and the IMU, trained on EMG.

    uv run python -m analysis.activation             leave-one-session-out test + figure
    uv run python -m analysis.activation --save      also fit on every session and save it

The idea (feature-level fusion): EMG electrodes are the teacher, used only while
recording training data. The model learns to read activation from features that a band
without electrodes still has: how the PPG light level moves (muscle squeezing the tissue
under the sensor changes how much light comes back) and how the arm moves (IMU).

Steps for each session with working EMG:
1. Angles and reps from the same live code as the coach (complementary filter, rep finder).
2. The answer to learn: EMG envelope divided by the median envelope during that session's
   calibration reps. Electrode placement changes between sessions, so raw EMG levels can't
   be compared; a reference rep can (reference voluntary contraction, used when there is no
   maximum-effort test in every session). 1.0 = as hard as a calibration rep.
3. Features every 0.5 s from the second before (only the past, so it could run live).
Test: train on all sessions but one, predict the one left out, repeat (leave one session
out). That asks the honest question: does it work on a session it has never seen?
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.signal import butter, sosfiltfilt

from analysis.labels import load_log, video_seconds
from analysis.reps import RepTracker

SESSIONS = [  # working EMG (s15_curl_2: electrodes not in contact, excluded)
    "s15_curl_1", "s15_fault_1_drift", "s15_fault_2_swing", "s15_fault_3_partial",
    "s15_fault_4_fast_lowering", "s15_fault_5_a_assymetry_right",
    "s15_fault_5_b_assymetry_left", "s15_fault_6_fatigue",
]
WINDOW_S, HOP_S = 1.0, 0.5
PPG_BASELINE_S = 10.0
PPG_FS, ENV_FS = 200.0, 200.0
PPG_FEATURES = ["ir_level", "ir_slope", "ir_pulse", "red_level", "red_slope"]
IMU_FEATURES = ["flexion", "flexion_speed", "upper", "wrist_jolt"]
OUT = Path("data/processed")


def _times(df: pd.DataFrame, t0: float, fs: float) -> np.ndarray:
    """Each batched reading's time: its frame's arrival, minus the readings after it."""
    return (df["host_t"] - t0 + (df["idx"] - df["n"] + 1) / fs).to_numpy()


def session_windows(session: str) -> pd.DataFrame:
    from gateway.coach import prepare  # the replay's set-up: same angles as live

    imu, trackers, offset = prepare(session)
    log = load_log(session)
    t0 = imu["host_t"].min()
    right = imu[imu["arm"] == 0]
    tracker, finder = trackers[0], RepTracker(0)
    t = right["rec_s"].to_numpy()
    flex, upper, reps = np.empty(len(right)), np.empty(len(right)), []
    for i, row in enumerate(right.to_dict("records")):
        a = tracker.update(row)
        flex[i], upper[i] = a.flexion_deg, a.upper_deg
        rep = finder.update(row["rec_s"], a.flexion_deg, a.upper_deg)
        if rep is not None:
            reps.append(rep)
    acc = np.sqrt(sum(right[f"wrist_a{x}"].to_numpy(float) ** 2 for x in "xyz")) / 8192.0

    raw = Path("data/raw") / session
    env = pd.read_parquet(raw / "emg_env.parquet")
    env = env[env["arm"] == 0]
    te, ve = _times(env, t0, ENV_FS), env["adc"].to_numpy(float)
    ppg = pd.read_parquet(raw / "ppg.parquet")
    ppg = ppg[ppg["arm"] == 0]
    tp = _times(ppg, t0, PPG_FS)
    ir, red = ppg["ir"].to_numpy(float), ppg["red"].to_numpy(float)
    pulse = sosfiltfilt(butter(2, [0.7, 3.5], btype="band", fs=PPG_FS, output="sos"),
                        ir - ir.mean())

    # Reference level for the EMG: its median during the calibration reps
    down = log.block_s["pose_down"]
    picked = [video_seconds(x) - offset for x in log.raw.get("calibration_reps") or []]
    if picked:
        calib = [min(reps, key=lambda r, x=x: abs(r.start_s - x)) for x in picked]
    else:
        calib = [r for r in reps if r.start_s >= log.block_s["calibration"] - 1][:3]
    in_calib = np.zeros(len(te), bool)
    for r in calib:
        in_calib |= (te >= r.start_s) & (te < r.end_s)
    rvc = np.median(ve[in_calib])

    rows = []
    for end in np.arange(down + PPG_BASELINE_S, t.max(), HOP_S):
        start = end - WINDOW_S
        mi, mp = (t >= start) & (t < end), (tp >= start) & (tp < end)
        me = (te >= start) & (te < end)
        if mi.sum() < 50 or mp.sum() < 100 or me.sum() < 100:
            continue
        q = int(mp.sum() // 4)
        irw, redw = ir[mp], red[mp]
        # The light level wanders over a session (strap pressure, warmth), so compare each
        # second with the median of the 10 s before it rather than with the session start
        before = (tp >= end - PPG_BASELINE_S) & (tp < end)
        ir0, red0 = np.median(ir[before]), np.median(red[before])
        rows.append({
            "session": session, "t": end,
            "ir_level": 100 * (irw.mean() / ir0 - 1),  # % change from the last 10 s
            "ir_slope": 100 * (irw[-q:].mean() - irw[:q].mean()) / ir0,
            "ir_pulse": 100 * pulse[mp].std() / ir0,
            "red_level": 100 * (redw.mean() / red0 - 1),
            "red_slope": 100 * (redw[-q:].mean() - redw[:q].mean()) / red0,
            "flexion": flex[mi].mean(),
            "flexion_speed": np.abs(np.diff(flex[mi])).mean() * 100,  # deg/s
            "upper": upper[mi].mean(),
            "wrist_jolt": np.abs(acc[mi] - 1).mean(),
            "activation": ve[me].mean() / rvc,
        })
    return pd.DataFrame(rows)


def models():
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    return {
        "linear (ridge)": lambda: make_pipeline(StandardScaler(), Ridge(alpha=1.0)),
        "boosted trees": lambda: HistGradientBoostingRegressor(
            max_iter=300, learning_rate=0.05, max_depth=3, min_samples_leaf=30, random_state=0),
    }


FEATURE_SETS = {"PPG only": PPG_FEATURES, "IMU only": IMU_FEATURES,
                "PPG + IMU": PPG_FEATURES + IMU_FEATURES}


def leave_one_session_out(data: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Score every model x feature set on each held-out session; also keep predictions."""
    from sklearn.metrics import mean_absolute_error, r2_score

    scores, preds = [], []
    for mname, make in models().items():
        for fname, cols in FEATURE_SETS.items():
            for held in data["session"].unique():
                train, test = data[data["session"] != held], data[data["session"] == held]
                m = make().fit(train[cols], train["activation"])
                p = m.predict(test[cols])
                y = test["activation"].to_numpy()
                scores.append({"model": mname, "features": fname, "held_out": held,
                               "r2": r2_score(y, p), "mae": mean_absolute_error(y, p),
                               "r": float(np.corrcoef(y, p)[0, 1])})
                if mname == "boosted trees":
                    preds.append(pd.DataFrame({"session": held, "t": test["t"], "features": fname,
                                               "true": y, "predicted": p}))
            # the floor: always guess the training mean
    floor = [{"model": "always the mean", "features": "-", "held_out": h,
              "r2": 1 - ((data.loc[data.session == h, "activation"]
                          - data.loc[data.session != h, "activation"].mean()) ** 2).sum()
                    / ((data.loc[data.session == h, "activation"]
                        - data.loc[data.session == h, "activation"].mean()) ** 2).sum(),
              "mae": float(np.abs(data.loc[data.session == h, "activation"]
                                  - data.loc[data.session != h, "activation"].mean()).mean()),
              "r": np.nan} for h in data["session"].unique()]
    return pd.DataFrame(scores + floor), pd.concat(preds, ignore_index=True)


def plot(preds: pd.DataFrame, summary: pd.DataFrame, path: Path, session: str) -> None:
    import matplotlib.pyplot as plt

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.5, 4.2),
                                   gridspec_kw={"width_ratios": [2.2, 1]})
    one = preds[preds["session"] == session]
    base = one[one["features"] == "PPG + IMU"]
    ax1.plot(base["t"], base["true"], color="black", lw=1.2, label="EMG (the answer)")
    for fname, color in (("PPG only", "tab:orange"), ("PPG + IMU", "tab:blue")):
        f = one[one["features"] == fname]
        ax1.plot(f["t"], f["predicted"], color=color, lw=1.2, label=f"estimate, {fname}")
    ax1.set_xlabel("recording time (s)")
    ax1.set_ylabel("activation (1 = calibration rep)")
    ax1.set_title(f"{session}, never seen in training")
    ax1.legend(loc="upper left", fontsize=8)
    trees = summary[summary["model"] == "boosted trees"].set_index("features")
    order = ["PPG only", "IMU only", "PPG + IMU"]
    ax2.bar(order, trees.loc[order, "r2"], color=["tab:orange", "tab:green", "tab:blue"])
    ax2.axhline(0, color="black", lw=0.8)
    ax2.set_ylabel("R² on unseen sessions (median)")
    ax2.set_title("Feature-level fusion")
    fig.tight_layout()
    fig.savefig(path, dpi=150)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--save", action="store_true", help="fit on all sessions, save the model")
    ap.add_argument("--plot-session", default="s15_curl_1")
    args = ap.parse_args()
    data = pd.concat([session_windows(s) for s in SESSIONS], ignore_index=True)
    OUT.mkdir(parents=True, exist_ok=True)
    data.to_csv(OUT / "activation_windows.csv", index=False)
    print(f"{len(data)} windows from {data.session.nunique()} sessions")
    scores, preds = leave_one_session_out(data)
    scores.to_csv(OUT / "activation_scores.csv", index=False)
    summary = (scores.groupby(["model", "features"])[["r2", "mae", "r"]].median()
               .round(2).reset_index())
    print("\nMedian over the 8 held-out sessions:")
    print(summary.to_string(index=False))
    print("\nPer held-out session, boosted trees, PPG + IMU:")
    best = scores[(scores.model == "boosted trees") & (scores.features == "PPG + IMU")]
    print(best[["held_out", "r2", "mae", "r"]].round(2).to_string(index=False))
    plot(preds, summary, OUT / "activation_model.png", args.plot_session)
    print(f"\nSaved {OUT / 'activation_scores.csv'} and {OUT / 'activation_model.png'}")
    if args.save:
        import joblib

        model = models()["boosted trees"]().fit(data[PPG_FEATURES + IMU_FEATURES],
                                                data["activation"])
        joblib.dump({"model": model, "features": PPG_FEATURES + IMU_FEATURES},
                    OUT / "activation_model.joblib")
        print(f"Saved {OUT / 'activation_model.joblib'}")


if __name__ == "__main__":
    main()
