import { ArrowRight, Play, Repeat } from "lucide-react";
import { useEffect, useState } from "react";
import { go } from "../App";
import { api, fmtDay, kg, verdictLabel, type Workout } from "../api";
import { Page, useToast, WeekStrip } from "../ui";

type TodayData = { week: { day: string; state: string }[]; last: Workout | null; today: Workout[] };

export function Today() {
  const [data, setData] = useState<TodayData | null>(null);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  useEffect(() => {
    api.get<TodayData>("/api/today").then(setData).catch((e) => toast(e.message, true));
  }, [toast]);

  const start = async (repeatId?: number) => {
    setBusy(true);
    try {
      const { id } = repeatId
        ? await api.post<{ id: number }>(`/api/workouts/${repeatId}/repeat`)
        : await api.post<{ id: number }>("/api/workouts", { name: "Arms" });
      go({ name: "workout", id });
    } catch (e) {
      toast((e as Error).message, true);
      setBusy(false);
    }
  };

  const demo = async () => {
    setBusy(true);
    try {
      const { id } = await api.post<{ id: number }>("/api/workouts", { name: "Demo session" });
      await api.post(`/api/workouts/${id}/sets`, { exercise: "Dumbbell curl", weight_kg: 5 });
      sessionStorage.setItem("spotter-demo", String(id));
      go({ name: "live", workoutId: id });
    } catch (e) {
      toast((e as Error).message, true);
      setBusy(false);
    }
  };

  const last = data?.last;
  const checked = last?.sets.flatMap((s) => s.verdicts) ?? [];
  const clean = checked.filter((v) => verdictLabel(v) === "normal").length;

  return (
    <Page title="Today" halo={1}>
      <div className="grid-2">
        <div className="stack">
          <section className="card">
            <div className="card-head">
              <h2 className="label">This week</h2>
            </div>
            {data ? <WeekStrip week={data.week} /> : <div className="skeleton" style={{ height: 72 }} />}
          </section>

          {data?.today.length ? (
            <section className="card">
              <div className="card-head">
                <h2 className="label">Logged today</h2>
              </div>
              <div className="list">
                {data.today.map((w) => (
                  <button key={w.id} className="list-item" onClick={() => go({ name: "workout", id: w.id })}>
                    <span className="h2" style={{ fontSize: "1.5rem" }}>{w.name}</span>
                    <span className="muted hide-narrow">
                      {w.sets.length} sets · {w.sets.filter((s) => s.spotted).length} spotted
                    </span>
                    <ArrowRight size={16} />
                  </button>
                ))}
              </div>
            </section>
          ) : null}

          <section className="card stack">
            <h2 className="h2">Train</h2>
            <p className="muted" style={{ margin: 0, maxWidth: "52ch" }}>
              Log any exercise as usual. On a curl set, choose <strong>Spot this set</strong> and the bands watch your form, cue faults
              as they happen and tell you when to stop, how long to rest and what to lift next.
            </p>
            <div className="row wrap">
              <button className="btn primary" disabled={busy} onClick={() => start()}>
                Start a workout
              </button>
              {last && (
                <button className="btn" disabled={busy} onClick={() => start(last.id)}>
                  <Repeat /> Repeat {last.name.toLowerCase()} from {fmtDay(last.day, { weekday: "long" })}
                </button>
              )}
            </div>
            <div className="divider" style={{ margin: "4px 0" }} />
            <div className="row between wrap">
              <span className="muted">No bands on? Watch a recorded session play through the live coach.</span>
              <button className="link-btn" disabled={busy} onClick={demo}>
                <Play size={15} /> Run the demo
              </button>
            </div>
          </section>
        </div>

        <section className="card">
          <div className="card-head">
            <h2 className="label">Last session</h2>
            {last && (
              <button className="link-btn" onClick={() => go({ name: "workout", id: last.id })}>
                Debrief <ArrowRight size={15} />
              </button>
            )}
          </div>
          {!data && <div className="skeleton" style={{ height: 180 }} />}
          {data && !last && <p className="muted">Your first workout will show here.</p>}
          {last && (
            <div className="stack">
              <div className="h2">{last.name}</div>
              <div className="kv">
                <span className="label">Day</span>
                <span className="figure">{fmtDay(last.day, { weekday: "short", day: "numeric", month: "short" })}</span>
                <span className="label">Sets</span>
                <span className="figure">{last.sets.length}</span>
                <span className="label">Top curl</span>
                <span className="figure">{kg(Math.max(...last.sets.filter((s) => s.spotted).map((s) => s.weight_kg ?? 0), 0) || null)}</span>
                <span className="label">Clean reps</span>
                <span className="figure">
                  {checked.length ? (
                    <>
                      {clean} <span className="muted">of {checked.length}</span>
                    </>
                  ) : (
                    "–"
                  )}
                </span>
                <span className="label">Load next</span>
                <span className="figure">
                  {(() => {
                    const r = [...last.sets].reverse().find((s) => s.result)?.result;
                    if (!r || r.load_change === null) return "–";
                    return r.load_change > 0 ? `+${r.load_change} kg` : r.load_change < 0 ? `${r.load_change} kg` : "Same";
                  })()}
                </span>
              </div>
            </div>
          )}
        </section>
      </div>
    </Page>
  );
}
