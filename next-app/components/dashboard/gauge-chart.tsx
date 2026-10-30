"use client";
import { RadialBar, RadialBarChart, PolarAngleAxis } from "recharts";

// UI-match pass — the reference's circular percentage gauge ("69% of
// $21,000"), rebuilt with recharts (already a project dependency) rather
// than a new charting library. Pure presentation: callers pass an
// already-computed, real percentage — this component invents nothing.
export function GaugeChart({
  percent,
  color = "var(--data-accent)",
  trackColor = "var(--data-accent-soft)",
  size = 112,
}: {
  percent: number;
  color?: string;
  trackColor?: string;
  size?: number;
}) {
  const clamped = Math.max(0, Math.min(100, percent));
  const data = [{ value: clamped, fill: color }];

  return (
    <div className="relative" style={{ width: size, height: size }}>
      <RadialBarChart
        width={size}
        height={size}
        cx="50%"
        cy="50%"
        innerRadius="72%"
        outerRadius="100%"
        barSize={size * 0.12}
        data={data}
        startAngle={90}
        endAngle={-270}
      >
        <PolarAngleAxis type="number" domain={[0, 100]} angleAxisId={0} tick={false} />
        <RadialBar dataKey="value" cornerRadius={99} background={{ fill: trackColor }} angleAxisId={0} />
      </RadialBarChart>
      <div className="absolute inset-0 flex items-center justify-center">
        <span className="text-xl font-bold text-foreground">{Math.round(clamped)}%</span>
      </div>
    </div>
  );
}
