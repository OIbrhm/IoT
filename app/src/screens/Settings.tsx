import { useEffect, useState } from "react";
import { api, fmtDay, type Settings } from "../api";
import { Page, useToast } from "../ui";

type Share = { token_hash: string; workout_id: number; expires_at: string; revoked: boolean; name: string; day: string };

export function SettingsScreen({ settings, save }: { settings: Settings; save: (p: Partial<Settings>) => Promise<void> }) {
  const toast = useToast();
  const [rest, setRest] = useState(settings.rest_bpm ? String(settings.rest_bpm) : "");
  const [shares, setShares] = useState<Share[]>([]);
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const loadShares = () => api.get<Share[]>("/api/shares").then(setShares).catch(() => {});
  useEffect(() => {
    loadShares();
  }, []);

  const set = async (p: Partial<Settings>) => {
    try {
      await save(p);
    } catch (e) {
      toast((e as Error).message, true);
    }
  };
  const revoke = async (h: string) => {
    await api.del(`/api/shares/${h}`);
    loadShares();
    toast("Link revoked. It stops working straight away.");
  };
  const change = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post("/api/auth/change", { current, new: next });
      setCurrent("");
      setNext("");
      toast("Passphrase changed.");
    } catch (err) {
      toast((err as Error).message, true);
    }
  };
  const signOut = async () => {
    await api.post("/api/auth/logout");
    location.reload();
  };
  const active = shares.filter((s) => !s.revoked && new Date(s.expires_at) > new Date());

  return (
    <Page title="Settings" halo={5}>
      <div className="grid-2" style={{ gridTemplateColumns: "1fr 1fr" }}>
        <div className="stack">
          <section className="card stack">
            <h2 className="h2">Cues</h2>
            <Row label="Say">
              <div className="seg">
                {(["faults", "reps", "none"] as const).map((m) => (
                  <button key={m} aria-pressed={settings.cue_mode === m} onClick={() => set({ cue_mode: m })}>
                    {m === "faults" ? "Faults" : m === "reps" ? "Every rep" : "Silent"}
                  </button>
                ))}
              </div>
            </Row>
            <Row label="Play from">
              <div className="seg">
                <button aria-pressed={settings.cue_device === "browser"} onClick={() => set({ cue_device: "browser" })}>This browser</button>
                <button aria-pressed={settings.cue_device === "laptop"} onClick={() => set({ cue_device: "laptop" })}>Laptop voice</button>
              </div>
            </Row>
            <Row label="Voice">
              <span className="muted">Laptop and browser voices now. A custom coach voice is on the way.</span>
            </Row>
          </section>
          <section className="card stack">
            <h2 className="h2">Heart</h2>
            <p className="muted" style={{ margin: 0 }}>
              Your resting heart rate sets the fatigue vote and the rest timer. Leave it empty and it's measured while you calibrate; set it if you
              start a session already warm.
            </p>
            <Row label="Resting, bpm">
              <div className="row">
                <input className="input num" inputMode="numeric" value={rest} onChange={(e) => setRest(e.target.value)} placeholder="auto" />
                <button className="btn small" onClick={() => set({ rest_bpm: rest ? Number(rest) : null })}>Save</button>
              </div>
            </Row>
          </section>
          <section className="card stack">
            <h2 className="h2">Look</h2>
            <Row label="Theme">
              <div className="seg">
                <button aria-pressed={settings.theme === "dark"} onClick={() => set({ theme: "dark" })}>Dark</button>
                <button aria-pressed={settings.theme === "light"} onClick={() => set({ theme: "light" })}>Light</button>
              </div>
            </Row>
          </section>
        </div>
        <div className="stack">
          <section className="card stack">
            <h2 className="h2">Shared links</h2>
            {active.length === 0 ? (
              <p className="muted" style={{ margin: 0 }}>No live links. Share a workout from its page; links are read-only and expire after 7 days.</p>
            ) : (
              <div className="list">
                {active.map((s) => (
                  <div className="list-item" key={s.token_hash} style={{ gridTemplateColumns: "1fr auto" }}>
                    <span>
                      <strong>{s.name}</strong>, {fmtDay(s.day)}
                      <br />
                      <span className="muted" style={{ fontSize: 13 }}>Expires {new Date(s.expires_at).toLocaleString("en-GB")}</span>
                    </span>
                    <button className="btn small danger" onClick={() => revoke(s.token_hash)}>Revoke</button>
                  </div>
                ))}
              </div>
            )}
            <p className="muted" style={{ fontSize: 13, margin: 0 }}>
              A link only opens on the same Wi-Fi while this laptop is on. Everything else on the server answers this laptop only.
            </p>
          </section>
          <form className="card stack" onSubmit={change}>
            <h2 className="h2">Passphrase</h2>
            <label className="field">
              <span className="label">Current</span>
              <input className="input" type="password" value={current} onChange={(e) => setCurrent(e.target.value)} required />
            </label>
            <label className="field">
              <span className="label">New, 8 characters or more</span>
              <input className="input" type="password" value={next} onChange={(e) => setNext(e.target.value)} minLength={8} required />
            </label>
            <div className="row">
              <button className="btn">Change passphrase</button>
              <button type="button" className="link-btn" onClick={signOut}>Sign out</button>
            </div>
          </form>
          <section className="card">
            <h2 className="h2" style={{ marginBottom: 8 }}>Your data</h2>
            <p className="muted" style={{ margin: 0 }}>
              Heart rate and muscle signals are health data. They stay on this laptop, in its own database, behind your passphrase. Nothing is sent
              anywhere.
            </p>
          </section>
        </div>
      </div>
    </Page>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="row between wrap">
      <span className="label">{label}</span>
      {children}
    </div>
  );
}
