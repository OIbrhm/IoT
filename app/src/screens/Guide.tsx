import { Volume2 } from "lucide-react";
import { beep, speak, unlockAudio } from "../cues";
import { Page } from "../ui";

const FAULTS = [
  {
    key: "drift",
    name: "Elbow drift",
    when: "During the rep",
    what: "Your elbow travels forward as you lift, so the front of the shoulder joins in and takes load off the biceps.",
    fix: "Pin the elbows to your sides. If you can't, the weight is too heavy for strict reps.",
    detect: "Upper arm more than 30° further forward than in your calibration reps.",
    beat: "1 short",
  },
  {
    key: "swing",
    name: "Swing",
    when: "End of the rep",
    what: "You throw the weight up with your hips and shoulders: a fast, jerky lift.",
    fix: "Stand tall, brace, and start each rep from a dead hang without a run-up.",
    detect: "Elbow drift with a lift faster than 0.8 s.",
    beat: "1 long",
  },
  {
    key: "partial_rom",
    name: "Partial range",
    when: "End of the rep",
    what: "The hand stops short of the top, or you don't straighten at the bottom.",
    fix: "Full range: hand up to the shoulder, arm straight at the bottom.",
    detect: "Hand rises less than 80% of your calibration reps.",
    beat: "2 short",
  },
  {
    key: "fast_lowering",
    name: "Lowering too fast",
    when: "End of the rep",
    what: "The weight drops instead of being lowered, skipping the part of the rep that builds the most strength.",
    fix: "Take about two seconds to lower.",
    detect: "Lowering under 0.45 s and under half your calibration time.",
    beat: "1 long",
  },
  {
    key: "asymmetry",
    name: "Arms out of sync",
    when: "End of the rep",
    what: "One arm starts clearly later than the other, often the weaker or more tired side.",
    fix: "Start both arms together; slow down until they match.",
    detect: "One arm starts more than 0.25 s after the other. The cue names the late arm.",
    beat: "alternating",
  },
  {
    key: "fatigue",
    name: "Fatigue",
    when: "Between sets",
    what: "Clean form, but the muscle is running out: reps slow down and your heart rate stays up.",
    fix: "Rest longer, or drop the weight for the next set.",
    detect: "Either vote: the last reps lift 20% slower than the first, or heart rate 15 bpm over resting after the set.",
    beat: "1 long",
  },
];

export function Guide() {
  const play = (key: string, arm: number, name: string) => {
    unlockAudio();
    const ms = beep(key, arm);
    window.setTimeout(() => speak(`${name}, ${arm === 0 ? "right" : "left"}`), ms + 60);
  };
  return (
    <Page title="Fault guide" halo={4}>
      <div className="grid-2" style={{ gridTemplateColumns: "1fr 1fr" }}>
        <section className="card" style={{ gridColumn: "1 / -1" }}>
          <h2 className="label" style={{ marginBottom: 8 }}>How the cues work</h2>
          <p style={{ margin: 0, maxWidth: "70ch" }}>
            Each fault has a beep pattern, copied from the vibration patterns the bands were designed for. The right arm beeps high and the
            left arm low, so you know which side without looking. Every threshold is personal: it's measured against your three calibration reps.
          </p>
        </section>
        {FAULTS.map((f) => (
          <section className="card" key={f.key} style={{ marginTop: 0 }}>
            <div className="card-head">
              <h2 className="h2">{f.name}</h2>
              <span className="chip">{f.when}</span>
            </div>
            <p style={{ marginTop: 0 }}>{f.what}</p>
            <div className="kv" style={{ marginBottom: 16 }}>
              <span className="label">Fix</span>
              <span>{f.fix}</span>
              <span className="label">Detected</span>
              <span className="muted">{f.detect}</span>
            </div>
            <div className="row wrap">
              <button className="btn small" onClick={() => play(f.key, 0, f.name)}>
                <Volume2 /> Right arm · {f.beat}
              </button>
              {f.key !== "fatigue" && (
                <button className="btn small" onClick={() => play(f.key, 1, f.name)}>
                  <Volume2 /> Left arm
                </button>
              )}
            </div>
          </section>
        ))}
      </div>
    </Page>
  );
}
