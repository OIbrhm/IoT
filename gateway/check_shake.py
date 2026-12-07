"""Check a "shake test" recording: is each IMU alive, labelled right, and reading 1 g when still?

Record about 25 s while you:
  0-5 s    keep everything still
  5-10 s   shake the UPPER-ARM IMU only
  10-13 s  still
  13-18 s  shake the WRIST IMU only
  18 s on  still

then run:
    uv run python -m gateway.check_shake s07_shake_arm0

With both bands running, both arms are in one recording: add --arm 0 or --arm 1.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from gateway import frames as fr

SITES = ("upper", "wrist")
MOVING_DPS = 100.0  # a shake easily passes this; a sensor at rest is under 5
STILL_SECONDS = 3.0  # the first seconds are used to check 1 g
G_TOLERANCE = 0.05  # |a| at rest should be 1 g within this


def per_second(imu: pd.DataFrame) -> pd.DataFrame:
    """Peak turn rate of each IMU in each second (deg/s), counted from the first reading."""
    sec = ((imu["t_us"] - imu["t_us"].min()) // 1_000_000).astype(int)
    out = {}
    for site in SITES:
        rate = np.sqrt(sum((imu[f"{site}_g{a}"] / fr.GYRO_LSB_PER_DPS) ** 2 for a in "xyz"))
        out[site] = rate.groupby(sec).max()
    return pd.DataFrame(out)


def still_g(imu: pd.DataFrame) -> dict[str, float]:
    """Median size of the measured acceleration (g) over the first still seconds."""
    first = imu[imu["t_us"] - imu["t_us"].min() < STILL_SECONDS * 1e6]
    return {
        site: float(
            np.median(
                np.sqrt(sum((first[f"{site}_a{a}"] / fr.ACCEL_LSB_PER_G) ** 2 for a in "xyz"))
            )
        )
        for site in SITES
    }


def verdict(peaks: pd.DataFrame, g: dict[str, float], lost: int) -> list[tuple[bool, str]]:
    """Each check as (passed, message)."""
    moving = {site: peaks.index[peaks[site] > MOVING_DPS] for site in SITES}
    checks = [(lost == 0, f"frames lost: {lost}")]
    for site in SITES:
        checks.append((len(moving[site]) >= 2, f"{site} IMU moved for {len(moving[site])} s"))
    if all(len(moving[s]) for s in SITES):
        first_upper, first_wrist = moving["upper"].min(), moving["wrist"].min()
        checks.append(
            (
                first_upper < first_wrist,
                f"upper moved first ({first_upper} s), then wrist ({first_wrist} s)",
            )
        )
    for site in SITES:
        checks.append(
            (
                abs(g[site] - 1) <= G_TOLERANCE,
                f"{site} reads {g[site]:.3f} g when still (want 1.00)",
            )
        )
    return checks


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("session", help="folder name in data/raw, e.g. s07_shake_arm0")
    ap.add_argument("--data", type=Path, default=Path("data/raw"))
    ap.add_argument("--arm", type=int, choices=(0, 1), help="check one arm of a two-arm session")
    args = ap.parse_args()

    folder = args.data / args.session
    imu = pd.read_parquet(folder / "imu.parquet")
    summary = json.loads((folder / "meta.json").read_text())["summary"]
    if args.arm is not None:
        imu = imu[imu["arm"] == args.arm]
        if imu.empty:
            raise SystemExit(f"no IMU readings from arm {args.arm} in {args.session}")
    prefix = "" if args.arm is None else f"arm{args.arm}_"
    lost = sum(v for k, v in summary.items() if k.endswith("_lost") and k.startswith(prefix))

    peaks = per_second(imu)
    arms = ", ".join(str(a) for a in sorted(imu["arm"].unique()))
    print(f"Arm {arms}: peak turn rate each second (deg/s)")
    print(" sec   upper   wrist")
    for sec, row in peaks.iterrows():
        marks = "  ".join(f"<- {s}" for s in SITES if row[s] > MOVING_DPS)
        print(f"{sec:4d} {row['upper']:7.0f} {row['wrist']:7.0f}   {marks}")
    print()
    checks = verdict(peaks, still_g(imu), lost)
    for ok, msg in checks:
        print(("PASS  " if ok else "FAIL  ") + msg)
    print("\nAll good." if all(ok for ok, _ in checks) else "\nSome checks failed (see above).")


if __name__ == "__main__":
    main()
