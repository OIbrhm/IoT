import { useEffect, useState } from "react";
import { api, fmtDay, kg, verdictLabel, type Workout } from "../api";
import { FaultChip } from "../ui";

/** What a coach sees through a share link: one workout, read-only. */
export function Shared({ token }: { token: string }) {
  const [w, setW] = useState<Workout | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.get<Workout>(`/api/share/${token}`).then(setW).catch((e) => setError(e.message));
  }, [token]);
  if (error)
    return (
      <div className="auth">
        <div className="card">
          <h1 className="h2">Link unavailable</h1>
          <p className="muted">{error}</p>
        </div>
      </div>
    );
  if (!w) return <div className="auth" />;
  return (
    <>
      <div className="halo" data-v={2} aria-hidden="true" />
      <div className="page">
        <header className="head">
          <h1 className="title">{w.name}</h1>
          <div className="row wrap">
            <span className="chip">{fmtDay(w.day)}</span>
            <span className="chip warn">Read-only</span>
          </div>
        </header>
        <section className="card">
          <table className="sets">
            <thead>
              <tr>
                <th>Exercise</th>
                <th>kg</th>
                <th>Reps</th>
                <th>RPE</th>
                <th>Form</th>
              </tr>
            </thead>
            <tbody>
              {w.sets.map((s) => {
                const faults = s.verdicts.map(verdictLabel).filter((l) => l !== "normal");
                return (
                  <tr key={s.id} className="done">
                    <td>{s.exercise}</td>
                    <td className="mono">{kg(s.weight_kg)}</td>
                    <td className="mono">{s.reps ?? "–"}</td>
                    <td className="mono">{s.rpe ?? "–"}{s.estimated_rpe !== null && <span className="muted"> · bands {s.estimated_rpe}</span>}</td>
                    <td>
                      {s.spotted ? (
                        <div className="row wrap" style={{ gap: 6 }}>
                          {faults.length === 0 ? <FaultChip label="normal" /> : [...new Set(faults)].map((f) => <FaultChip key={f} label={f} />)}
                        </div>
                      ) : (
                        <span className="muted">–</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </section>
        <p className="muted" style={{ fontSize: 13 }}>Shared from Spotter. The athlete can revoke this link at any time.</p>
      </div>
    </>
  );
}
