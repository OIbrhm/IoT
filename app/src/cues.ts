// The browser plays the band's cues: the same beep patterns as gateway/speaker.py
// (right arm high, left arm low), then speaks the words.

const HIGH = 1200;
const LOW = 700;
const SHORT = 120;
const LONG = 500;
const GAP = 90;

type Beat = ["own" | "other", number];

const PATTERNS: Record<string, Beat[]> = {
  drift: [["own", SHORT]],
  partial_rom: [["own", SHORT], ["own", SHORT]],
  swing: [["own", LONG]],
  fast_lowering: [["own", LONG]],
  asymmetry: [["own", SHORT], ["other", SHORT], ["own", SHORT], ["other", SHORT]],
  fatigue: [["own", LONG]],
};

let ctx: AudioContext | null = null;

function audio(): AudioContext {
  if (!ctx) ctx = new AudioContext();
  if (ctx.state === "suspended") void ctx.resume();
  return ctx;
}

/** Browsers only allow sound after a click: call this from the Start button. */
export function unlockAudio() {
  audio();
}

export function beep(fault: string, arm: number): number {
  const ac = audio();
  const own = arm === 0 ? HIGH : LOW;
  const other = arm === 0 ? LOW : HIGH;
  let t = ac.currentTime + 0.02;
  for (const [key, ms] of PATTERNS[fault] ?? [["own", SHORT]]) {
    const osc = ac.createOscillator();
    const gain = ac.createGain();
    osc.type = "sine";
    osc.frequency.value = key === "own" ? own : other;
    gain.gain.setValueAtTime(0, t);
    gain.gain.linearRampToValueAtTime(0.25, t + 0.01);
    gain.gain.setValueAtTime(0.25, t + ms / 1000 - 0.015);
    gain.gain.linearRampToValueAtTime(0, t + ms / 1000);
    osc.connect(gain).connect(ac.destination);
    osc.start(t);
    osc.stop(t + ms / 1000 + 0.02);
    t += (ms + GAP) / 1000;
  }
  return (t - ac.currentTime) * 1000;
}

export function speak(text: string) {
  if (!("speechSynthesis" in window)) return;
  const u = new SpeechSynthesisUtterance(text);
  u.rate = 1.05;
  u.lang = "en-GB";
  window.speechSynthesis.speak(u);
}

export function cue(fault: string, arm: number, words: string) {
  const ms = beep(fault, arm);
  window.setTimeout(() => speak(`${words}, ${arm === 0 ? "right" : "left"}`), ms + 60);
}
