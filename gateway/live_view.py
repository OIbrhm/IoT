"""Show live how fast each IMU is turning, to check which sensor is which.

    uv run python -m gateway.live_view                  both bands, over Bluetooth (arm-0)
    uv run python -m gateway.live_view --port COM4      one board over USB

Shake one sensor: its bar should grow. Ctrl+C stops. Close `idf.py monitor` first.
The last bar is the EMG envelope (highest reading, ADC counts out of 4095), for setting the gain.
Bluetooth shows all four IMUs, because the right band passes on the left band's frames.
USB only works if the firmware sends every frame there (USB_MIN_GAP_US 0 in main.c);
the normal firmware sends one frame a second, which is too few to see a shake.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import contextlib
import math
import time

from gateway import frames as fr
from gateway.record_usb import FRAME_PREFIX, open_port

SITES = ("upper", "wrist")
DPS_PER_MARK = 50  # one # per 50 deg/s; a shake is several hundred
BAR = 10  # longest bar (500 deg/s and over)
EVERY_S = 0.25


def turn_rate(row: dict, site: str) -> float:
    """How fast the sensor is turning, in degrees per second, whatever the direction."""
    g = [row[f"{site}_g{axis}"] / fr.GYRO_LSB_PER_DPS for axis in "xyz"]
    return math.sqrt(sum(v * v for v in g))


class Peaks:
    """The fastest turn of each IMU since the last line was printed, per arm."""

    def __init__(self) -> None:
        self.peak: dict[tuple[int, str], float] = {}
        self.env: float | None = None  # highest EMG envelope reading (ADC counts), arm 0

    def add(self, data: bytes) -> None:
        try:
            frame = fr.decode(data)
        except (ValueError, fr.FrameError):
            return
        if frame.type == fr.FRAME_EMG_ENV:
            top = max(row["adc"] for row in frame.rows)
            self.env = top if self.env is None else max(self.env, top)
            return
        if frame.type != fr.FRAME_IMU:
            return
        for row in frame.rows:
            for site in SITES:
                key = (frame.arm, site)
                rate = turn_rate(row, site) if row[f"{site}_ok"] else 0.0
                self.peak[key] = max(self.peak.get(key, 0.0), rate)

    def line(self, arms: tuple[int, ...]) -> str:
        """One line of bars; '--' means no readings from that arm in this interval."""
        parts = []
        for arm in arms:
            for site in SITES:
                rate = self.peak.get((arm, site))
                if rate is None:
                    parts.append(f"a{arm} {site} {'--':>4}{'':<{BAR + 1}}")
                else:
                    bar = "#" * min(int(rate / DPS_PER_MARK), BAR)
                    parts.append(f"a{arm} {site} {rate:4.0f} {bar:<{BAR}}")
        if self.env is not None:  # EMG: one # per 400 counts; 4095 is the top of the range
            parts.append(f"env {self.env:4.0f} {'#' * int(self.env / 400):<10}")
        self.peak.clear()
        self.env = None
        return " | ".join(parts)


def watch_usb(port: str, baud: int) -> None:
    ser = open_port(port, baud)
    peaks, last, arms = Peaks(), time.perf_counter(), (0, 1)
    while True:
        line = ser.readline()
        if line.startswith(FRAME_PREFIX):
            with contextlib.suppress(ValueError):  # a garbled line: skip it
                peaks.add(base64.b64decode(line[len(FRAME_PREFIX) :].strip()))
        if time.perf_counter() - last >= EVERY_S:
            seen = tuple(sorted({arm for arm, _ in peaks.peak}))
            arms = seen or arms  # a USB board only sends its own arm
            print(peaks.line(arms))
            last = time.perf_counter()


async def watch_ble(name: str) -> None:
    from gateway.record_ble import stream  # needs bleak; USB mode doesn't

    peaks = Peaks()
    async with stream(name, peaks.add) as lost_link:
        print("deg/s, one # per 50. a0 = right band, a1 = left band. Ctrl+C stops.")
        while not lost_link.is_set():
            await asyncio.sleep(EVERY_S)
            print(peaks.line((0, 1)))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--port", help="read one board over USB instead of Bluetooth, e.g. COM4")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--name", default="arm-0", help="Bluetooth name of the right band")
    args = ap.parse_args()
    try:
        if args.port:
            watch_usb(args.port, args.baud)
        else:
            asyncio.run(watch_ble(args.name))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
