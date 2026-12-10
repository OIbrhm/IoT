"""Put the left arm's readings on the right arm's clock (clock sync, ADR-016).

Each board has its own clock. The clocks started at different moments and tick at slightly
different rates (tens of parts per million). Once a second the left band (arm 1) sends a
status frame stamped with its clock; the right band (arm 0) notes when it arrived on its
clock and sends both times to the laptop in a sync frame. So for almost the same moment we
know both clocks:

    arm 0 time = arm 1 time + offset + drift x arm 1 time + delay

The delay (radio and processing) is never negative and is usually near its smallest, so:
1. Split the session into 10 s windows and keep the pair with the smallest gap in each:
   the least-delayed one shows the true offset best.
2. Fit a straight line through those pairs. Its height is the offset, its slope the drift.

The smallest delay itself can't be measured with one-way messages, so it stays in the
offset (a fraction of a millisecond for a short ESP-NOW frame).

    uv run python -m gateway.clock_sync SESSION           fit and report
    uv run python -m gateway.clock_sync SESSION --motion  check it physically (best, see below)
    uv run python -m gateway.clock_sync SESSION --taps    rough check with taps

Motion check (spec C2): tape the two upper IMUs together and flick them briskly back and
forth (3-6 times a second) for about 30 s. Slow turning can't be timed: its curve has
no sharp features, so it matches almost equally well at any nearby lag. Every part of one
rigid object turns at the same rate, so both upper IMUs' gyros see the same curve.
Cross-correlating the two curves in 5 s windows gives the lag between the arms to well
under 1 ms, even though readings are 10 ms apart.

Tap check: tap the taped bands on a table. A tap lasts less than one 10 ms reading, so its
time is only known to about +-5 ms: fine to spot a gross error, too coarse for 2 ms.

Both checks also compare with lining the arms up by laptop arrival times only.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from gateway import frames as fr
from gateway.store import wall_clock

WINDOW_US = 10_000_000  # keep the least-delayed pair in each 10 s
TAP_G = 0.5  # a tap jolts the sensor by more than this (g) away from its resting reading
TAP_GAP_US = 300_000  # readings over the threshold within 0.3 s belong to the same tap
MATCH_US = 200_000  # a tap on arm 1 within 0.2 s of one on arm 0 is the same tap
MOTION_WINDOW_US = 5_000_000  # one lag estimate per 5 s of motion
MOTION_MIN_DPS = 20.0  # a window needs this much turning (standard deviation) on both arms
MAX_LAG_US = 50_000  # search lags up to +-50 ms
GRID_US = 1_000  # cross-correlate on a 1 ms grid
SHARP_US = 10_000  # 10 ms either side of the best lag, the match must be clearly worse:
SHARP_DROP = 0.03  # slow, smooth motion matches almost equally well at any nearby lag


@dataclass(frozen=True)
class ClockFit:
    """arm 0 time = arm 1 time + offset_us + drift_ppm x 1e-6 x arm 1 time"""

    offset_us: float
    drift_ppm: float
    pairs: int
    windows: int
    spread_us: float  # how far the least-delayed pairs sit from the line (rms)
    extra_delay_us: float  # typical delay of a pair above the line (median)

    def to_arm0(self, t_us_arm1: np.ndarray) -> np.ndarray:
        t = np.asarray(t_us_arm1, dtype=float)
        return t + self.offset_us + self.drift_ppm * 1e-6 * t


def fit(sync: pd.DataFrame) -> ClockFit:
    """Fit the line from sync rows (t_us = arrival on arm 0, peer_t_us = sent on arm 1)."""
    if sync.empty:
        raise ValueError("no sync frames: was the left band running and the right band forwarding?")
    t1 = sync["peer_t_us"].to_numpy(np.int64)
    gap = (sync["t_us"].to_numpy(np.int64) - t1).astype(float)
    window = (t1 - t1.min()) // WINDOW_US
    keep = np.array(
        [np.flatnonzero(window == w)[np.argmin(gap[window == w])] for w in np.unique(window)]
    )
    x, y = t1[keep].astype(float), gap[keep]
    if len(keep) >= 2:
        x0 = x.mean()  # centre the times so the fit stays accurate with large clock values
        slope, at_x0 = np.polyfit(x - x0, y, 1)
        offset = at_x0 - slope * x0
    else:  # under 10 s of data: offset only
        slope, offset = 0.0, float(y.min())
    line = offset + slope * t1
    spread = float(np.sqrt(np.mean((y - (offset + slope * x)) ** 2)))
    return ClockFit(
        offset_us=float(offset),
        drift_ppm=float(slope * 1e6),
        pairs=len(t1),
        windows=len(keep),
        spread_us=spread,
        extra_delay_us=float(np.median(gap - line)),
    )


def load(folder: Path) -> tuple[pd.DataFrame, ClockFit, dict]:
    """IMU readings of a session with t_sync_us (every arm on arm 0's clock), the fit, and meta."""
    meta = json.loads((folder / "meta.json").read_text())
    if meta["summary"].get("restarts", 0):
        raise ValueError(
            f"{folder.name}: a board restarted, so one line can't fit the whole session"
        )
    imu = pd.read_parquet(folder / "imu.parquet")
    clock = fit(pd.read_parquet(folder / "sync.parquet"))
    on_arm1 = imu["arm"] == 1
    imu["t_sync_us"] = imu["t_us"].astype(float)
    imu.loc[on_arm1, "t_sync_us"] = clock.to_arm0(imu.loc[on_arm1, "t_us"])
    return imu, clock, meta


def tap_times(imu: pd.DataFrame, arm: int, time_col: str) -> np.ndarray:
    """When each tap happened on one arm (µs, from time_col): the peak jolt of either IMU,
    refined between readings by fitting a parabola through the peak and its neighbours."""
    rows = imu[imu["arm"] == arm].sort_values(time_col)
    t = rows[time_col].to_numpy(float)
    jolt = np.zeros(len(rows))
    for site in ("upper", "wrist"):
        a = np.sqrt(
            sum((rows[f"{site}_a{x}"].to_numpy(float) / fr.ACCEL_LSB_PER_G) ** 2 for x in "xyz")
        )
        jolt = np.maximum(jolt, np.abs(a - np.median(a)))
    above = np.flatnonzero(jolt > TAP_G)
    if above.size == 0:
        return np.array([])
    groups = np.split(above, np.flatnonzero(np.diff(t[above]) > TAP_GAP_US) + 1)
    times = []
    for g in groups:
        i = g[np.argmax(jolt[g])]
        if 0 < i < len(t) - 1:
            y0, y1, y2 = jolt[i - 1], jolt[i], jolt[i + 1]
            bend = y0 - 2 * y1 + y2
            shift = 0.5 * (y0 - y2) / bend if bend else 0.0
            times.append(t[i] + shift * (t[i + 1] - t[i - 1]) / 2)
        else:
            times.append(t[i])
    return np.array(times)


def tap_differences(imu: pd.DataFrame, time_col: str) -> np.ndarray:
    """For each tap seen on both arms: arm 1's time minus arm 0's (µs)."""
    t0, t1 = tap_times(imu, 0, time_col), tap_times(imu, 1, time_col)
    out = []
    for t in t0:
        if t1.size and np.min(np.abs(t1 - t)) <= MATCH_US:
            out.append(t1[np.argmin(np.abs(t1 - t))] - t)
    return np.array(out)


def turn_rate(imu: pd.DataFrame, arm: int, time_col: str, site: str = "upper"):
    """(times, how fast the IMU turns in deg/s, whatever the axis) for one arm."""
    rows = imu[(imu["arm"] == arm) & imu[f"{site}_ok"]].sort_values(time_col)
    dps = [rows[f"{site}_g{x}"].to_numpy(float) / fr.GYRO_LSB_PER_DPS for x in "xyz"]
    return rows[time_col].to_numpy(float), np.sqrt(sum(v**2 for v in dps))


def motion_lags(imu: pd.DataFrame, time_col: str, site: str = "upper") -> np.ndarray:
    """For each 5 s window with motion on both arms: how much later arm 1 saw the same
    motion than arm 0 (us), by cross-correlation on a 1 ms grid, refined with a parabola."""
    t0, g0 = turn_rate(imu, 0, time_col, site)
    t1, g1 = turn_rate(imu, 1, time_col, site)
    if len(t0) < 2 or len(t1) < 2:
        return np.array([])
    start, end = max(t0[0], t1[0]) + MAX_LAG_US, min(t0[-1], t1[-1]) - MAX_LAG_US
    steps = int(MAX_LAG_US // GRID_US)
    lags = []
    for w0 in np.arange(start, end - MOTION_WINDOW_US + 1, MOTION_WINDOW_US):
        grid = np.arange(w0, w0 + MOTION_WINDOW_US, GRID_US)
        a = np.interp(grid, t0, g0)
        if a.std() < MOTION_MIN_DPS:
            continue
        a = (a - a.mean()) / a.std()
        scores = []
        for k in range(-steps, steps + 1):  # compare arm 0 at t with arm 1 at t + k ms
            b = np.interp(grid + k * GRID_US, t1, g1)
            if b.std() < MOTION_MIN_DPS:
                scores.append(-np.inf)
                continue
            scores.append(float(np.mean(a * (b - b.mean()) / b.std())))
        scores = np.array(scores)
        i = int(np.argmax(scores))
        if not np.isfinite(scores[i]) or scores[i] < 0.5:  # not the same motion
            continue
        k = int(SHARP_US // GRID_US)
        if i < k or i + k >= len(scores):
            continue  # best lag at the edge of the search: not trustworthy
        if scores[i] - max(scores[i - k], scores[i + k]) < SHARP_DROP:
            continue  # too slow and smooth to pin the lag down
        shift = 0.0
        if 0 < i < len(scores) - 1 and np.all(np.isfinite(scores[i - 1 : i + 2])):
            y0, y1, y2 = scores[i - 1 : i + 2]
            bend = y0 - 2 * y1 + y2
            shift = 0.5 * (y0 - y2) / bend if bend else 0.0
        lags.append((i - steps + shift) * GRID_US)
    return np.array(lags)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("session", help="folder name in data/raw")
    ap.add_argument("--data", type=Path, default=Path("data/raw"))
    ap.add_argument("--taps", action="store_true", help="rough check with a tap recording")
    ap.add_argument("--motion", action="store_true", help="check with a taped-together twist")
    args = ap.parse_args()

    imu, clock, meta = load(args.data / args.session)
    print(f"Clock sync, {args.session}: {clock.pairs} pairs, {clock.windows} windows of 10 s")
    print(f"  offset (arm 0 - arm 1 clock): {clock.offset_us / 1e3:,.3f} ms")
    per_min = clock.drift_ppm * 60e-3
    print(f"  drift: {clock.drift_ppm:+.1f} ppm: the clocks move {per_min:+.2f} ms apart a minute")
    spread, extra = clock.spread_us, clock.extra_delay_us
    print(f"  fit spread {spread:.0f} us rms, typical extra delay {extra:.0f} us")

    if args.taps or args.motion:
        # Laptop-only method: each arm's clock anchored to its own least-delayed arrival
        imu["t_laptop_us"] = (
            wall_clock(imu, meta["started_unix_s"], meta.get("started_perf_s")).astype("int64")
            / 1e3
        )
    if args.motion:
        print("\nMotion check: arm 1 minus arm 0, per 5 s window of shared motion")
        for name, col in (("ESP-NOW sync", "t_sync_us"), ("laptop only", "t_laptop_us")):
            d = motion_lags(imu, col) / 1e3
            if len(d):
                print(
                    f"  {name:13s} {len(d)} windows, median {np.median(d):+.2f} ms, "
                    f"worst |lag| {np.max(np.abs(d)):.2f} ms"
                )
                if name == "ESP-NOW sync":
                    print("    each window (ms): " + " ".join(f"{x:+.2f}" for x in d))
            else:
                print(f"  {name:13s} no window had brisk enough shared motion: flick faster")
    if args.taps:
        synced = tap_differences(imu, "t_sync_us") / 1e3
        laptop = tap_differences(imu, "t_laptop_us") / 1e3
        print(
            f"\nTaps seen on both arms: {len(synced)} (synced), {len(laptop)} (laptop arrival only)"
        )
        for name, d in (("ESP-NOW sync", synced), ("laptop only", laptop)):
            if len(d):
                med, worst = np.median(np.abs(d)), np.max(np.abs(d))
                print(f"  {name:13s} median |difference| {med:.1f} ms, worst {worst:.1f} ms")
        if len(synced):
            print("  each tap, arm 1 minus arm 0 (ms): " + " ".join(f"{x:+.1f}" for x in synced))


if __name__ == "__main__":
    main()
