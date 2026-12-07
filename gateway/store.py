"""Copy saved sessions (Parquet + meta.json) into the database (ADR-010).

    uv run python -m gateway.store data/raw/s02_ble_test     one session
    uv run python -m gateway.store --all                     every session in data/raw

Storing a session again replaces it, so this is safe to re-run. The recorders call this
for you after saving. The database address comes from DATABASE_URL (in .env).
"""

from __future__ import annotations

import argparse
import io
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
import psycopg
from psycopg.types.json import Jsonb

from gateway.session import RESTART_JUMP_US

SCHEMA = Path(__file__).with_name("schema.sql")
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
PPG_PERIOD_US = 5_000  # 200 Hz, the sensor's nominal rate

IMU_COLUMNS = [
    "time", "session_id", "arm", "t_us", "seq", "upper_ok", "wrist_ok",
    "upper_ax", "upper_ay", "upper_az", "upper_gx", "upper_gy", "upper_gz",
    "wrist_ax", "wrist_ay", "wrist_az", "wrist_gx", "wrist_gy", "wrist_gz", "host_t",
]  # fmt: skip
PPG_COLUMNS = ["time", "session_id", "arm", "t_us", "seq", "red", "ir", "host_t"]
EMG_COLUMNS = ["time", "session_id", "arm", "t_us", "seq", "adc", "host_t"]
EMG_PERIOD_US = {"emg_raw": 1_000, "emg_env": 5_000}  # 1 kHz and 200 Hz
SYNC_COLUMNS = ["time", "session_id", "arm", "t_us", "seq", "peer_t_us", "host_t"]
STATUS_COLUMNS = [
    "time", "session_id", "arm", "t_us", "seq", "bad_reads", "dropped", "resets", "host_t",
]  # fmt: skip


def database_url() -> str:
    """DATABASE_URL from the environment, or else from the .env file."""
    if url := os.environ.get("DATABASE_URL"):
        return url
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == "DATABASE_URL":
                return value.strip()
    raise SystemExit("DATABASE_URL is not set. Copy .env.example to .env and fill it in.")


def connect() -> psycopg.Connection:
    conn = psycopg.connect(database_url(), connect_timeout=3)
    conn.execute(SCHEMA.read_text())  # create the tables the first time
    conn.commit()
    return conn


def wall_clock(df: pd.DataFrame, start_unix: float, start_perf: float | None) -> pd.Series:
    """Wall-clock time of each row, from the board clock (t_us) anchored to the laptop clock.

    1. The board clock spaces the readings exactly; the laptop clock says when that was.
    2. Each row arrived at the laptop some time after it was sampled (Bluetooth delay).
       The row with the smallest gap (arrival - board time) was delayed least, so that gap
       is the best estimate of the offset between the two clocks.
    3. Each arm has its own clock, and a restart resets it, so each arm and each run
       between restarts gets its own offset.
    """
    if start_perf is None:  # older sessions: assume the first frame arrived at the start
        start_perf = float(df["host_t"].min())
    arrival = start_unix + (df["host_t"].to_numpy() - start_perf)  # laptop time, unix seconds
    board = df["t_us"].to_numpy(np.int64) / 1e6
    out = np.empty(len(df))
    arms = df["arm"].to_numpy()
    for arm in np.unique(arms):
        rows = np.flatnonzero(arms == arm)
        jumps_back = np.diff(df["t_us"].to_numpy(np.int64)[rows]) < -RESTART_JUMP_US
        run = np.concatenate([[0], np.cumsum(jumps_back)])
        for r in np.unique(run):
            sel = rows[run == r]
            offset = np.min(arrival[sel] - board[sel])
            out[sel] = board[sel] + offset
    return pd.Series(pd.to_datetime(out, unit="s", utc=True), index=df.index)


def batch_sample_times(df: pd.DataFrame, period_us: int = PPG_PERIOD_US) -> pd.Series:
    """Board time of each sample in a batch (pulse or EMG). The batch is stamped with its
    newest sample's time, and the ones before it are one sample period apart."""
    return df["t_batch_us"] - (df["n"] - 1 - df["idx"]) * period_us


def copy_in(cur: psycopg.Cursor, table: str, df: pd.DataFrame, columns: list[str]) -> None:
    """Bulk-load rows with COPY: far faster than one INSERT per row."""
    buf = io.StringIO()
    df[columns].to_csv(buf, index=False, header=False, date_format="%Y-%m-%d %H:%M:%S.%f%z")
    with cur.copy(f"COPY {table} ({', '.join(columns)}) FROM STDIN WITH (FORMAT csv)") as cp:
        cp.write(buf.getvalue())


def store(conn: psycopg.Connection, folder: Path) -> dict[str, int]:
    """Store one session folder. Returns the rows now in the database, per table."""
    meta = json.loads((folder / "meta.json").read_text())
    sid = meta["session"]
    start_unix, start_perf = meta["started_unix_s"], meta.get("started_perf_s")

    tables: dict[str, tuple[pd.DataFrame, list[str]]] = {}
    if (folder / "imu.parquet").exists():
        imu = pd.read_parquet(folder / "imu.parquet")
        if "upper_ok" not in imu:  # check the data itself, not only the label in meta.json
            raise ValueError(f"{sid}: IMU data has no valid flags, so it is frame format 1")
        tables["imu"] = (imu, IMU_COLUMNS)
    if (folder / "ppg.parquet").exists():
        ppg = pd.read_parquet(folder / "ppg.parquet")
        ppg["t_us"] = batch_sample_times(ppg)
        tables["ppg"] = (ppg, PPG_COLUMNS)
    for name, period in EMG_PERIOD_US.items():
        if (folder / f"{name}.parquet").exists():
            emg = pd.read_parquet(folder / f"{name}.parquet")
            emg["t_us"] = batch_sample_times(emg, period)
            tables[name] = (emg, EMG_COLUMNS)
    if (folder / "status.parquet").exists():
        tables["status"] = (pd.read_parquet(folder / "status.parquet"), STATUS_COLUMNS)
    if (folder / "sync.parquet").exists():
        tables["sync"] = (pd.read_parquet(folder / "sync.parquet"), SYNC_COLUMNS)

    with conn.transaction(), conn.cursor() as cur:  # all or nothing
        cur.execute("DELETE FROM sessions WHERE session_id = %s", (sid,))  # also clears its rows
        cur.execute(
            "INSERT INTO sessions VALUES (%s, to_timestamp(%s), %s, %s, %s)",
            (sid, start_unix, meta["source"], meta["format_version"], Jsonb(meta)),
        )
        for name, (df, columns) in tables.items():
            df = df.assign(session_id=sid, time=wall_clock(df, start_unix, start_perf))
            copy_in(cur, name, df, columns)

    counts = {}
    for name, (df, _) in tables.items():
        query = f"SELECT count(*) FROM {name} WHERE session_id = %s"
        counts[name] = conn.execute(query, (sid,)).fetchone()[0]
        if counts[name] != len(df):
            raise RuntimeError(f"{sid}: {name} has {len(df)} rows in Parquet, {counts[name]} in DB")
    return counts


def try_store(folder: Path) -> None:
    """For the recorders: store if the database is up, otherwise say how to do it later."""
    try:
        with connect() as conn:
            counts = store(conn, folder)
        print("Stored in database:", ", ".join(f"{k} {v}" for k, v in counts.items()), "rows")
    except (psycopg.OperationalError, SystemExit) as e:
        print(f"Database not reachable ({str(e).strip().splitlines()[0]}).")
        print(f"Saved to Parquet only. Later: docker compose up -d, then\n"
              f"  uv run python -m gateway.store {folder}")  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("folders", nargs="*", type=Path, help="session folders to store")
    ap.add_argument("--all", action="store_true", help="store every session in --root")
    ap.add_argument("--root", type=Path, default=Path("data/raw"))
    args = ap.parse_args()

    folders = sorted(p.parent for p in args.root.glob("*/meta.json")) if args.all else args.folders
    if not folders:
        ap.error("give session folders, or --all")
    with connect() as conn:
        for folder in folders:
            meta = json.loads((folder / "meta.json").read_text())
            if meta.get("format_version") not in (2, 3, 4):
                print(f"{folder.name}: skipped (frame format {meta.get('format_version')})")
                continue
            try:
                counts = store(conn, folder)
            except ValueError as e:
                print(f"{folder.name}: skipped ({e})")
                continue
            print(f"{folder.name}:", ", ".join(f"{k} {v}" for k, v in counts.items()), "rows")


if __name__ == "__main__":
    main()
