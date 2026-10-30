"use client";
import { Area, AreaChart, ResponsiveContainer } from "recharts";

// UI-match pass — the reference's small white trend line on the dark
// "Activity · Live" card. No axes/grid/tooltip by design (a sparkline, not
// a full chart) — callers pass real daily figures, already in chronological
// order; this component never generates or interpolates data of its own.
export function MiniSparkline({ data, color = "#ffffff" }: { data: number[]; color?: string }) {
  if (data.length < 2) return null;
  const points = data.map((value, i) => ({ i, value }));

  return (
    <ResponsiveContainer width="100%" height={40}>
      <AreaChart data={points} margin={{ top: 4, right: 0, left: 0, bottom: 0 }}>
        <defs>
          <linearGradient id="sparkline-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={color} stopOpacity={0.35} />
            <stop offset="100%" stopColor={color} stopOpacity={0} />
          </linearGradient>
        </defs>
        <Area type="monotone" dataKey="value" stroke={color} strokeWidth={2} fill="url(#sparkline-fill)" dot={false} isAnimationActive={false} />
      </AreaChart>
    </ResponsiveContainer>
  );
}
