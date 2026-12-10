import { Activity, Check, Gauge, HeartPulse, RotateCcw, Square, TimerReset, TrendingDown, Waves, Zap } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { go } from "../App";
import { api, faultName, kg, type Action } from "../api";
import { unlockAudio } from "../cues";
import type { SetSummary, Status, useLive } from "../live";
import { ArmTag, FaultChip, Page, useToast } from "../ui";

const RPES = [6, 6.5, 7, 7.5, 8, 8.5, 9, 9.5, 10];

export function LiveScreen({ workoutId, live }: { workoutId: number; live: ReturnType<typeof useLive> }) {
  const st = live.status;
  const running = st && !["idle", "ended"].includes(st.state);
  const mine = running && st.workout_id === workoutId;

  if (running && !mine)
    return (
      <Page title="Band session" back={() => history.back()}>
        <div className="card stack">
          <p style={{ margin: 0 }}>A band session for another workout is still running.</p>
          <button className="btn primary" onClick={() => go({ name: "live", workoutId: st.workout_id! })}>
            Go to it
          </button>
        </div>
      </Page>
    );
  if (!mine) return <StartPanel workoutId={workoutId} live={live} />;
  return <Running st={st} live={live} workoutId={workoutId} />;
}

function StartPanel({ workoutId, live }: { workoutId: number; live: ReturnType<typeof useLive> }) {
  const saved = JSON.parse(sessionStorage.getItem("spotter-spot") ?? "null") as { exercise: string; weight: number | null } | null;
  const demoDefault = sessionStorage.getItem("spotter-demo") === String(workoutId);
  const [exercise] = useState(saved?.exercise ?? "Dumbbell curl");
  const [weight, setWeight] = useState<string>(saved?.weight != null ? String(saved.weight) : demoDefault ? "5" : "");
  const [demo, setDemo] = useState(demoDefault);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const ended = live.ended;

  const start = async () => {
    unlockAudio();
    setBusy(true);
    live.reset();
    try {
      await api.post("/api/live/start", { workout_id: workoutId, exercise, weight_kg: weight === "" ? null : Number(weight), demo });
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Page title={exercise} back={() => go({ name: "workout", id: workoutId })}>
      <div className="grid-2">
        <section className="card stack">
          {ended ? (
            <>
              <h2 className="h2">Session saved</h2>
              <p className="muted" style={{ margin: 0 }}>
                {live.sets.length} {live.sets.length === 1 ? "set" : "sets"} judged{ended.saved ? `; the recording is in ${ended.saved}` : ""}. The debrief has every rep, and you can correct any verdict there.
              </p>
              <div className="row wrap">
                <button className="btn primary" onClick={() => go({ name: "workout", id: workoutId })}>
                  Open the debrief
                </button>
                <button className="btn" onClick={() => live.reset()}>
                  Spot another set
                </button>
              </div>
            </>
          ) : (
            <>
              <h2 className="h2">Before you start</h2>
              <ol className="muted" style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 6 }}>
                <li>Both bands on: the right one on the biceps (pulse sensor against the skin), the left one on the other arm.</li>
                <li>Turn the bands on. The laptop connects to the right band, which relays the left.</li>
                <li>When you hear <em>Calibration</em>, let your arms hang still for a moment, then do three slow, clean curls together.</li>
              </ol>
              <div className="row wrap">
                <label className="field">
                  <span className="label">Dumbbell, kg</span>
                  <input className="input num" inputMode="decimal" value={weight} onChange={(e) => setWeight(e.target.value)} />
                </label>
                <div className="field">
                  <span className="label">Source</span>
                  <div className="seg">
                    <button aria-pressed={!demo} onClick={() => setDemo(false)}>Bands</button>
                    <button aria-pressed={demo} onClick={() => setDemo(true)}>Demo recording</button>
                  </div>
                </div>
              </div>
              <button className="btn primary" disabled={busy} onClick={start}>
                <Activity /> {busy ? "Starting…" : demo ? "Play the demo" : "Connect and start"}
              </button>
            </>
          )}
        </section>
        <section className="card">
          <h2 className="label" style={{ marginBottom: 12 }}>What the bands decide</h2>
          <div className="actions-log">
            <Explain icon={<Zap />} title="Fault cues">Elbow drift, swing, partial range, lowering too fast, arms out of sync. A beep (right arm high, left low) and the fault's name.</Explain>
            <Explain icon={<Square />} title="Last rep call">When reps slow down, effort drops and swing or drift creeps in. Any two of the three; effort alone never calls it.</Explain>
            <Explain icon={<TimerReset />} title="Rest timer">Your pulse decides: go again when your heart rate is back near resting, or after 3 minutes.</Explain>
            <Explain icon={<Gauge />} title="Next load and RPE">From how much your reps slowed, plus fatigue and faults.</Explain>
          </div>
        </section>
      </div>
    </Page>
  );
}

function Explain({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <div className="action">
      {icon}
      <div>
        <strong>{title}</strong>
        <div className="muted" style={{ fontSize: 13.5 }}>{children}</div>
      </div>
    </div>
  );
}

function Running({ st, live, workoutId }: { st: Status; live: ReturnType<typeof useLive>; workoutId: number }) {
  const toast = useToast();
  const [stopping, setStopping] = useState(false);
  const stop = async () => {
    setStopping(true);
    try {
      await api.post("/api/live/stop");
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setStopping(false);
    }
  };
  const recalibrate = async () => {
    await api.post("/api/live/recalibrate");
    toast("Calibration cleared. Arms by your sides, hold still, then three clean reps.");
  };
  const calibrated = st.calibration?.done;

  return (
    <Page
      title={st.exercise}
      back={() => go({ name: "workout", id: workoutId })}
      right={
        <>
          <span className="chip">{kg(st.weight)}</span>
          {st.demo && <span className="chip warn">Demo</span>}
          {!live.connected && <span className="chip bad">Reconnecting</span>}
          <button className="btn small danger" disabled={stopping} onClick={stop}>
            <Square /> {stopping ? "Saving…" : "End session"}
          </button>
        </>
      }
    >
      {live.banner && (
        <div className={`cue-band${live.banner.kind === "fault" ? "" : " info"}`} key={live.banner.at} role="alert">
          {live.banner.kind === "fault" ? <Zap size={20} /> : live.banner.kind === "action" ? <Square size={20} /> : <Check size={20} />}
          <span>{live.banner.text}</span>
          {live.banner.detail && <span className="mono">{live.banner.detail}</span>}
        </div>
      )}
      <div className="grid-2" style={{ marginTop: live.banner ? 18 : 0 }}>
        <div className="stack">
          {st.state === "connecting" && <Connecting st={st} />}
          {st.state === "calibrating" && <Calibrating st={st} said={live.said} />}
          {(st.state === "ready" || st.state === "in_set") && <InSet st={st} live={live} />}
          {st.state === "resting" && <Resting st={st} last={live.sets[live.sets.length - 1]} />}
          {live.sets.length > 0 && st.state !== "resting" && <SetList sets={live.sets} />}
        </div>
        <div className="stack">
          {calibrated ? <FusionCard st={st} /> : <SaidCard said={live.said} />}
          {live.actions.length > 0 && <ActionsCard actions={live.actions} />}
          {calibrated && st.baselines && (
            <section className="card">
              <div className="card-head">
                <h2 className="label">Your baseline</h2>
                <button className="link-btn" onClick={recalibrate}>
                  <RotateCcw size={14} /> Redo calibration
                </button>
              </div>
              <div className="kv">
                {Object.values(st.baselines).map((b) => (
                  <span key={b.arm} style={{ display: "contents" }}>
                    <ArmTag arm={b.arm} />
                    <span className="mono" style={{ fontSize: 12.5 }}>
                      rise {b.hand_rise_deg.toFixed(0)}° · elbow +{b.upper_forward_deg.toFixed(0)}° · {b.lift_s.toFixed(1)} s up · {b.lower_s.toFixed(1)} s down
                    </span>
                  </span>
                ))}
              </div>
              <p className="muted" style={{ fontSize: 13, marginBottom: 0 }}>
                Every rep is judged against these three curls. If they weren't your normal, clean reps, redo them.
              </p>
            </section>
          )}
        </div>
      </div>
    </Page>
  );
}

function Connecting({ st }: { st: Status }) {
  const arms = st.arms ?? {};
  return (
    <section className="card">
      <h2 className="h2" style={{ marginBottom: 14 }}>Connecting to the bands</h2>
      <div className="steps">
        <Step state={arms["0"] ? "done" : "now"} title="Right band" detail={arms["0"] ? "Streaming" : "Looking for arm-0 over Bluetooth"} />
        <Step state={arms["1"] ? "done" : arms["0"] ? "now" : "todo"} title="Left band" detail={arms["1"] ? "Streaming through the right band" : "Waiting for its frames"} />
        <Step state={st.clock_linked ? "done" : "todo"} title="Clocks linked" detail={st.clock_linked ? "Both arms on one timeline" : "Needs a few sync messages"} />
      </div>
    </section>
  );
}

function Calibrating({ st, said }: { st: Status; said: string }) {
  const c = st.calibration!;
  const still = c.still["0"] && c.still["1"];
  return (
    <section className="card">
      <h2 className="h2" style={{ marginBottom: 14 }}>Calibration</h2>
      <div className="steps">
        <Step state="done" title="Bands connected" detail="Both arms streaming, clocks linked" />
        <Step
          state={still ? "done" : c.listening ? "now" : "todo"}
          title="Arms hanging still"
          detail={
            <span className="row" style={{ gap: 8 }}>
              <ArmTag arm={0} /> {c.still["0"] ? "found" : "…"} <ArmTag arm={1} /> {c.still["1"] ? "found" : "…"}
            </span>
          }
        />
        <Step
          state={c.done ? "done" : still ? "now" : "todo"}
          title="Three clean curls, together"
          detail={
            <span className="curl-pips" aria-label={`${c.together} of 3`}>
              {[0, 1, 2].map((i) => (
                <i key={i} className={i < c.together ? "on" : ""} />
              ))}
            </span>
          }
        />
      </div>
      {said && (
        <p className="mono gold" style={{ fontSize: 12.5, marginBottom: 0 }}>
          “{said}”
        </p>
      )}
    </section>
  );
}

function Step({ state, title, detail }: { state: "done" | "now" | "todo"; title: string; detail: ReactNode }) {
  return (
    <div className="step" data-s={state}>
      <span className="dot">{state === "done" && <Check />}</span>
      <strong>{title}</strong>
      <span className="muted" style={{ fontSize: 13.5 }}>{detail}</span>
    </div>
  );
}

function InSet({ st, live }: { st: Status; live: ReturnType<typeof useLive> }) {
  const reps = st.set_reps ?? { "0": 0, "1": 0 };
  return (
    <>
      <section className="card">
        <div className="card-head">
          <h2 className="label">{st.state === "ready" ? "Calibrated. Start your set" : `Set ${st.sets_done + 1}`}</h2>
          {st.heart_bpm && (
            <span className="chip">
              <HeartPulse size={13} /> {Math.round(st.heart_bpm)} bpm
            </span>
          )}
        </div>
        <div className="counter">
          {[0, 1].map((a) => (
            <div key={a}>
              <div className="row" style={{ gap: 8, marginBottom: 6 }}>
                <ArmTag arm={a} />
                <span className="state-word muted">{st.rep_state?.[String(a)] ?? "relaxed"}</span>
              </div>
              <Counter n={reps[String(a)] ?? 0} />
              <span className="mono muted" style={{ fontSize: 12 }}>
                elbow {Math.round(st.angles?.[String(a)]?.flexion ?? 0)}°
              </span>
            </div>
          ))}
        </div>
      </section>
      <section className="card">
        <h2 className="label" style={{ marginBottom: 6 }}>Reps</h2>
        {live.feed.length === 0 ? (
          <p className="muted">Each rep appears here with its verdict as you finish it.</p>
        ) : (
          <div className="feed">
            {live.feed.map((f, i) => (
              <div className="feed-row" key={f.key}>
                <span className="mono muted">#{live.feed.length - i}</span>
                <span className="muted" style={{ fontSize: 13 }}>
                  {f.right && <>R {f.right.lift_s.toFixed(1)} s up, {f.right.lower_s.toFixed(1)} s down</>}
                  {f.right && f.left && " · "}
                  {f.left && <>L {f.left.lift_s.toFixed(1)} s up</>}
                </span>
                <FaultChip label={f.main?.label ?? "normal"} />
              </div>
            ))}
          </div>
        )}
      </section>
    </>
  );
}

function Counter({ n }: { n: number }) {
  const prev = useRef(n);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (n !== prev.current) setTick((t) => t + 1);
    prev.current = n;
  }, [n]);
  return (
    <div className={`big-n${tick ? " tick" : ""}`} key={tick}>
      {n}
    </div>
  );
}

function Resting({ st, last }: { st: Status; last?: SetSummary }) {
  const rest = st.rest;
  const toast = useToast();
  const [applied, setApplied] = useState(false);
  const [rpe, setRpe] = useState<string>("");
  const mmss = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
  const apply = async () => {
    if (!last) return;
    await api.post("/api/live/load", { change_kg: last.load_change });
    setApplied(true);
    toast(`Next set at ${kg((st.weight ?? 0) + last.load_change)}.`);
  };
  const logRpe = async (v: string) => {
    setRpe(v);
    if (last && v) await api.patch(`/api/sets/${last.set_id}`, { rpe: Number(v) });
  };
  return (
    <>
      <section className="card">
        <div className="card-head">
          <h2 className="label">Rest</h2>
          {rest?.ready ? <span className="chip ok">Ready</span> : <span className="chip warn">Recovering</span>}
        </div>
        <div className="big-n">{rest ? mmss(rest.waited_s) : "0:00"}</div>
        <div className={`bar${rest?.ready ? " ready" : ""}`} style={{ margin: "16px 0 10px" }}>
          <i style={{ width: `${Math.min(100, ((rest?.waited_s ?? 0) / (rest?.max_s ?? 180)) * 100)}%` }} />
        </div>
        <div className="row between wrap">
          <span className="row" style={{ gap: 8 }}>
            <HeartPulse size={16} className="red" />
            <span className="figure">{rest?.bpm ? Math.round(rest.bpm) : "–"}</span>
            <span className="muted">bpm{rest?.target_bpm ? `, go under ${Math.round(rest.target_bpm)}` : ""}</span>
          </span>
          <span className="muted" style={{ fontSize: 13 }}>{rest?.reason}</span>
        </div>
      </section>
      {last && (
        <section className="card stack">
          <div className="card-head" style={{ marginBottom: 0 }}>
            <h2 className="h2">Set {st.sets_done}</h2>
            <span className={`chip ${last.faulty ? "bad" : "ok"}`}>
              {last.faulty ? `${last.faulty} faulty of ${last.reps}` : `${last.reps} clean reps`}
            </span>
          </div>
          <div className="kv">
            <span className="label">Fatigue</span>
            <span>{last.fatigue.fatigued ? <span className="red">{last.fatigue.reason}</span> : "Not tired yet"}</span>
            <span className="label">Bands' RPE</span>
            <span>
              <span className="figure">{last.estimated_rpe ?? "–"}</span> <span className="muted" style={{ fontSize: 13 }}>{last.rpe_reason}</span>
            </span>
            <span className="label">Your RPE</span>
            <select className="input" style={{ width: 96 }} value={rpe} onChange={(e) => logRpe(e.target.value)} aria-label="Your RPE for this set">
              <option value="">–</option>
              {RPES.map((r) => (
                <option key={r}>{r}</option>
              ))}
            </select>
          </div>
          <div className="decision">
            <div className="row between wrap">
              <div>
                <span className="label">Next set</span>
                <div className="h2">
                  {last.load_change > 0 ? `Add ${last.load_change} kg` : last.load_change < 0 ? `Drop ${-last.load_change} kg` : "Same weight"}
                </div>
                <span className="muted" style={{ fontSize: 13 }}>{last.load_reason}</span>
              </div>
              {last.load_change !== 0 && (
                <button className="btn small" disabled={applied} onClick={apply}>
                  {applied ? "Applied" : "Apply"}
                </button>
              )}
            </div>
          </div>
        </section>
      )}
    </>
  );
}

function SetList({ sets }: { sets: SetSummary[] }) {
  return (
    <section className="card">
      <h2 className="label" style={{ marginBottom: 6 }}>Sets so far</h2>
      {sets.map((s, i) => (
        <div className="feed-row" key={s.set_id} style={{ animation: "none" }}>
          <span className="mono muted">Set {i + 1}</span>
          <span className="muted" style={{ fontSize: 13 }}>
            {s.reps} reps · RPE ~{s.estimated_rpe ?? "–"} · {s.load_change > 0 ? `+${s.load_change} kg next` : s.load_change < 0 ? `${s.load_change} kg next` : "same next"}
          </span>
          <span className={`chip ${s.faulty ? "bad" : "ok"}`}>{s.faulty ? `${s.faulty} faulty` : "Clean"}</span>
        </div>
      ))}
    </section>
  );
}

function FusionCard({ st }: { st: Status }) {
  const f = st.fusion;
  if (!f) return null;
  const lifts = f.tempo.lifts;
  const vote = (on: boolean, label = "Voting") => <span className={`vote ${on ? "red" : "muted"}`}>{on ? label : "Quiet"}</span>;
  return (
    <section className="card">
      <h2 className="label" style={{ marginBottom: 4 }}>Sensor fusion</h2>
      <div className="fusion">
        <div className="fuse">
          <span className="row src" style={{ gap: 8 }}><Activity size={16} /> Arm angles</span>
          <span className={`vote ${f.angles.ok ? "green" : "red"}`}>{f.angles.ok ? "Form OK" : f.angles.faults.map((x) => faultName(x)).join(", ")}</span>
          <span className="how">Gyro + accelerometer, complementary filter → elbow and upper-arm angles → fault rules</span>
        </div>
        <div className="fuse">
          <span className="row src" style={{ gap: 8 }}><TrendingDown size={16} /> Tempo</span>
          {vote(f.tempo.vote, "Slowing")}
          <span className="how">
            {lifts.length ? `Lift times ${lifts.slice(-5).map((l) => l.toFixed(1)).join(", ")} s` : "Lift time of each rep vs your first reps"}
          </span>
        </div>
        <div className="fuse">
          <span className="row src" style={{ gap: 8 }}><Waves size={16} /> Momentum</span>
          {vote(f.momentum.vote, "Swing/drift")}
          <span className="how">Swing or drift on the last rep</span>
        </div>
        <div className="fuse">
          <span className="row src" style={{ gap: 8 }}><Zap size={16} /> Muscle effort <span className="chip" style={{ height: 20, fontSize: 9 }}>beta</span></span>
          {f.effort.available ? vote(f.effort.vote, "Dropping") : <span className="vote muted">No model</span>}
          <span className="how">
            Pulse + motion features → EMG-taught model{f.effort.last !== null ? ` · last rep ${(f.effort.last * 100).toFixed(0)}% of calibration` : ""}
          </span>
        </div>
        <div className="fuse">
          <span className="row src" style={{ gap: 8 }}><HeartPulse size={16} /> Heart rate</span>
          <span className="vote muted">{f.heart.bpm ? `${Math.round(f.heart.bpm)} bpm` : "Reading…"}</span>
          <span className="how">Pulse sensor on the biceps → fatigue vote after a set and the rest timer{f.heart.rest ? ` · resting ${Math.round(f.heart.rest)}` : ""}</span>
        </div>
      </div>
      <div className={`decision${f.end_set.fire ? " fire" : ""}`}>
        <span className="label">Last-rep call</span>
        <div style={{ fontWeight: 600, color: "var(--strong)", marginTop: 4 }}>{f.end_set.fire ? "Rack it after this rep" : "Keep going"}</div>
        <span className="muted" style={{ fontSize: 13 }}>{f.end_set.reason} · needs 2 of tempo, momentum, effort</span>
      </div>
    </section>
  );
}

function SaidCard({ said }: { said: string }) {
  return (
    <section className="card">
      <h2 className="label" style={{ marginBottom: 10 }}>The coach says</h2>
      <p className="h2" style={{ fontSize: "1.6rem" }}>{said || "…"}</p>
      <p className="muted" style={{ fontSize: 13, marginBottom: 0 }}>Cues play from this browser. Switch them to the laptop's voice in Settings.</p>
    </section>
  );
}

const ACTION_TEXT: Record<Action["kind"], (a: Action) => string> = {
  end_set: () => "Last-rep call",
  rest_ready: () => "Rested",
  next_load: (a) => (a.change_kg! > 0 ? `Add ${a.change_kg} kg next set` : a.change_kg! < 0 ? `Drop ${-a.change_kg!} kg next set` : "Same weight next set"),
  estimated_rpe: (a) => `Estimated RPE ${a.rpe}`,
  fatigue: () => "Fatigue",
};

function ActionsCard({ actions }: { actions: Action[] }) {
  return (
    <section className="card">
      <h2 className="label" style={{ marginBottom: 6 }}>Decisions, and why</h2>
      <div className="actions-log">
        {actions.slice(0, 8).map((a, i) => (
          <div className="action" key={i}>
            {a.kind === "end_set" ? <Square /> : a.kind === "rest_ready" ? <TimerReset /> : a.kind === "fatigue" ? <HeartPulse /> : <Gauge />}
            <div>
              <strong>{ACTION_TEXT[a.kind](a)}</strong>
              <div className="muted" style={{ fontSize: 13 }}>{a.reason}</div>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
