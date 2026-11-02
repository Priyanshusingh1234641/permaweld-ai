"use client";

// MASTER TASK v2, Part B — reference: reference/tally-ai-dashboard.html's
// .bars (Sales tile). A small bar sparkline from REAL values only — never
// fabricated: the caller passes real numbers (real snapshot history, a
// real distribution, etc.) or doesn't render this at all when it doesn't
// have at least 2 real points — see dashboard/page.tsx's own callers for
// the "if history exists" gating. Deliberately NOT named MiniSparkline —
// that name is already components/dashboard/mini-sparkline.tsx's own
// recharts area-chart component (UI-match pass, Command Deck); this is a
// separate, lighter bar variant, not a replacement for it.
export function MiniBars({ values, className }: { values: number[]; className?: string }) {
  if (values.length < 2) return null;
  const max = Math.max(...values, 0);
  const min = Math.min(...values, 0);
  const range = max - min || 1;
  return (
    <div className={className ?? "flex h-9 items-end gap-[3px]"} aria-hidden="true">
      {values.map((v, i) => {
        const pct = Math.max(6, ((v - min) / range) * 100);
        const isLast = i === values.length - 1;
        return <i key={i} style={{ height: `${pct}%` }} className={`w-[5px] rounded-sm bg-current ${isLast ? "opacity-100" : "opacity-40"}`} />;
      })}
    </div>
  );
}

// reference: the Collection-rate-style small ring. A real, single-value
// progress indicator (not a time series) — legitimate for a percentage
// that has no inherent per-period history.
export function MiniRing({ pct, size = 36, trackColor = "var(--border)", fillColor = "currentColor" }: { pct: number; size?: number; trackColor?: string; fillColor?: string }) {
  const clamped = Math.min(100, Math.max(0, pct));
  const r = (size - 6) / 2;
  const c = 2 * Math.PI * r;
  const offset = c * (1 - clamped / 100);
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-hidden="true">
      <circle cx={size / 2} cy={size / 2} r={r} stroke={trackColor} strokeWidth={5} fill="none" />
      <circle
        cx={size / 2}
        cy={size / 2}
        r={r}
        stroke={fillColor}
        strokeWidth={5}
        fill="none"
        strokeLinecap="round"
        strokeDasharray={c}
        strokeDashoffset={offset}
        transform={`rotate(-90 ${size / 2} ${size / 2})`}
      />
    </svg>
  );
}
