// Talks to the gateway's FastAPI server (gateway/server.py).

export type Fault = { name: string; arm: number; label: string };

export type Rep = {
  id?: number;
  arm: number;
  number: number;
  start_s: number;
  end_s: number;
  top_deg: number;
  hand_rise_deg: number;
  lift_s: number;
  lower_s: number;
  upper_forward_deg: number;
  calibration?: boolean;
};

export type Verdict = {
  id: number;
  position: number;
  right_rep: number | null;
  left_rep: number | null;
  faults: Fault[];
  main_fault: string | null;
  athlete_label: string | null;
  effort: number | null;
};

export type SetResult = {
  fatigue: {
    heart_bpm?: number | null;
    rest_bpm?: number | null;
    slowing?: number | null;
    slowing_vote?: boolean;
    heart_vote?: boolean;
    fatigued?: boolean;
    reason?: string;
  };
  load_change: number | null;
  load_reason: string | null;
  rpe_reason: string | null;
  rest_s: number | null;
  actions: Action[];
  baseline: Record<string, Baseline> | null;
};

export type Baseline = {
  arm: number;
  hand_rise_deg: number;
  upper_forward_deg: number;
  lift_s: number;
  lower_s: number;
};

export type Action = {
  kind: "end_set" | "rest_ready" | "next_load" | "estimated_rpe" | "fatigue";
  reason: string;
  change_kg?: number;
  rpe?: number;
  votes?: Record<string, boolean>;
  t?: number | null;
};

export type WorkoutSet = {
  id: number;
  workout_id: number;
  exercise: string;
  position: number;
  weight_kg: number | null;
  reps: number | null;
  rpe: number | null;
  note: string;
  spotted: boolean;
  session_id: string | null;
  estimated_rpe: number | null;
  done: boolean;
  reps_detail: Rep[];
  verdicts: Verdict[];
  result: SetResult | null;
};

export type Workout = {
  id: number;
  day: string;
  name: string;
  notes: string;
  is_test: boolean;
  sets: WorkoutSet[];
};

export type WorkoutSummary = {
  id: number;
  day: string;
  name: string;
  is_test: boolean;
  set_count: number;
  spotted_count: number;
  exercises: string[];
  top_curl_kg: number | null;
};

export type Settings = {
  cue_mode: "faults" | "reps" | "none";
  cue_device: "browser" | "laptop";
  rest_bpm: number | null;
  theme: "dark" | "light";
  voice: string;
  band_name: string;
};

export type ProgressRow = {
  id: number;
  day: string;
  name: string;
  is_test: boolean;
  top_kg: number | null;
  checked: number;
  faulty: number;
  hand_rise: number | null;
  lift_s: number | null;
};

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
    credentials: "same-origin",
  });
  if (!res.ok) {
    let message = `${res.status} ${res.statusText}`;
    try {
      const data = await res.json();
      if (typeof data.detail === "string") message = data.detail;
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, message);
  }
  return res.json() as Promise<T>;
}

export const api = {
  get: <T>(path: string) => call<T>("GET", path),
  post: <T>(path: string, body: unknown = {}) => call<T>("POST", path, body),
  patch: <T>(path: string, body: unknown) => call<T>("PATCH", path, body),
  put: <T>(path: string, body: unknown) => call<T>("PUT", path, body),
  del: <T>(path: string) => call<T>("DELETE", path),
};

export const SIDE = ["Right", "Left"] as const;

export const FAULT_TEXT: Record<string, { name: string; short: string }> = {
  normal: { name: "Clean", short: "Clean" },
  drift: { name: "Elbow drift", short: "Drift" },
  swing: { name: "Swing", short: "Swing" },
  partial_rom: { name: "Partial range", short: "Partial" },
  fast_lowering: { name: "Lowered too fast", short: "Fast down" },
  asymmetry: { name: "Arms out of sync", short: "Out of sync" },
  asymmetry_left: { name: "Left arm lagging", short: "Left lags" },
  asymmetry_right: { name: "Right arm lagging", short: "Right lags" },
  fatigue: { name: "Fatigue", short: "Fatigue" },
};

export function faultName(label: string | null | undefined): string {
  if (!label) return "Clean";
  return FAULT_TEXT[label]?.name ?? label;
}

export function verdictLabel(v: Verdict): string {
  return v.athlete_label ?? v.main_fault ?? "normal";
}

export function fmtDay(day: string, opts: Intl.DateTimeFormatOptions = { weekday: "short", day: "numeric", month: "short" }) {
  return new Date(day + "T12:00:00").toLocaleDateString("en-GB", opts);
}

export function kg(v: number | null | undefined) {
  if (v === null || v === undefined) return "–";
  return `${Number.isInteger(v) ? v : v.toFixed(1)} kg`;
}
