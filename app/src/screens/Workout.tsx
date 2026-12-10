import { Check, ChevronDown, Download, Link2, Plus, Radio, Trash2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { go } from "../App";
import { api, faultName, fmtDay, kg, SIDE, verdictLabel, type Rep, type Workout, type WorkoutSet } from "../api";
import type { useLive } from "../live";
import { ArmTag, FaultChip, Page, useToast } from "../ui";

const LABELS = ["normal", "drift", "swing", "partial_rom", "fast_lowering", "asymmetry_left", "asymmetry_right"];
const RPES = [6, 6.5, 7, 7.5, 8, 8.5, 9, 9.5, 10];

export function WorkoutScreen({ id, live }: { id: number; live: ReturnType<typeof useLive> }) {
  const [w, setW] = useState<Workout | null>(null);
  const [meta, setMeta] = useState<{ exercises: string[]; curls: string[] } | null>(null);
  const [adding, setAdding] = useState("Dumbbell curl");
  const [share, setShare] = useState<string | null>(null);
  const toast = useToast();

  const load = useCallback(() => {
    api.get<Workout>(`/api/workouts/${id}`).then(setW).catch((e) => toast(e.message, true));
  }, [id, toast]);
  useEffect(load, [load]);
  useEffect(() => {
    api.get<{ exercises: string[]; curls: string[] }>("/api/meta").then(setMeta).catch(() => {});
  }, []);
  // Refresh when a band set finishes elsewhere
  useEffect(() => {
    if (live.sets.length) load();
  }, [live.sets.length, load]);

  const groups = useMemo(() => {
    const out: { exercise: string; sets: WorkoutSet[] }[] = [];
    for (const s of w?.sets ?? []) {
      const g = out.find((x) => x.exercise === s.exercise);
      if (g) g.sets.push(s);
      else out.push({ exercise: s.exercise, sets: [s] });
    }
    return out;
  }, [w]);

  if (!w) return <Page title=" ">{<div className="skeleton" style={{ height: 300 }} />}</Page>;

  const isCurl = (ex: string) => meta?.curls.includes(ex) ?? ex.toLowerCase().includes("curl");

  const addSet = async (exercise: string) => {
    const prev = [...w.sets].reverse().find((s) => s.exercise === exercise);
    await api.post(`/api/workouts/${w.id}/sets`, { exercise, weight_kg: prev?.weight_kg ?? null });
    load();
  };
  const edit = async (s: WorkoutSet, patch: Partial<WorkoutSet>) => {
    setW({ ...w, sets: w.sets.map((x) => (x.id === s.id ? { ...x, ...patch } : x)) });
    try {
      await api.patch(`/api/sets/${s.id}`, patch);
    } catch (e) {
      toast((e as Error).message, true);
      load();
    }
  };
  const remove = async (s: WorkoutSet) => {
    await api.del(`/api/sets/${s.id}`);
    load();
  };
  const spot = (exercise: string, weight: number | null) => {
    sessionStorage.setItem("spotter-spot", JSON.stringify({ exercise, weight }));
    go({ name: "live", workoutId: w.id });
  };
  const makeShare = async () => {
    try {
      const r = await api.post<{ path: string; expires_at: string }>(`/api/workouts/${w.id}/share`, { days: 7 });
      const url = `${location.origin}${r.path}`;
      setShare(url);
      await navigator.clipboard?.writeText(url).catch(() => {});
      toast("Share link copied. It works for 7 days on this Wi-Fi; revoke it in Settings.");
    } catch (e) {
      toast((e as Error).message, true);
    }
  };
  const removeWorkout = async () => {
    if (!confirm(`Delete ${w.name} from ${fmtDay(w.day)}? Its sets and band results go too.`)) return;
    await api.del(`/api/workouts/${w.id}`);
    go({ name: "today" });
  };

  const running = live.status && !["idle", "ended"].includes(live.status.state) && live.status.workout_id === w.id;

  return (
    <Page
      title={w.name}
      back={() => history.back()}
      right={
        <>
          <span className="chip">{fmtDay(w.day, { weekday: "short", day: "numeric", month: "short" })}</span>
          {w.is_test && <span className="chip warn">Test session</span>}
          <a className="btn small" href={`/api/workouts/${w.id}/export`}>
            <Download /> Export
          </a>
          <button className="btn small" onClick={makeShare}>
            <Link2 /> Share
          </button>
          <button className="icon-btn" onClick={removeWorkout} aria-label="Delete workout">
            <Trash2 />
          </button>
        </>
      }
    >
      {share && (
        <div className="card" style={{ marginBottom: 16 }}>
          <span className="label">Share link</span>
          <p className="mono" style={{ wordBreak: "break-all", margin: "8px 0 0" }}>{share}</p>
        </div>
      )}
      {running && (
        <button className="btn gold" style={{ marginBottom: 16 }} onClick={() => go({ name: "live", workoutId: w.id })}>
          <Radio /> Band session running: back to the set
        </button>
      )}

      <div className="stack">
        {groups.map((g) => (
          <section className="card" key={g.exercise}>
            <div className="card-head">
              <h2 className="h2">{g.exercise}</h2>
              <div className="row">
                {isCurl(g.exercise) && !running && (
                  <button className="btn small gold" onClick={() => spot(g.exercise, [...g.sets].reverse().find((s) => s.weight_kg)?.weight_kg ?? null)}>
                    <Radio /> Spot this set
                  </button>
                )}
                <button className="btn small" onClick={() => addSet(g.exercise)}>
                  <Plus /> Set
                </button>
              </div>
            </div>
            <table className="sets">
              <thead>
                <tr>
                  <th>Set</th>
                  <th>kg</th>
                  <th>Reps</th>
                  <th>RPE</th>
                  <th className="hide-narrow">Form</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {g.sets.map((s, i) => (
                  <SetRow key={s.id} n={i + 1} s={s} edit={edit} remove={remove} />
                ))}
              </tbody>
            </table>
          </section>
        ))}

        <section className="card row wrap between">
          <div className="row wrap">
            <select className="input" value={adding} onChange={(e) => setAdding(e.target.value)} aria-label="Exercise">
              {(meta?.exercises ?? ["Dumbbell curl"]).map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
            <button className="btn" onClick={() => addSet(adding)}>
              <Plus /> Add exercise
            </button>
          </div>
          {isCurl(adding) && !running && (
            <button className="link-btn" onClick={() => spot(adding, null)}>
              <Radio size={15} /> Spot a {adding.toLowerCase()} set straight away
            </button>
          )}
        </section>
      </div>
    </Page>
  );
}

function SetRow({ n, s, edit, remove }: { n: number; s: WorkoutSet; edit: (s: WorkoutSet, p: Partial<WorkoutSet>) => void; remove: (s: WorkoutSet) => void }) {
  const [open, setOpen] = useState(false);
  const faults = s.verdicts.filter((v) => verdictLabel(v) !== "normal").length;
  return (
    <>
      <tr className={s.done ? "done" : ""}>
        <td className="set-n">{n}</td>
        <td>
          <input
            className="input num"
            inputMode="decimal"
            defaultValue={s.weight_kg ?? ""}
            aria-label={`Set ${n} weight in kg`}
            onBlur={(e) => {
              const v = e.target.value === "" ? null : Number(e.target.value);
              if (v !== s.weight_kg && (v === null || !Number.isNaN(v))) edit(s, { weight_kg: v });
            }}
          />
        </td>
        <td>
          <input
            className="input num"
            inputMode="numeric"
            defaultValue={s.reps ?? ""}
            key={s.reps ?? "r"}
            aria-label={`Set ${n} reps`}
            onBlur={(e) => {
              const v = e.target.value === "" ? null : Math.round(Number(e.target.value));
              if (v !== s.reps && (v === null || !Number.isNaN(v))) edit(s, { reps: v });
            }}
          />
        </td>
        <td>
          <div className="row" style={{ gap: 8 }}>
            <select className="input" style={{ width: 86 }} value={s.rpe ?? ""} aria-label={`Set ${n} RPE`} onChange={(e) => edit(s, { rpe: e.target.value ? Number(e.target.value) : null })}>
              <option value="">–</option>
              {RPES.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>
            {s.estimated_rpe !== null && (
              <span className="mono muted" style={{ fontSize: 12 }} title={s.result?.rpe_reason ?? ""}>
                bands {s.estimated_rpe}
              </span>
            )}
          </div>
        </td>
        <td className="hide-narrow">
          {s.spotted ? (
            <button className="link-btn" onClick={() => setOpen(!open)} aria-expanded={open}>
              {s.verdicts.length ? (
                <span className={faults ? "red" : "green"}>
                  {faults ? `${faults} of ${s.verdicts.length} faulty` : `${s.verdicts.length} clean`}
                </span>
              ) : (
                <span className="muted">Spotted</span>
              )}
              <ChevronDown size={14} style={{ transform: open ? "rotate(180deg)" : undefined, transition: "transform 160ms" }} />
            </button>
          ) : (
            <span className="muted">–</span>
          )}
        </td>
        <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
          <button className="icon-btn" aria-label={s.done ? "Mark not done" : "Mark done"} onClick={() => edit(s, { done: !s.done })} style={s.done ? { color: "var(--green)" } : undefined}>
            <Check />
          </button>
          <button className="icon-btn" aria-label="Delete set" onClick={() => remove(s)}>
            <Trash2 />
          </button>
        </td>
      </tr>
      {open && s.spotted && (
        <tr>
          <td colSpan={6} style={{ paddingTop: 0 }}>
            <Debrief s={s} />
          </td>
        </tr>
      )}
    </>
  );
}

function Debrief({ s }: { s: WorkoutSet }) {
  const [verdicts, setVerdicts] = useState(s.verdicts);
  const [editing, setEditing] = useState<number | null>(null);
  const toast = useToast();
  const reps = new Map<number, Rep>(s.reps_detail.map((r) => [r.id!, r]));
  const r = s.result;
  const relabel = async (vid: number, label: string) => {
    const original = verdicts.find((v) => v.id === vid)!;
    const value = label === (original.main_fault ?? "normal") ? null : label;
    setVerdicts(verdicts.map((v) => (v.id === vid ? { ...v, athlete_label: value } : v)));
    setEditing(null);
    try {
      await api.post(`/api/verdicts/${vid}/label`, { label: value });
      toast(value ? `Relabelled as ${faultName(value).toLowerCase()}. Saved as your label next to the coach's.` : "Back to the coach's verdict.");
    } catch (e) {
      toast((e as Error).message, true);
    }
  };
  const efforts = verdicts.map((v) => v.effort).filter((e): e is number => e !== null);
  const baseline = r?.baseline ? Object.values(r.baseline) : [];

  return (
    <div className="grid-2" style={{ padding: "8px 0 14px" }}>
      <div>
        <p className="label" style={{ marginBottom: 6 }}>Reps</p>
        <div className="feed" style={{ maxHeight: 360 }}>
          {verdicts.map((v, i) => {
            const right = v.right_rep ? reps.get(v.right_rep) : undefined;
            const left = v.left_rep ? reps.get(v.left_rep) : undefined;
            const label = verdictLabel(v);
            return (
              <div key={v.id} className="feed-row" style={{ animation: "none" }}>
                <span className="mono muted">#{i + 1}</span>
                <span className="muted" style={{ fontSize: 13 }}>
                  {right && <>R {right.hand_rise_deg.toFixed(0)}° · {right.lift_s.toFixed(1)} s up · {right.lower_s.toFixed(1)} s down</>}
                  {right && left && <br />}
                  {left && <>L {left.hand_rise_deg.toFixed(0)}° · {left.lift_s.toFixed(1)} s up</>}
                  {v.athlete_label && <><br /><span className="gold">Coach said {faultName(v.main_fault).toLowerCase()}</span></>}
                </span>
                {editing === v.id ? (
                  <div className="row wrap" style={{ gap: 6, justifyContent: "flex-end", maxWidth: 300 }}>
                    {LABELS.map((l) => (
                      <FaultChip key={l} label={l} pressed={l === label} onClick={() => relabel(v.id, l)} />
                    ))}
                  </div>
                ) : (
                  <FaultChip label={label} onClick={() => setEditing(v.id)} />
                )}
              </div>
            );
          })}
        </div>
        <p className="muted" style={{ fontSize: 13 }}>Tap a verdict to correct it. Your label is kept next to the coach's and becomes training data.</p>
      </div>
      <div className="stack">
        {r && (
          <div className="kv">
            <span className="label">Fatigue</span>
            <span>{r.fatigue?.reason ? (r.fatigue.fatigued ? <span className="red">Yes: {r.fatigue.reason}</span> : r.fatigue.reason === "none" ? "No" : r.fatigue.reason) : "–"}</span>
            <span className="label">Next load</span>
            <span>
              <span className="figure">{r.load_change === null ? "–" : r.load_change > 0 ? `+${r.load_change} kg` : r.load_change < 0 ? `${r.load_change} kg` : "Same"}</span>
              <br />
              <span className="muted" style={{ fontSize: 13 }}>{r.load_reason}</span>
            </span>
            <span className="label">RPE</span>
            <span>
              You {s.rpe ?? "–"}, bands {s.estimated_rpe ?? "–"}
              <br />
              <span className="muted" style={{ fontSize: 13 }}>{r.rpe_reason}</span>
            </span>
            {r.rest_s !== null && (
              <>
                <span className="label">Rest before</span>
                <span className="figure">{Math.round(r.rest_s)} s</span>
              </>
            )}
          </div>
        )}
        {efforts.length > 0 && (
          <div>
            <p className="label">Muscle effort · beta</p>
            <svg className="chart" viewBox={`0 0 ${efforts.length * 22} 60`} style={{ maxHeight: 70 }} role="img" aria-label="Estimated muscle effort per rep">
              {efforts.map((e, i) => (
                <rect key={i} x={i * 22 + 3} width={14} y={60 - Math.min(e, 2) * 28} height={Math.min(e, 2) * 28} rx={2} fill="var(--gold)" opacity={0.85} />
              ))}
            </svg>
            <p className="muted" style={{ fontSize: 12.5 }}>
              Estimated from the pulse sensor and arm motion, taught by EMG. It's rough (often no better than a flat guess on a new session), so it's only ever one vote and never acts alone.
            </p>
          </div>
        )}
        {baseline.length > 0 && (
          <div>
            <p className="label" style={{ marginBottom: 6 }}>Calibration baseline</p>
            <div className="kv">
              {baseline.map((b) => (
                <span key={b.arm} style={{ display: "contents" }}>
                  <ArmTag arm={b.arm} />
                  <span className="mono" style={{ fontSize: 12.5 }}>
                    {SIDE[b.arm]}: rise {b.hand_rise_deg.toFixed(0)}°, elbow +{b.upper_forward_deg.toFixed(0)}°, {b.lift_s.toFixed(1)} s up
                  </span>
                </span>
              ))}
            </div>
          </div>
        )}
        <p className="muted" style={{ fontSize: 12.5, margin: 0 }}>{kg(s.weight_kg)} · recording {s.session_id ?? "–"}</p>
      </div>
    </div>
  );
}
