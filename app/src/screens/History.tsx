import { ArrowRight, Radio } from "lucide-react";
import { useEffect, useState } from "react";
import { go } from "../App";
import { api, kg, type WorkoutSummary } from "../api";
import { Empty, Page, useToast } from "../ui";

export function History() {
  const [rows, setRows] = useState<WorkoutSummary[] | null>(null);
  const [tests, setTests] = useState(true);
  const toast = useToast();
  useEffect(() => {
    api.get<WorkoutSummary[]>("/api/workouts").then(setRows).catch((e) => toast(e.message, true));
  }, [toast]);
  const shown = (rows ?? []).filter((r) => tests || !r.is_test);
  const byMonth = new Map<string, WorkoutSummary[]>();
  for (const r of shown) {
    const m = new Date(r.day + "T12:00:00").toLocaleDateString("en-GB", { month: "long", year: "numeric" });
    byMonth.set(m, [...(byMonth.get(m) ?? []), r]);
  }
  return (
    <Page
      title="History"
      halo={2}
      right={
        <div className="seg" role="group" aria-label="Test sessions">
          <button aria-pressed={tests} onClick={() => setTests(true)}>All</button>
          <button aria-pressed={!tests} onClick={() => setTests(false)}>Training only</button>
        </div>
      }
    >
      {!rows && <div className="skeleton" style={{ height: 320 }} />}
      {rows && shown.length === 0 && (
        <Empty title="Nothing logged yet">
          <p>Start a workout from Today. Recorded band sessions can be added with <code className="mono">uv run python -m gateway.import_history</code>.</p>
        </Empty>
      )}
      <div className="stack">
        {[...byMonth.entries()].map(([month, list]) => (
          <section className="card" key={month}>
            <h2 className="label" style={{ marginBottom: 4 }}>{month}</h2>
            <div className="list">
              {list.map((r) => {
                const d = new Date(r.day + "T12:00:00");
                return (
                  <button className="list-item" key={r.id} onClick={() => go({ name: "workout", id: r.id })}>
                    <div className="date-box">
                      <div className="d">{d.getDate()}</div>
                      <span className="label">{d.toLocaleDateString("en-GB", { weekday: "short" })}</span>
                    </div>
                    <div>
                      <div style={{ fontWeight: 600, color: "var(--strong)" }}>{r.name}</div>
                      <div className="row wrap" style={{ gap: 8, marginTop: 6 }}>
                        <span className="muted" style={{ fontSize: 13 }}>
                          {r.set_count} sets · {r.exercises.join(", ")}
                        </span>
                        {r.spotted_count > 0 && (
                          <span className="chip warn" style={{ height: 22 }}>
                            <Radio size={11} /> {r.spotted_count} spotted
                          </span>
                        )}
                        {r.is_test && <span className="chip" style={{ height: 22 }}>Test session</span>}
                      </div>
                    </div>
                    <span className="row" style={{ gap: 14 }}>
                      {r.top_curl_kg ? <span className="figure hide-narrow">{kg(r.top_curl_kg)}</span> : null}
                      <ArrowRight size={16} />
                    </span>
                  </button>
                );
              })}
            </div>
          </section>
        ))}
      </div>
    </Page>
  );
}
