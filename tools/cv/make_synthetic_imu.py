# Use data and functions to a FAKE IMU

import json

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from analysis.angles import angle_at, segment_angle
from analysis.dsp import lowpass, resample, differentiate
from tools.cv.extract_pose import extract

# Joints we want
JOINT_NAMES = ("shoulder", "elbow", "wrist", "hip")

# Samplin Constraints
FS = 100
MIN_VIS = 0.5
MAX_GAP = 0.25
CUTOFF_FREQ = 6
ANGLE_COLS = ["elbow_deg", "upper_vs_torso_deg", "upper_seg_deg", "fore_seg_deg"]

# Metadata
METADATA = {"fs_hz": FS, "cutoff_hz": CUTOFF_FREQ, "min_visibility": MIN_VIS, 
            "max_gap_s": MAX_GAP, "angles": "2D pixel coordinates, side-on view, person's right arm",
            "sign_convention": "segment angles anticlockwise-positive (y-up); "
                        "facing right => ""elbow flexion gives a positive forearm rate",
            "planned_gyro_axis": "TODO: the band axis perpendicular to the plane of the curl",
}

# Clean the input data
def clean(ang:pd.DataFrame) -> pd.DataFrame:
    # Create a copy of the caller table
    ang = ang.copy()

    # Mask Low visibilty frames
    ang.loc[ang["min_vis"] < MIN_VIS, ANGLE_COLS] = np.nan

    # 100 Hz grid
    valid_t = ang.loc[ang[ANGLE_COLS].notna().all(axis=1), "t_s"]
    t_grid = np.arange(valid_t.iloc[0], valid_t.iloc[-1], 1 / FS)

    out = pd.DataFrame({"t_s": t_grid})

    # Resample the points for each angle
    for col in ANGLE_COLS:
        y = resample(ang["t_s"], ang[col], t_grid, MAX_GAP)
        out[col] = lowpass(y, CUTOFF_FREQ, FS)

    return out

# Differentiate inputs
def synthetic_imu(clean_ang: pd.DataFrame) -> pd.DataFrame:
    imu = clean_ang.copy()

    imu["gyro_upper_dps"] = differentiate(imu["upper_seg_deg"], FS)   # what the upper-arm IMU will see
    imu["gyro_fore_dps"] = differentiate(imu["fore_seg_deg"], FS)     # what the wrist IMU will see
    imu["elbow_rate_dps"] = differentiate(imu["elbow_deg"], FS)
    
    return imu

# Convert points to pixels
def to_px(pose: pd.DataFrame, joint: str) -> np.ndarray:
    return np.column_stack([
        pose[f"{joint}_x"] * pose["width_px"],
        pose[f"{joint}_y"] * pose["height_px"]
    ])

# Extract joint angles from pose
def pose_to_angles(pose: pd.DataFrame) -> pd.DataFrame:
    S, E, W, H = (to_px(pose, j) for j in JOINT_NAMES)

    out = pd.DataFrame({"t_s": pose["t_s"]})

    # Joint Angles
    out["elbow_deg"] = angle_at(E, S, W)
    out["upper_vs_torso_deg"] = angle_at(S, E, H)
    
    # Segment Angles
    out["upper_seg_deg"] = segment_angle(S, E)
    out["fore_seg_deg"] = segment_angle(E, W)


    out["min_vis"] = pose[[f"{j}_vis" for j in JOINT_NAMES]].min(axis=1)  # for step 4

    return out

# Parse joint / pose ranges (how does this work exaclty and why is it here?)
def parse_ranges(text: str) -> list[tuple[float, float]]:
    ranges = []

    for part in text.split(","):
        if part.strip():
            a, b = part.split("-")
            ranges.append((float(a), float(b)))

    return ranges

# Report Faults / Mistakes in reps
def report(imu: pd.DataFrame, faults, hold180, hold90):
    print("\nA3 Accuracty - Mean Elbow Angle During each Hold:")

    # How does this work and the arguments in the for defintion?
    for target, ranges in [(180, hold180), (90, hold90)]:
        for r in ranges:
            measured = imu.loc[imu["t_s"].between(*r), "elbow_deg"].mean()
            print(f"  {target}° hold: measured {measured:.1f}°, error {measured - target:+.1f}°")

    print("\nA4 Plausibility:")
    low, high = imu["elbow_deg"].quantile([0.02, 0.98]) # How does this work exaclty? What is it referring to and, if the values are angles, are they in radians?
    print(f"  elbow range: {low:.0f}° to {high:.0f}°   (expect ~30-60 to ~150-180)")
    print(f"  peak forearm rate: {imu['gyro_fore_dps'].abs().quantile(0.99):.0f} °/s   (expect ~100-400)")

    check = (imu["gyro_fore_dps"] - imu["gyro_upper_dps"]).corr(-imu["elbow_rate_dps"])
    print(f"  ω_fore − ω_upper vs −dθ/dt correlation: {check:.3f}   (expect ≈ 1)")

    for r in faults:
        peak = imu.loc[imu["t_s"].between(*r), "upper_vs_torso_deg"].max()
        print(f"A5 fault {r[0]:g}-{r[1]:g} s: peak upper arm vs torso {peak:.0f}°   (clean reps ~15-20°)")

# I have no clue what this does - I kinda do cause it's just plotting a graph but explain it in more detail - perhaps including a coding tasks to plot a graph using some of the techniques here and in other places in the codebase
def make_figure(imu: pd.DataFrame, faults, title: str):
    fig, ax = plt.subplots(3, 1, sharex=True, figsize=(11, 7))
    ax[0].plot(imu["t_s"], imu["elbow_deg"])
    ax[0].set_ylabel("elbow θ (°)")
    ax[1].plot(imu["t_s"], imu["upper_vs_torso_deg"])
    ax[1].set_ylabel("upper arm vs torso (°)")
    ax[2].plot(imu["t_s"], imu["gyro_fore_dps"], label="forearm")
    ax[2].plot(imu["t_s"], imu["gyro_upper_dps"], label="upper arm")
    ax[2].set_ylabel("synthetic gyro (°/s)")
    ax[2].set_xlabel("time (s)")
    ax[2].legend(loc="upper right")
    for a in ax:
        for r in faults:
            a.axvspan(*r, color="red", alpha=0.15)    # shade the fault reps
    fig.suptitle(f"{title}  (red = scripted fault reps)")
    fig.tight_layout()
    return fig

# Run the functions from Terminal input
'''
def main():
    p = argparse.ArgumentParser(description = __doc__)

    p.add_argument("--session", required = True)
    p.add_argument("--plot", action = "store_true")

    args = p.parse_args()

    session_dir = Path("data/processed") / args.session
    pose = pd.read_parquet(session_dir / "pose.parquet")
    ang = pose_to_angles(pose)

    cleaned = clean(ang)

    print(f"{len(cleaned)} sampled at {FS}Hz, {cleaned['elbow_deg'].isna().mean():.1%} NaN")
    print(ang.describe().round(1))

    # IMU Replica Plots
    if args.plot:
        fig, ax = plt.subplots(2, 1, sharex = True, figsize = (11,5))
        
        ax[0].plot(ang["t_s"], ang["elbow_deg"])
        ax[0].set_ylabel("elbow (°)")
        ax[1].plot(ang["t_s"], ang["upper_vs_torso_deg"])
        ax[1].set_ylabel("upper arm vs torso (°)")
        ax[1].set_xlabel("time (s)")

        fig.suptitle(args.session)

        plt.show()

    # IMU Replica Plots (Cleaned Data)
    if args.plot:
        fig, ax = plt.subplots(2, 1, sharex=True, figsize=(11, 5))
        
        for a, col, label in [(ax[0], "elbow_deg", "elbow (°)"),
                              (ax[1], "upper_vs_torso_deg", 
                               "upper arm vs torso (°)")]:
            a.plot(ang["t_s"], ang[col], color="0.7", lw=1, label="raw")
            a.plot(cleaned["t_s"], cleaned[col], lw=1.5, label="clean")
            a.set_ylabel(label)
        ax[0].legend()
        ax[1].set_xlabel("time (s)")
        fig.suptitle(args.session)

        plt.show()
        
'''

# Run the functions from Terminal input (step 6)
def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--session", required=True)
    p.add_argument("--video", type=Path, help="if given, run pose extraction first")
    p.add_argument("--model", type=Path, default=Path("data/media/pose_landmarker_full.task"))
    p.add_argument("--faults", default="", help="fault rep time ranges, e.g. 43.5-46.5,47-50")
    p.add_argument("--hold180", default="", help="straight-arm hold time range, e.g. 5-9")
    p.add_argument("--hold90", default="", help="90° hold time range, e.g. 18-28")
    p.add_argument("--plot", action="store_true")
    args = p.parse_args()

    session_dir = Path("data/processed") / args.session
    session_dir.mkdir(parents=True, exist_ok=True)
    if args.video:                                   # A6: video -> everything in one command
        extract(args.video, args.model).to_parquet(session_dir / "pose.parquet", index=False)

    pose = pd.read_parquet(session_dir / "pose.parquet")
    imu = synthetic_imu(clean(pose_to_angles(pose)))

    imu.to_parquet(session_dir / "synthetic_imu.parquet", index=False)
    (session_dir / "synthetic_imu.json").write_text(json.dumps(METADATA, indent=2))

    faults = parse_ranges(args.faults)
    report(imu, faults, parse_ranges(args.hold180), parse_ranges(args.hold90))
    fig = make_figure(imu, faults, args.session)
    fig.savefig(session_dir / "m0_plot.png", dpi=150)
    print(f"\nsaved synthetic_imu.parquet, synthetic_imu.json, m0_plot.png in {session_dir}")
    if args.plot:
        plt.show()

if __name__ == "__main__":
    main()