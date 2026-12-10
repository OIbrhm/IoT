// The live band session: one WebSocket to the gateway, turned into React state.
import { useEffect, useRef, useState } from "react";
import type { Action, Baseline, Fault, Rep } from "./api";
import { cue as playCue, speak } from "./cues";

export type Fusion = {
  angles: { ok: boolean; faults: string[] };
  tempo: { lifts: number[]; vote: boolean };
  heart: { bpm: number | null; rest: number | null };
  effort: { last: number | null; vote: boolean; available: boolean };
  momentum: { vote: boolean };
  end_set: { fire: boolean; reason: string };
};

export type RestState = {
  waited_s: number;
  bpm: number | null;
  target_bpm: number | null;
  ready: boolean;
  reason: string;
  max_s: number;
};

export type Status = {
  state: "idle" | "connecting" | "calibrating" | "ready" | "in_set" | "resting" | "ended";
  demo: boolean;
  exercise: string;
  weight: number | null;
  set_id: number | null;
  workout_id: number | null;
  heart_bpm: number | null;
  rest_bpm: number | null;
  error: string | null;
  sets_done: number;
  arms?: Record<string, boolean>;
  clock_linked?: boolean;
  calibration?: {
    listening: boolean;
    still: Record<string, boolean>;
    curls: Record<string, number>;
    together: number;
    done: boolean;
  };
  angles?: Record<string, { flexion: number; upper: number }>;
  rep_state?: Record<string, string>;
  set_reps?: Record<string, number>;
  baselines?: Record<string, Baseline>;
  fusion?: Fusion;
  rest?: RestState;
};

export type FeedItem = {
  key: string;
  right: Rep | null;
  left: Rep | null;
  faults: Fault[];
  main: Fault | null;
  effort: number | null;
};

export type SetSummary = {
  set_id: number;
  reps: number;
  faulty: number;
  fatigue: { fatigued: boolean; reason: string; heart_bpm: number | null; slowing: number | null };
  load_change: number;
  load_reason: string;
  estimated_rpe: number | null;
  rpe_reason: string;
  actions: Action[];
};

export type Banner = { kind: "fault" | "info" | "action"; text: string; detail?: string; at: number };

export function useLive(enabled: boolean, playSounds: boolean) {
  const [status, setStatus] = useState<Status | null>(null);
  const [feed, setFeed] = useState<FeedItem[]>([]);
  const [actions, setActions] = useState<Action[]>([]);
  const [sets, setSets] = useState<SetSummary[]>([]);
  const [banner, setBanner] = useState<Banner | null>(null);
  const [said, setSaid] = useState<string>("");
  const [connected, setConnected] = useState(false);
  const [ended, setEnded] = useState<{ saved: string | null } | null>(null);
  const sound = useRef(playSounds);
  sound.current = playSounds;

  useEffect(() => {
    if (!enabled) return;
    let ws: WebSocket | null = null;
    let closed = false;
    let retry: number | undefined;

    const open = () => {
      const proto = location.protocol === "https:" ? "wss" : "ws";
      ws = new WebSocket(`${proto}://${location.host}/ws/live`);
      ws.onopen = () => setConnected(true);
      ws.onclose = () => {
        setConnected(false);
        if (!closed) retry = window.setTimeout(open, 1500);
      };
      ws.onmessage = (e) => {
        const m = JSON.parse(e.data);
        switch (m.type) {
          case "status":
            setStatus(m as Status);
            break;
          case "say":
            setSaid(m.text);
            if (sound.current) speak(m.text);
            break;
          case "cue":
            setBanner({ kind: "fault", text: m.words, detail: m.side, at: Date.now() });
            if (sound.current) playCue(m.fault, m.arm, m.words);
            break;
          case "verdict":
            setFeed((f) =>
              [
                {
                  key: `${m.right?.number ?? "-"}-${m.left?.number ?? "-"}-${Date.now()}`,
                  right: m.right,
                  left: m.left,
                  faults: m.faults,
                  main: m.main,
                  effort: m.effort ?? null,
                },
                ...f,
              ].slice(0, 60),
            );
            break;
          case "action":
            setActions((a) => [m as Action, ...a].slice(0, 30));
            if (m.kind === "end_set") setBanner({ kind: "action", text: "Last rep. Rack it.", detail: m.reason, at: Date.now() });
            if (m.kind === "rest_ready") setBanner({ kind: "info", text: "Rested. Go when ready.", detail: m.reason, at: Date.now() });
            break;
          case "set_end":
            setSets((s) => [...s, m as SetSummary]);
            setFeed([]);
            break;
          case "ended":
            setEnded({ saved: m.saved });
            break;
          case "error":
            setBanner({ kind: "info", text: m.text, at: Date.now() });
            break;
        }
      };
    };
    open();
    return () => {
      closed = true;
      window.clearTimeout(retry);
      ws?.close();
    };
  }, [enabled]);

  // Banners fade after a few seconds
  useEffect(() => {
    if (!banner) return;
    const id = window.setTimeout(() => setBanner(null), banner.kind === "fault" ? 3200 : 6000);
    return () => window.clearTimeout(id);
  }, [banner]);

  const reset = () => {
    setFeed([]);
    setActions([]);
    setSets([]);
    setEnded(null);
    setBanner(null);
    setSaid("");
  };

  return { status, feed, actions, sets, banner, said, connected, ended, reset };
}
