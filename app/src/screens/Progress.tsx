import { useEffect, useState } from "react";
import { api, fmtDay, type ProgressRow } from "../api";
import { Empty, LineChart, Page, useToast } from "../ui";

export function Progress() {
  const [rows, setRows] = useState<ProgressRow[] | null>(null);
  const [tests, setTests] = useState(false);
  const toast = useToast();
  useEffect(() => {
    api.get<ProgressRow[]>("/api/progress").then(setRows).catch((e) => toast(e.message, true));
  }, [toast]);
  const shown = (rows ?? []).filter((r) => tests || !r.is_test);
  const labels = shown.map((r) => fmtDay(r.day, { day: "numeric", month: "short" }));
  const clean = shown.map((r) => (r.checked ? (100 * (r.checked - r.faulty)) / r.checked : null));
  const totalChecked = shown.reduce((a, r) => a + r.checked, 0);
  const totalClean = shown.reduce((a, r) => a + r.checked - r.faulty, 0);

  return (
    <Page
      title="Progress"
      halo={3}
      right={
        <div className="seg" role="group" aria-label="Include test sessions">
          <button aria-pressed={!tests} onClick={() => setTests(false)}>Training</button>
          <button aria-pressed={tests} onClick={() => setTests(true)}>With tests</button>
        </div>
      }
    >
      {!rows && <div className="skeleton" style={{ height: 320 }} />}
      {rows && shown.length === 0 && (
        <Empty title="No band sessions yet">
          <p>Spot a few curl sets and your form, range and tempo trends build up here.</p>
        </Empty>
      )}
      {shown.length > 0 && (
        <div className="stack">
          <section className="card">
            <div className="card-head">
              <h2 className="h2">Clean reps</h2>
              <span className="figure gold" style={{ fontSize: 22 }}>
                {totalChecked ? Math.round((100 * totalClean) / totalChecked) : 0}%
                <span className="muted" style={{ fontSize: 13, marginLeft: 8 }}>of {totalChecked} checked</span>
              </span>
            </div>
            <LineChart labels={labels} series={[{ name: "Clean reps", color: "var(--green)", values: clean }]} yFmt={(v) => `${Math.round(v)}%`} yMin={0} />
          </section>
          <div className="grid-2" style={{ gridTemplateColumns: "1fr 1fr" }}>
            <section className="card">
              <div className="card-head">
                <h2 className="h2">Range</h2>
              </div>
              <LineChart labels={labels} series={[{ name: "Hand rise", color: "var(--blue)", values: shown.map((r) => r.hand_rise) }]} yFmt={(v) => `${Math.round(v)}°`} />
              <p className="muted" style={{ fontSize: 13, marginBottom: 0 }}>How high the hand rises in an average rep, right arm.</p>
            </section>
            <section className="card">
              <div className="card-head">
                <h2 className="h2">Tempo</h2>
              </div>
              <LineChart labels={labels} series={[{ name: "Lift time", color: "var(--gold)", values: shown.map((r) => r.lift_s) }]} yFmt={(v) => `${v.toFixed(1)} s`} />
              <p className="muted" style={{ fontSize: 13, marginBottom: 0 }}>Average time to lift, right arm. Slower under the same load means tiring.</p>
            </section>
          </div>
          <section className="card">
            <div className="card-head">
              <h2 className="h2">Curl weight</h2>
            </div>
            <LineChart labels={labels} series={[{ name: "Top curl", color: "var(--plum)", values: shown.map((r) => r.top_kg) }]} yFmt={(v) => `${v} kg`} yMin={0} />
          </section>
        </div>
      )}
    </Page>
  );
}
