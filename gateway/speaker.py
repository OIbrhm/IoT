"""Laptop sounds and speech standing in for the band's vibration motors.

The motors arrived faulty, so each fault cue plays as a beep pattern that copies the
planned vibration pattern (ADR-008), and the laptop can also say what it thinks is
happening ("relaxed", "curling", "elbow drift, right"), for checking the rules by ear.

Speech runs in its own thread, so a slow voice never holds up the data. It speaks only
when the state changes, and drops old state messages if it falls behind: hearing
"curling" two seconds late is worse than not hearing it.

    uv run python -m gateway.speaker        say a test line and play every beep pattern
"""

from __future__ import annotations

import queue
import threading
import time

try:
    import winsound  # Windows only; elsewhere the beeps are printed instead
except ImportError:  # pragma: no cover
    winsound = None

HIGH, LOW = 1200, 700  # Hz; right arm high, left arm low, so asymmetry alternates
SHORT, LONG, GAP = 120, 500, 90  # ms

# Beep patterns: (frequency key, duration) pairs, copying the vibration vocabulary (ADR-008).
# "own" = the arm at fault's pitch, "other" = the other arm's pitch.
PATTERNS: dict[str, list[tuple[str, int]]] = {
    "drift": [("own", SHORT)],  # 1 short, during the rep
    "partial_rom": [("own", SHORT), ("own", SHORT)],  # 2 short, end of rep
    "swing": [("own", LONG)],  # 1 long, end of rep
    "fast_lowering": [("own", LONG)],
    "asymmetry": [("own", SHORT), ("other", SHORT), ("own", SHORT), ("other", SHORT)],
    "fatigue": [("own", LONG)],  # 1 long, between sets
}

WORDS = {
    "drift": "elbow drift",
    "partial_rom": "partial range",
    "swing": "swing",
    "fast_lowering": "lowering too fast",
    "asymmetry": "uneven arms",
    "fatigue": "tiring",
}
SIDE = {0: "right", 1: "left"}


def beep_plan(fault: str, arm: int) -> list[tuple[int, int]]:
    """The (Hz, ms) beeps for a fault on an arm (0 = right band, 1 = left band)."""
    own, other = (HIGH, LOW) if arm == 0 else (LOW, HIGH)
    pitch = {"own": own, "other": other}
    return [(pitch[key], ms) for key, ms in PATTERNS[fault]]


class Speaker:
    """Say states and play fault cues without blocking the caller."""

    def __init__(self, voice: bool = True, sound: bool = True, rate: int = 210) -> None:
        self.voice, self.sound, self.rate = voice, sound, rate
        self.last_state: str | None = None
        self.jobs: queue.Queue[tuple[str, object]] = queue.Queue()
        self.busy = False  # True while a job is being spoken or beeped
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    # Called from the data side
    def state(self, text: str) -> None:
        """Say a state ("relaxed", "curling") only when it differs from the last one."""
        if text != self.last_state:
            self.last_state = text
            self.jobs.put(("state", text))

    def cue(self, fault: str, arm: int, say: bool = True) -> None:
        """Beep the fault's pattern for that arm and, if asked, name it."""
        self.jobs.put(("cue", (fault, arm, say)))

    def say(self, text: str) -> None:
        self.jobs.put(("say", text))

    def quiet(self) -> bool:
        """Nothing waiting and nothing playing: what was asked has been said."""
        return self.jobs.empty() and not self.busy

    def close(self, wait_s: float = 5.0) -> None:
        """Let queued speech finish (up to wait_s), then stop the thread."""
        self.jobs.put(("stop", None))
        self.thread.join(wait_s)

    # The speech thread
    def _run(self) -> None:
        engine = None
        if self.voice:
            import pyttsx3  # SAPI5 on Windows: offline, nothing leaves the laptop

            engine = pyttsx3.init()  # made in this thread: the engine is not thread-safe
            engine.setProperty("rate", self.rate)
        while True:
            kind, item = self.jobs.get()
            if kind == "stop":
                return
            self.busy = True
            try:
                self._do(engine, kind, item)
            finally:
                self.busy = False

    def _do(self, engine, kind: str, item: object) -> None:
        if kind == "state" and self._newer_state_waiting():
            return  # fell behind: skip to the newest state
        if kind == "cue":
            fault, arm, say = item
            self._beep(fault, arm)
            text = f"{WORDS[fault]}, {SIDE[arm]}" if say else None
        else:
            text = str(item)
        if text:
            if engine is not None:
                engine.say(text)
                engine.runAndWait()
            else:
                print(f"[speaker] {text}")

    def _newer_state_waiting(self) -> bool:
        with self.jobs.mutex:
            return any(kind == "state" for kind, _ in self.jobs.queue)

    def _beep(self, fault: str, arm: int) -> None:
        if not self.sound:
            return
        for hz, ms in beep_plan(fault, arm):
            if winsound is not None:
                winsound.Beep(hz, ms)  # blocks this thread only
            else:  # pragma: no cover
                print(f"[beep {hz} Hz {ms} ms]")
            time.sleep(GAP / 1000)


def main() -> None:
    speaker = Speaker()
    speaker.say("Curl bands audio check.")
    for fault in PATTERNS:
        for arm in (0, 1):
            speaker.cue(fault, arm)
    speaker.state("relaxed")
    speaker.close(wait_s=60)


if __name__ == "__main__":
    main()
