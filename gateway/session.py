"""Collect decoded frames for one recording, check them, and save them."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from gateway import frames as fr

RESTART_JUMP_US = 1_000_000  # the clock going back by more than 1 s means the board restarted

TYPE_NAMES = {
    fr.FRAME_IMU: "imu",
    fr.FRAME_PPG: "ppg",
    fr.FRAME_STATUS: "status",
    fr.FRAME_EMG_RAW: "emg_raw",
    fr.FRAME_EMG_ENV: "emg_env",
    fr.FRAME_SYNC: "sync",
}
PEER = {0: 1, 1: 0}  # a sync frame from one arm carries the other arm's clock


@dataclass
class ArmState:
    unwrap: fr.Unwrapper = field(default_factory=fr.Unwrapper)
    seq: dict[int, fr.SeqTracker] = field(default_factory=dict)
    last_t: dict[int, int] = field(default_factory=dict)  # latest time seen, per frame type
    # (laptop time, board time) of the first and latest IMU frame, for the clock check
    first_imu: tuple[float, int] | None = None
    last_imu: tuple[float, int] | None = None


class Session:
    def __init__(self, name: str) -> None:
        self.name = name
        self.started = time.time()
        self.started_perf = time.perf_counter()  # the same moment on the clock host_t uses
        self.rows: dict[str, list[dict]] = {name: [] for name in TYPE_NAMES.values()}
        self.arms: dict[int, ArmState] = {}
        self.restarts = 0
        self.bad_frames = 0

    def add(self, frame: fr.Frame, host_t: float) -> None:
        """Add one decoded frame. host_t = laptop time it arrived (time.perf_counter())."""
        arm = self.arms.setdefault(frame.arm, ArmState())
        time_key = "t_batch_us" if frame.type in fr.BATCH_TYPES else "t_us"
        t_raw = frame.rows[0][time_key] if frame.rows else None

        # Compare with the same frame type only: queued motion readings can be older than
        # a status frame sent at the same moment, so mixing types gives false alarms.
        last_same_type = arm.last_t.get(frame.type)
        if t_raw is not None and last_same_type is not None:
            backwards = last_same_type - (t_raw + arm.unwrap.offset)
            if RESTART_JUMP_US < backwards < fr.Unwrapper.WRAP // 2:
                self.restarts += 1
                arm = self.arms[frame.arm] = ArmState()  # the clock check restarts too

        tracker = arm.seq.setdefault(frame.type, fr.SeqTracker())
        tracker.update(frame.seq)

        name = TYPE_NAMES[frame.type]
        for row in frame.rows:
            if "peer_t_us" in row:  # the other arm's clock: count its wraps with its own state
                peer = self.arms.setdefault(PEER[frame.arm], ArmState())
                row = {**row, "peer_t_us": peer.unwrap(row["peer_t_us"])}
            t = arm.unwrap(row[time_key])
            arm.last_t[frame.type] = max(t, arm.last_t.get(frame.type, t))
            self.rows[name].append(
                {"arm": frame.arm, "seq": frame.seq, **row, time_key: t, "host_t": host_t}
            )

        if frame.type == fr.FRAME_IMU and frame.rows:
            last_t = self.rows["imu"][-1]["t_us"]
            if arm.first_imu is None:
                arm.first_imu = (host_t, last_t)
            arm.last_imu = (host_t, last_t)

    def summary(self) -> dict:
        """Rates, losses and the clock check so far. Each board has its own clock, so every
        figure is worked out per arm, with keys starting "arm0_" or "arm1_"."""
        out: dict = {"session": self.name, "restarts": self.restarts, "bad_frames": self.bad_frames}
        for arm_id in sorted(self.arms):
            self._arm_summary(arm_id, out)
        return out

    def _arm_summary(self, arm_id: int, out: dict) -> None:
        arm = self.arms[arm_id]
        p = f"arm{arm_id}_"

        def mine(name: str) -> list[dict]:
            return [r for r in self.rows[name] if r["arm"] == arm_id]

        imu = mine("imu")
        gaps_us = np.diff([r["t_us"] for r in imu]) if len(imu) > 1 else np.array([])
        gaps_us = gaps_us[gaps_us > 0]  # a restart makes one negative gap: ignore it
        if gaps_us.size:
            out[p + "imu_samples"] = len(imu)
            # The typical gap: a lost frame makes one long gap, but doesn't change this
            out[p + "imu_rate_esp_clock"] = 1e6 / float(np.median(gaps_us))
            out[p + "imu_gap_min_us"] = int(gaps_us.min())
            out[p + "imu_gap_max_us"] = int(gaps_us.max())
        if imu:
            for site in ("upper", "wrist"):
                bad = sum(not r[f"{site}_ok"] for r in imu)
                out[p + f"{site}_invalid_pct"] = 100 * bad / len(imu)
        for name in ("ppg", "emg_raw", "emg_env"):
            rows = mine(name)
            batches = sorted({r["t_batch_us"] for r in rows})
            if len(batches) > 1:
                # Samples after the first batch, over the time from first batch to last
                after_first = sum(1 for r in rows if r["t_batch_us"] > batches[0])
                out[p + f"{name}_samples"] = len(rows)
                out[p + f"{name}_rate_esp_clock"] = after_first / ((batches[-1] - batches[0]) / 1e6)
        env = mine("emg_env")[-200:]  # the last second
        if env:
            out[p + "emg_env_last_1s"] = sum(r["adc"] for r in env) / len(env)

        if arm.first_imu and arm.last_imu and arm.last_imu[0] > arm.first_imu[0]:
            host_span = arm.last_imu[0] - arm.first_imu[0]
            esp_span = (arm.last_imu[1] - arm.first_imu[1]) / 1e6
            out[p + "recorded_s"] = host_span
            # > 0: the board's clock runs fast compared with the laptop's
            out[p + "esp_clock_error_ppm"] = (esp_span / host_span - 1) * 1e6

        for ftype, t in arm.seq.items():
            key = p + TYPE_NAMES[ftype]
            total = t.received + t.lost
            out[f"{key}_frames"] = t.received
            out[f"{key}_lost"] = t.lost
            out[f"{key}_lost_pct"] = 100 * t.lost / total if total else 0.0

        status = mine("status")
        if status:
            # The board counts from power-on, so count only what was added while recording.
            # A counter that goes down means the board restarted (and counts from 0 again).
            for name, field in (
                ("bad_reads", "bad_reads"),
                ("dropped", "dropped"),
                ("sensor_resets", "resets"),
            ):
                values = [s[field] for s in status]
                during = sum(max(b - a, 0) for a, b in zip(values, values[1:], strict=False))
                out[p + "board_" + name] = during
                out[p + "board_" + name + "_since_power_on"] = values[-1]

    def save(self, root: Path, source: str) -> Path:
        """Write one Parquet file per data type, plus meta.json, to root/<session>/."""
        folder = root / self.name
        folder.mkdir(parents=True, exist_ok=True)
        for name, rows in self.rows.items():
            if rows:
                pd.DataFrame(rows).to_parquet(folder / f"{name}.parquet", index=False)
        meta = {
            "session": self.name,
            "format_version": fr.FORMAT_VERSION,
            "source": source,
            "started_unix_s": self.started,
            "started_perf_s": self.started_perf,
            "accel_lsb_per_g": fr.ACCEL_LSB_PER_G,
            "gyro_lsb_per_dps": fr.GYRO_LSB_PER_DPS,
            "imu_rate_hz_nominal": 100,
            "ppg_rate_hz_nominal": 200,
            "summary": self.summary(),
        }
        (folder / "meta.json").write_text(json.dumps(meta, indent=2))
        return folder
