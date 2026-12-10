from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

ACCEL_LSB_PER_G = 8192.0  # must match gateway/frames.py and the firmware's +-4 g range
GYRO_LSB_PER_DPS = 32.8  # +-1000 deg/s range
SITES = ("upper", "wrist")


# Still poses
# A pose counts if the sensor turns slower than max_dps for at least min_s seconds.
# The gyro's own bias (a few deg/s) is removed first, or a still sensor would look "moving".
def still_poses(acc_g, gyro_dps, fs=100, max_dps=6.0, min_s=1.0):
    acc_g = np.asarray(acc_g, dtype=float)
    gyro_dps = np.asarray(gyro_dps, dtype=float)

    bias = np.median(gyro_dps, axis=0)  # the sensor is still most of the time
    speed = np.linalg.norm(gyro_dps - bias, axis=1)
    still = speed < max_dps

    # Start and end of each run of still readings (same idea as dsp.lowpass's valid runs)
    edges = np.flatnonzero(np.diff(np.r_[0, still.astype(int), 0]))
    poses = []
    for start, stop in zip(edges[::2], edges[1::2], strict=True):
        if stop - start >= min_s * fs:
            trim = (stop - start) // 5  # skip the first and last fifth: settling
            poses.append(acc_g[start + trim : stop - trim].mean(axis=0))
    return np.array(poses).reshape(-1, 3)


# Fit
# Least squares: choose offset and scale so every pose's corrected size is as close to 1 g
# as possible. Starts from "no error" (offset 0, scale 1).
def fit_accel(poses):
    poses = np.asarray(poses, dtype=float)
    if len(poses) < 6:
        raise ValueError(f"need at least 6 still poses for 6 unknowns, got {len(poses)}")

    def residuals(params):
        offset, scale = params[:3], params[3:]
        return np.linalg.norm(scale * (poses - offset), axis=1) - 1.0

    result = least_squares(residuals, x0=np.r_[np.zeros(3), np.ones(3)])
    return result.x[:3], result.x[3:]


def apply(acc_g, offset, scale):
    return np.asarray(scale) * (np.asarray(acc_g, dtype=float) - np.asarray(offset))


# Axis coverage: an axis that never points up or down can't separate its offset from its scale
def coverage(poses):
    out = []
    for i, name in enumerate("xyz"):
        if np.any(poses[:, i] > 0.7):
            out.append(f"{name}+")
        if np.any(poses[:, i] < -0.7):
            out.append(f"{name}-")
    return out


def calibrate_session(imu: pd.DataFrame) -> dict:
    results = {}
    for arm in sorted(imu["arm"].unique()):
        for site in SITES:
            rows = imu[(imu["arm"] == arm) & imu[f"{site}_ok"]].sort_values("t_us")
            acc = np.c_[[rows[f"{site}_a{x}"].to_numpy(float) for x in "xyz"]].T / ACCEL_LSB_PER_G
            gyro = np.c_[[rows[f"{site}_g{x}"].to_numpy(float) for x in "xyz"]].T / GYRO_LSB_PER_DPS
            poses = still_poses(acc, gyro)
            offset, scale = fit_accel(poses)
            before = np.linalg.norm(poses, axis=1)
            after = np.linalg.norm(apply(poses, offset, scale), axis=1)
            results[f"arm{arm}_{site}"] = {
                "offset_g": offset.round(4).tolist(),
                "scale": scale.round(4).tolist(),
                "poses": len(poses),
                "axes_covered": coverage(poses),
                "before_g": [round(float(before.min()), 3), round(float(before.max()), 3)],
                "after_g": [round(float(after.min()), 3), round(float(after.max()), 3)],
                "after_rms_error_g": round(float(np.sqrt(np.mean((after - 1) ** 2))), 4),
            }
    return results


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("session", help="folder name in data/raw, e.g. s14_calib")
    ap.add_argument("--data", type=Path, default=Path("data/raw"))
    ap.add_argument("--out", type=Path, default=Path("data/processed/calibration.json"))
    args = ap.parse_args()

    results = calibrate_session(pd.read_parquet(args.data / args.session / "imu.parquet"))
    for name, r in results.items():
        print(
            f"{name}: {r['poses']} poses, axes {' '.join(r['axes_covered'])}; "
            f"|a| {r['before_g'][0]:.3f}-{r['before_g'][1]:.3f} g -> "
            f"{r['after_g'][0]:.3f}-{r['after_g'][1]:.3f} g (rms error {r['after_rms_error_g']} g)"
        )
        print(f"    offset {r['offset_g']} g, scale {r['scale']}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"session": args.session, "imus": results}, indent=2))
    print(f"Saved {args.out}")


if __name__ == "__main__":
    main()
