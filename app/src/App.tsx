import { Activity, BookOpen, CalendarDays, History as HistoryIcon, LineChart, Settings as Cog } from "lucide-react";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { api, ApiError, type Settings } from "./api";
import { unlockAudio } from "./cues";
import { useLive } from "./live";
import { Guide } from "./screens/Guide";
import { History } from "./screens/History";
import { LiveScreen } from "./screens/Live";
import { Progress } from "./screens/Progress";
import { SettingsScreen } from "./screens/Settings";
import { Shared } from "./screens/Shared";
import { Today } from "./screens/Today";
import { WorkoutScreen } from "./screens/Workout";
import { ToastProvider, useToast } from "./ui";

export type Route =
  | { name: "today" }
  | { name: "workout"; id: number }
  | { name: "live"; workoutId: number }
  | { name: "history" }
  | { name: "progress" }
  | { name: "guide" }
  | { name: "settings" };

function parse(hash: string): Route {
  const [, a, b] = hash.replace(/^#/, "").split("/");
  if (a === "workout" && b) return { name: "workout", id: Number(b) };
  if (a === "live" && b) return { name: "live", workoutId: Number(b) };
  if (a === "history" || a === "progress" || a === "guide" || a === "settings") return { name: a };
  return { name: "today" };
}

export function go(route: Route) {
  const path =
    route.name === "workout" ? `workout/${route.id}` : route.name === "live" ? `live/${route.workoutId}` : route.name;
  location.hash = `/${path}`;
}

export default function App() {
  const shared = location.pathname.match(/^\/s\/([\w-]+)/);
  if (shared) return <Shared token={shared[1]} />;
  return (
    <ToastProvider>
      <Authed />
    </ToastProvider>
  );
}

function Authed() {
  const [auth, setAuth] = useState<{ has_passphrase: boolean; signed_in: boolean } | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const check = useCallback(() => {
    api
      .get<{ has_passphrase: boolean; signed_in: boolean }>("/api/auth")
      .then(setAuth)
      .catch((e) => setFailed(e instanceof Error ? e.message : String(e)));
  }, []);
  useEffect(check, [check]);
  if (failed)
    return (
      <div className="auth">
        <div className="card">
          <h1 className="h2">Can't reach the gateway</h1>
          <p className="muted">
            Start it on this laptop with <code className="mono">uv run python -m gateway.server</code>, and check Docker
            (the database) is running. ({failed})
          </p>
          <button className="btn primary" onClick={() => location.reload()}>
            Try again
          </button>
        </div>
      </div>
    );
  if (!auth) return <div className="auth" />;
  if (!auth.signed_in) return <SignIn first={!auth.has_passphrase} onDone={check} />;
  return <Shell />;
}

function SignIn({ first, onDone }: { first: boolean; onDone: () => void }) {
  const [pass, setPass] = useState("");
  const [again, setAgain] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (first && pass !== again) return setError("The two passphrases don't match.");
    setBusy(true);
    setError(null);
    try {
      await api.post(first ? "/api/auth/setup" : "/api/auth/login", { passphrase: pass });
      onDone();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="auth">
      <div className="halo" data-v={1} aria-hidden="true" />
      <form className="card stack" onSubmit={submit}>
        <h1 className="title">Spotter</h1>
        <p className="muted" style={{ margin: 0 }}>
          {first
            ? "Choose a passphrase. Your sessions hold health data (heart rate, muscle signals), so Spotter stays locked to this laptop."
            : "Enter your passphrase to open your training log."}
        </p>
        <label className="field">
          <span className="label">Passphrase</span>
          <input className="input" type="password" autoFocus value={pass} onChange={(e) => setPass(e.target.value)} minLength={first ? 8 : 1} required />
        </label>
        {first && (
          <label className="field">
            <span className="label">Again</span>
            <input className="input" type="password" value={again} onChange={(e) => setAgain(e.target.value)} required />
          </label>
        )}
        {error && <p className="red" style={{ margin: 0 }}>{error}</p>}
        <button className="btn primary" disabled={busy || !pass}>
          {busy ? "Opening…" : first ? "Set passphrase" : "Open Spotter"}
        </button>
      </form>
    </div>
  );
}

const NAV: { route: Route["name"]; label: string; icon: ReactNode }[] = [
  { route: "today", label: "Today", icon: <CalendarDays /> },
  { route: "history", label: "History", icon: <HistoryIcon /> },
  { route: "progress", label: "Progress", icon: <LineChart /> },
  { route: "guide", label: "Fault guide", icon: <BookOpen /> },
  { route: "settings", label: "Settings", icon: <Cog /> },
];

function Shell() {
  const [route, setRoute] = useState<Route>(() => parse(location.hash));
  const [settings, setSettings] = useState<Settings | null>(null);
  const toast = useToast();
  useEffect(() => {
    const on = () => {
      setRoute(parse(location.hash));
      window.scrollTo({ top: 0 });
    };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  useEffect(() => {
    api.get<Settings>("/api/settings").then(setSettings).catch((e) => toast(String(e.message), true));
  }, [toast]);
  useEffect(() => {
    document.documentElement.dataset.theme = settings?.theme ?? "dark";
  }, [settings?.theme]);
  // The live link stays open on every page, so cues keep playing if you look at History mid-set
  const live = useLive(true, settings?.cue_device !== "laptop");
  const running = live.status && !["idle", "ended"].includes(live.status.state);

  const saveSettings = async (patch: Partial<Settings>) => {
    const next = await api.put<Settings>("/api/settings", patch);
    setSettings(next);
  };

  const active = route.name === "workout" || route.name === "live" ? "today" : route.name;
  const nav = (cls: string) =>
    NAV.map((n) => (
      <button key={n.route} className="nav-item" aria-current={active === n.route ? "page" : undefined} onClick={() => go({ name: n.route } as Route)}>
        {n.icon}
        <span>{n.label}</span>
        {cls === "side" && n.route === "today" && running && <span className="live-dot" aria-label="Band session running" />}
      </button>
    ));

  return (
    <div className="shell" onClickCapture={unlockAudio}>
      <aside className="side">
        <div className="wordmark">
          <img src="/icon.svg" alt="" />
          Spotter
        </div>
        {nav("side")}
        <div className="spacer" />
        {running && live.status && (
          <button className="btn small gold" onClick={() => go({ name: "live", workoutId: live.status!.workout_id! })}>
            <Activity /> Back to the set
          </button>
        )}
      </aside>
      <main className="main">
        {route.name === "today" && <Today />}
        {route.name === "workout" && <WorkoutScreen id={route.id} live={live} />}
        {route.name === "live" && <LiveScreen workoutId={route.workoutId} live={live} />}
        {route.name === "history" && <History />}
        {route.name === "progress" && <Progress />}
        {route.name === "guide" && <Guide />}
        {route.name === "settings" && settings && <SettingsScreen settings={settings} save={saveSettings} />}
      </main>
      <nav className="tabbar">{nav("tab")}</nav>
    </div>
  );
}
