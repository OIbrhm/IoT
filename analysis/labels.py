"""Read a session's YAML log (data/labels/<session>.yaml) into recording times.

The log's times are video times (m:ss); recording time = video time - video_offset_s.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

LABELS = Path("data/labels")


def video_seconds(text: str) -> float:
    minutes, seconds = str(text).split(":")
    return int(minutes) * 60 + float(seconds)


@dataclass
class SessionLog:
    session: str
    video_offset_s: float
    block_s: dict[str, float]  # block name -> recording time (s) it starts
    faults: dict[str, dict[int, str]]  # set name -> {rep number: fault}
    raw: dict

    def recording_s(self, video_time: str) -> float:
        return video_seconds(video_time) - self.video_offset_s


def load_log(session: str, folder: Path = LABELS) -> SessionLog:
    raw = yaml.safe_load((folder / f"{session}.yaml").read_text(encoding="utf-8"))
    offset = raw.get("video_offset_s")
    if offset is None:
        raise ValueError(f"{session}: video_offset_s isn't filled in yet")
    blocks = {}
    for entry in raw.get("time_stamps") or []:
        (name, when), = entry.items()
        if when not in (None, "n/a"):
            blocks[name] = video_seconds(when) - float(offset)
    faults = {k: {int(n): f for n, f in v.items()} for k, v in (raw.get("faults") or {}).items()}
    return SessionLog(raw["session"], float(offset), blocks, faults, raw)
