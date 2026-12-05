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

TYPE_NAMES = {fr.FRAME_IMU: "imu", fr.FRAME_PPG: "ppg", fr.FRAME_STATUS: "status"}


@dataclass
class ArmState:
    unwrap: fr.Unwrapper = field(default_factory=fr.Unwrapper)
    seq: dict[int, fr.SeqTracker] = field(default_factory=dict)
    last_t: dict[int, int] = field(default_factory=dict)  # latest time seen, per frame type


class Session:
    def __init__(self, name: str) -> None:
        self.name = name
        self.started = time.time()
        self.started_perf = time.perf_counter()  # the same moment on the clock host_t uses
        self.rows: dict[str, list[dict]] = {"imu": [], "ppg": [], "status": []}
        self.arms: dict[int, ArmState] = {}
        self.restarts = 0
        self.bad_frames = 0
        # (laptop time, ESP32 time) of the first and latest IMU frame, for the clock check
        self.first_imu: tuple[float, int] | None = None
        self.last_imu: tuple[float, int] | None = None

    def add(self, frame: fr.Frame, host_t: float) -> None:
        """Add one decoded frame. host_t = laptop time it arrived (time.perf_counter())."""
        arm = self.arms.setdefault(frame.arm, ArmState())
        time_key = "t_batch_us" if frame.type == fr.FRAME_PPG else "t_us"
        t_raw = frame.rows[0][time_key] if frame.rows else None

        # Compare with the same frame type only: queued motion readings can be older than
        # a status frame sent at the same moment, so mixing types gives false alarms.
        last_same_type = arm.last_t.get(frame.type)
        if t_raw is not None and last_same_type is not None:
            backwards = last_same_type - (t_raw + arm.unwrap.offset)
            if RESTART_JUMP_US < backwards < fr.Unwrapper.WRAP // 2:
                self.restarts += 1
                arm = self.arms[frame.arm] = ArmState()
                self.first_imu = None  # the clock check restarts too

        tracker = arm.seq.setdefault(frame.type, fr.SeqTracker())
        tracker.update(frame.seq)

        name = TYPE_NAMES[frame.type]
        for row in frame.rows:
            t = arm.unwrap(row[time_key])
            arm.last_t[frame.type] = max(t, arm.last_t.get(frame.type, t))
            self.rows[name].append(
                {"arm": frame.arm, "seq": frame.seq, **row, time_key: t, "host_t": host_t}
            )

        if frame.type == fr.FRAME_IMU and frame.rows:
            last_t = self.rows["imu"][-1]["t_us"]
            if self.first_imu is None:
                self.first_imu = (host_t, last_t)
            self.last_imu = (host_t, last_t)

    def summary(self) -> dict:
        """Rates, losses and the clock check so far."""
        out: dict = {"session": self.name, "restarts": self.restarts, "bad_frames": self.bad_frames}

        imu = self.rows["imu"]
        gaps_us = np.diff([r["t_us"] for r in imu]) if len(imu) > 1 else np.array([])
        gaps_us = gaps_us[gaps_us > 0]  # a restart makes one negative gap: ignore it
        if gaps_us.size:
            out["imu_samples"] = len(imu)
            # The typical gap: a lost frame makes one long gap, but doesn't change this
            out["imu_rate_esp_clock"] = 1e6 / float(np.median(gaps_us))
            out["imu_gap_min_us"] = int(gaps_us.min())
            out["imu_gap_max_us"] = int(gaps_us.max())
        if imu:
            for site in ("upper", "wrist"):
                out[f"{site}_invalid_pct"] = 100 * sum(not r[f"{site}_ok"] for r in imu) / len(imu)
        ppg = self.rows["ppg"]
        if ppg:
            batches = sorted({r["t_batch_us"] for r in ppg})
            if len(batches) > 1:
                after_first = sum(1 for r in ppg if r["t_batch_us"] > batches[0])
                out["ppg_samples"] = len(ppg)
                out["ppg_rate_esp_clock"] = after_first / ((batches[-1] - batches[0]) / 1e6)

        if self.first_imu and self.last_imu and self.last_imu[0] > self.first_imu[0]:
            host_span = self.last_imu[0] - self.first_imu[0]
            esp_span = (self.last_imu[1] - self.first_imu[1]) / 1e6
            out["recorded_s"] = host_span
            # > 0: the ESP32 clock runs fast compared with the laptop's
            out["esp_clock_error_ppm"] = (esp_span / host_span - 1) * 1e6

        for arm_id, arm in self.arms.items():
            for ftype, t in arm.seq.items():
                key = f"arm{arm_id}_{TYPE_NAMES[ftype]}"
                total = t.received + t.lost
                out[f"{key}_frames"] = t.received
                out[f"{key}_lost"] = t.lost
                out[f"{key}_lost_pct"] = 100 * t.lost / total if total else 0.0

        status = self.rows["status"]
        if status:
            out["board_bad_reads"] = status[-1]["bad_reads"]
            out["board_dropped"] = status[-1]["dropped"]
            out["board_sensor_resets"] = status[-1]["resets"]
        return out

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
