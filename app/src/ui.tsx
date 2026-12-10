import { ArrowLeft } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { faultName } from "./api";

export function Page({
  title,
  halo,
  back,
  right,
  children,
}: {
  title: ReactNode;
  halo?: 1 | 2 | 3 | 4 | 5;
  back?: () => void;
  right?: ReactNode;
  children: ReactNode;
}) {
  return (
    <>
      {halo && <div className="halo" data-v={halo} aria-hidden="true" />}
      <div className="page">
        <header className={`head${halo ? "" : " flat"}`}>
          <div>
            {back && (
              <button className="back" onClick={back} aria-label="Back">
                <ArrowLeft size={16} />
              </button>
            )}
            <h1 className="title">{title}</h1>
          </div>
          {right && <div className="row wrap">{right}</div>}
        </header>
        {children}
      </div>
    </>
  );
}

export function WeekStrip({ week }: { week: { day: string; state: string }[] }) {
  return (
    <div className="week" role="list" aria-label="This week">
      {week.map((d) => {
        const date = new Date(d.day + "T12:00:00");
        const words = { done: "trained", "today-done": "today, trained", today: "today", missed: "missed", future: "" }[d.state];
        return (
          <div className="day" data-s={d.state} key={d.day} role="listitem" aria-label={`${date.toLocaleDateString("en-GB", { weekday: "long" })} ${words}`}>
            <span className="label">{date.toLocaleDateString("en-GB", { weekday: "narrow" })}</span>
            <span className="sq" />
          </div>
        );
      })}
    </div>
  );
}

export function ArmTag({ arm }: { arm: number }) {
  return (
    <span className={`arm-tag ${arm === 0 ? "r" : "l"}`} title={arm === 0 ? "Right arm" : "Left arm"}>
      {arm === 0 ? "R" : "L"}
    </span>
  );
}

export function FaultChip({ label, onClick, pressed }: { label: string | null; onClick?: () => void; pressed?: boolean }) {
  const clean = !label || label === "normal";
  const cls = `chip ${clean ? "ok" : "bad"}`;
  if (onClick)
    return (
      <button className={cls} onClick={onClick} aria-pressed={pressed}>
        {faultName(label)}
      </button>
    );
  return <span className={cls}>{faultName(label)}</span>;
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <h2 className="h2">{title}</h2>
      {children}
    </div>
  );
}

type Toast = { text: string; bad?: boolean } | null;
const ToastCtx = createContext<(text: string, bad?: boolean) => void>(() => {});

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<Toast>(null);
  const show = useCallback((text: string, bad?: boolean) => {
    setToast({ text, bad });
    window.setTimeout(() => setToast(null), 4200);
  }, []);
  return (
    <ToastCtx.Provider value={show}>
      {children}
      {toast && (
        <div className={`toast${toast.bad ? " bad" : ""}`} role="status">
          {toast.text}
        </div>
      )}
    </ToastCtx.Provider>
  );
}

export const useToast = () => useContext(ToastCtx);

/** A small line chart: one or more series over the same x positions. */
export function LineChart({
  series,
  labels,
  height = 180,
  yFmt = (v: number) => String(Math.round(v)),
  yMin,
}: {
  series: { name: string; color: string; values: (number | null)[] }[];
  labels: string[];
  height?: number;
  yFmt?: (v: number) => string;
  yMin?: number;
}) {
  // Draw at the real width so the axis text stays the same size on every card.
  const box = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(640);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setW(Math.max(240, Math.round(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const pad = { l: 52, r: 16, t: 12, b: 26 };
  const all = series.flatMap((s) => s.values.filter((v): v is number => v !== null));
  if (all.length === 0) return <p className="muted">Not enough data yet.</p>;
  let lo = yMin ?? Math.min(...all);
  let hi = Math.max(...all);
  if (hi === lo) {
    hi += 1;
    lo -= yMin === undefined ? 1 : 0;
  }
  const n = Math.max(labels.length, 2);
  const x = (i: number) => pad.l + (i * (w - pad.l - pad.r)) / (n - 1);
  const y = (v: number) => pad.t + (1 - (v - lo) / (hi - lo)) * (height - pad.t - pad.b);
  const ticks = [lo, (lo + hi) / 2, hi];
  return (
    <div ref={box}>
    <svg className="chart" width={w} height={height} viewBox={`0 0 ${w} ${height}`} role="img" aria-label={series.map((s) => s.name).join(", ")}>
      {ticks.map((t) => (
        <g key={t}>
          <line x1={pad.l} x2={w - pad.r} y1={y(t)} y2={y(t)} stroke="var(--line)" />
          <text x={pad.l - 8} y={y(t) + 3} textAnchor="end">
            {yFmt(t)}
          </text>
        </g>
      ))}
      {labels.map((l, i) =>
        labels.length <= 12 || i % Math.ceil(labels.length / 12) === 0 ? (
          <text key={i} x={x(i)} y={height - 6} textAnchor={i === 0 ? "start" : i === labels.length - 1 ? "end" : "middle"}>
            {l}
          </text>
        ) : null,
      )}
      {series.map((s) => {
        const pts = s.values.map((v, i) => (v === null ? null : [x(i), y(v)] as const)).filter(Boolean) as [number, number][];
        return (
          <g key={s.name}>
            <polyline points={pts.map((p) => p.join(",")).join(" ")} fill="none" stroke={s.color} strokeWidth={2} strokeLinejoin="round" />
            {pts.map((p, i) => (
              <circle key={i} cx={p[0]} cy={p[1]} r={3.2} fill="var(--card)" stroke={s.color} strokeWidth={2} />
            ))}
          </g>
        );
      })}
    </svg>
    </div>
  );
}
