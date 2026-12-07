"""Tests for gateway.store. The database test is skipped if the database isn't running."""

import json

import numpy as np
import pandas as pd
import psycopg
import pytest

from gateway import frames as fr
from gateway import store
from gateway.session import Session
from gateway.tests.test_frames import imu_frame


def rows(arm, t_us, host_t):
    return pd.DataFrame({"arm": arm, "t_us": t_us, "host_t": host_t})


def seconds(times: pd.Series) -> np.ndarray:
    return times.astype("int64").to_numpy() / 1e9


def test_board_clock_spaces_readings_and_least_delayed_row_sets_the_offset():
    # Readings 10 ms apart; they arrive late by 50, 20 (the least) and 70 ms
    df = rows(0, [1_000_000, 1_010_000, 1_020_000], [5.050, 5.030, 5.090])
    t = seconds(store.wall_clock(df, start_unix=1000.0, start_perf=5.0))
    # Laptop time = 1000 + (host_t - 5). The least-delayed row (the 2nd) lands on its arrival
    # time, 1000.030; the others are placed 10 ms either side of it by the board clock
    assert t == pytest.approx([1000.020, 1000.030, 1000.040], abs=1e-6)


def test_restart_gets_its_own_offset():
    # The board restarts: its clock jumps back from 60 s to 0.5 s
    df = rows(0, [60_000_000, 60_010_000, 500_000, 510_000], [1.0, 1.01, 3.0, 3.01])
    t = seconds(store.wall_clock(df, start_unix=0.0, start_perf=0.0))
    assert t == pytest.approx([1.0, 1.01, 3.0, 3.01], abs=1e-6)


def test_each_arm_has_its_own_clock():
    df = rows([0, 1, 0, 1], [1_000_000, 9_000_000, 1_010_000, 9_010_000], [2.0, 2.0, 2.01, 2.01])
    t = seconds(store.wall_clock(df, start_unix=0.0, start_perf=0.0))
    assert t == pytest.approx([2.0, 2.0, 2.01, 2.01], abs=1e-6)


def test_batch_samples_count_back_from_the_batch_time():
    df = pd.DataFrame({"t_batch_us": [100_000] * 3, "n": [3] * 3, "idx": [0, 1, 2]})
    assert store.batch_sample_times(df).tolist() == [90_000, 95_000, 100_000]
    assert store.batch_sample_times(df, 1_000).tolist() == [98_000, 99_000, 100_000]


def database_or_skip():
    try:
        return store.connect()
    except (psycopg.OperationalError, SystemExit):
        pytest.skip("database not running (docker compose up -d)")


def test_session_round_trip_through_the_database(tmp_path):
    conn = database_or_skip()
    s = Session("pytest_round_trip")
    for seq in range(5):  # 5 frames x 4 readings, 10 ms apart
        frame = fr.decode(imu_frame(seq, [seq * 40_000 + i * 10_000 for i in range(4)]))
        s.add(frame, host_t=seq * 0.04)
    folder = s.save(tmp_path, source="test")
    try:
        assert store.store(conn, folder) == {"imu": 20}
        assert store.store(conn, folder) == {"imu": 20}  # storing again replaces, not doubles
        meta = conn.execute(
            "SELECT meta FROM sessions WHERE session_id = 'pytest_round_trip'"
        ).fetchone()[0]
        assert meta == json.loads((folder / "meta.json").read_text())
    finally:
        conn.execute("DELETE FROM sessions WHERE session_id = 'pytest_round_trip'")
        conn.commit()
        conn.close()
