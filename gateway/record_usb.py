"""Record a session from the band over USB.

    uv run python -m gateway.record_usb --session s00_usb_test --port COM5 --seconds 300

Close `idf.py monitor` first: only one program can use the port at a time.
Press Ctrl+C to stop early; what was received is still saved.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import time
from pathlib import Path

import serial

from gateway import frames as fr
from gateway.session import Session
from gateway.store import try_store

FRAME_PREFIX = b"F "


def open_port(port: str, baud: int) -> serial.Serial:
    ser = serial.Serial()
    ser.port = port
    ser.baudrate = baud
    ser.timeout = 1
    # Keep the reset and boot lines idle, so opening the port doesn't restart the board
    ser.dtr = False
    ser.rts = False
    ser.open()
    return ser


def print_summary(s: dict) -> None:
    """One line: time, then each arm's rates, then losses and board health for all arms."""
    arms = sorted({k.split("_")[0] for k in s if k.startswith("arm") and k.endswith("_frames")})

    def show(key: str, fmt: str = "{:.2f}") -> str:
        return fmt.format(s[key]) if key in s else "-"

    def total(suffix: str) -> int:
        return sum(v for k, v in s.items() if k.endswith(suffix))

    parts = [f"  {show(f'{arms[0]}_recorded_s', '{:.0f}') if arms else '-'} s"]
    for a in arms:
        line = f"{a}: IMU {show(f'{a}_imu_rate_esp_clock')}/s"
        if f"{a}_ppg_rate_esp_clock" in s:
            line += f" PPG {show(f'{a}_ppg_rate_esp_clock')}/s"
        if f"{a}_emg_raw_rate_esp_clock" in s:
            line += f" EMG {show(f'{a}_emg_raw_rate_esp_clock', '{:.0f}')}/s"
            line += f" (env now {show(f'{a}_emg_env_last_1s', '{:.0f}')})"
        parts.append(line)
    parts.append(f"lost frames {total('_lost')}")
    parts.append(f"bad reads {total('_board_bad_reads')}   dropped {total('_board_dropped')}")
    print("   ".join(parts))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--session", required=True, help="name for the folder, e.g. s00_usb_test")
    ap.add_argument("--port", default="COM5")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--seconds", type=float, default=300)
    ap.add_argument("--out", type=Path, default=Path("data/raw"))
    ap.add_argument("--no-db", action="store_true", help="save Parquet only, not the database")
    args = ap.parse_args()

    if (args.out / args.session).exists():
        raise SystemExit(f"{args.out / args.session} already exists. Pick a new --session name.")
    session = Session(args.session)
    ser = open_port(args.port, args.baud)
    print(f"Recording '{args.session}' from {args.port} for {args.seconds:.0f} s. Ctrl+C stops.")
    start = last_print = time.perf_counter()

    try:
        while time.perf_counter() - start < args.seconds:
            line = ser.readline()
            now = time.perf_counter()
            if line.startswith(FRAME_PREFIX):
                try:
                    data = base64.b64decode(line[len(FRAME_PREFIX) :].strip(), validate=True)
                    session.add(fr.decode(data), now)
                except (binascii.Error, fr.FrameError):
                    session.bad_frames += 1
            elif line.strip():
                print("board:", line.decode("utf-8", "replace").rstrip())

            if now - last_print >= 5:
                print_summary(session.summary())
                last_print = now
    except KeyboardInterrupt:
        print("Stopped early.")
    finally:
        ser.close()

    folder = session.save(args.out, source=f"usb {args.port}")
    print(f"\nSaved to {folder}")
    for key, value in session.summary().items():
        print(f"  {key}: {value:.3f}" if isinstance(value, float) else f"  {key}: {value}")
    if not args.no_db:
        try_store(folder)


if __name__ == "__main__":
    main()
