"""Record a session from the band over Bluetooth.

    uv run python -m gateway.record_ble --session s02_ble_test --seconds 120

The right band advertises as arm-0 and also passes on the left band's frames (ESP-NOW).
Each Bluetooth notification carries exactly one frame, as raw bytes (no base64).
Press Ctrl+C to stop early; what was received is still saved.
"""

from __future__ import annotations

import argparse
import asyncio
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from bleak import BleakClient, BleakScanner
from bleak.exc import BleakError

from gateway import frames as fr
from gateway.record_usb import print_summary
from gateway.session import Session
from gateway.store import try_store

FRAMES_ID = "c0de0002-5f0a-4b6e-9a3d-1c2b3a4d5e6f"  # must match firmware/main/ble_link.c
LARGEST_FRAME = 121  # an IMU frame; a notification can carry MTU - 3 bytes


@asynccontextmanager
async def stream(name: str, on_data: Callable[[bytes], None]) -> AsyncIterator[asyncio.Event]:
    """Connect to the band, pass each frame's bytes to on_data, and yield an event that is
    set if the band disconnects. Gives a clear message for the usual pairing problems."""
    print(f"Looking for {name}...")
    device = await BleakScanner.find_device_by_name(name, timeout=15)
    if device is None:
        raise SystemExit(f"{name} not found. Is the band on and not connected elsewhere?")

    lost_link = asyncio.Event()
    async with BleakClient(device, disconnected_callback=lambda _c: lost_link.set()) as client:
        # The packet size (MTU) is agreed just after connecting, so give it a moment
        for _ in range(30):
            if client.mtu_size - 3 >= LARGEST_FRAME or lost_link.is_set():
                break
            await asyncio.sleep(0.1)
        print(f"Connected to {name}. MTU {client.mtu_size}.")
        if client.mtu_size - 3 < LARGEST_FRAME:
            raise SystemExit(
                f"MTU {client.mtu_size} is too small: IMU frames need {LARGEST_FRAME + 3}. "
                "The link probably dropped. If Windows lists the band under Bluetooth "
                "devices, remove it there and try again."
            )
        try:
            await client.start_notify(FRAMES_ID, lambda _char, data: on_data(bytes(data)))
        except BleakError as e:
            if "Authentication" in str(e) or "Encryption" in str(e):
                raise SystemExit(
                    "The band refused: this laptop is not paired with it. Pair once in "
                    "Windows Settings > Bluetooth & devices > Add device, and type the "
                    "PAIRING PASSKEY that `idf.py monitor` shows."
                ) from e
            raise SystemExit(
                f"Could not subscribe to frames ({e}). If Windows lists the band under "
                "Bluetooth devices, remove it there, then reset the band and try again."
            ) from e
        yield lost_link
        if lost_link.is_set():
            print("The band disconnected.")
        else:
            await client.stop_notify(FRAMES_ID)


async def record(args: argparse.Namespace, session: Session) -> None:
    def on_data(data: bytes) -> None:
        try:
            session.add(fr.decode(data), time.perf_counter())
        except fr.FrameError:
            session.bad_frames += 1

    async with stream(args.name, on_data) as lost_link:
        print(f"Recording '{args.session}' for {args.seconds:.0f} s. Ctrl+C stops.")
        start = time.perf_counter()
        while time.perf_counter() - start < args.seconds and not lost_link.is_set():
            await asyncio.sleep(5)
            print_summary(session.summary())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--session", required=True, help="name for the folder, e.g. s02_ble_test")
    ap.add_argument("--name", default="arm-0", help="the band's Bluetooth name")
    ap.add_argument("--seconds", type=float, default=300)
    ap.add_argument("--out", type=Path, default=Path("data/raw"))
    ap.add_argument("--no-db", action="store_true", help="save Parquet only, not the database")
    args = ap.parse_args()

    if (args.out / args.session).exists():
        raise SystemExit(f"{args.out / args.session} already exists. Pick a new --session name.")
    session = Session(args.session)
    try:
        asyncio.run(record(args, session))
    except KeyboardInterrupt:
        print("Stopped early.")

    folder = session.save(args.out, source=f"ble {args.name}")
    print(f"\nSaved to {folder}")
    for key, value in session.summary().items():
        print(f"  {key}: {value:.3f}" if isinstance(value, float) else f"  {key}: {value}")
    if not args.no_db:
        try_store(folder)


if __name__ == "__main__":
    main()
