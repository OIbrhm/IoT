"""Show live how fast each IMU is turning, to check which sensor is which.

    uv run python -m gateway.live_view --port COM5

Close `idf.py monitor` first. Shake one sensor: its bar should grow. Ctrl+C stops.
"""

from __future__ import annotations

import argparse
import base64
import math
import time

from gateway import frames as fr
from gateway.record_usb import FRAME_PREFIX, open_port

SITES = ("upper", "wrist")


def turn_rate(row: dict, site: str) -> float:
    """How fast the sensor is turning, in degrees per second, whatever the direction."""
    g = [row[f"{site}_g{axis}"] / fr.GYRO_LSB_PER_DPS for axis in "xyz"]
    return math.sqrt(sum(v * v for v in g))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--port", default="COM5")
    ap.add_argument("--baud", type=int, default=115200)
    args = ap.parse_args()

    ser = open_port(args.port, args.baud)
    peak = dict.fromkeys(SITES, 0.0)
    last = time.perf_counter()
    try:
        while True:
            line = ser.readline()
            if line.startswith(FRAME_PREFIX):
                try:
                    frame = fr.decode(base64.b64decode(line[len(FRAME_PREFIX) :].strip()))
                except (ValueError, fr.FrameError):
                    continue
                if frame.type == fr.FRAME_IMU:
                    for row in frame.rows:
                        for site in SITES:
                            if row[f"{site}_ok"]:
                                peak[site] = max(peak[site], turn_rate(row, site))
            if time.perf_counter() - last >= 0.25:
                parts = []
                for s in SITES:
                    bar = "#" * min(int(peak[s] / 20), 25)  # one # per 20 deg/s
                    parts.append(f"{s} {peak[s]:4.0f} deg/s {bar:<25}")
                print("   ".join(parts))
                peak = dict.fromkeys(SITES, 0.0)
                last = time.perf_counter()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
