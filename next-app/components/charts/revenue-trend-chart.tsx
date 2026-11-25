"use client";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { OverviewData } from "@/types/dashboard";
import { formatCompactInr, formatInr } from "@/lib/utils/format";
import { EmptyState } from "@/components/shared/state-views";
import { BarChart3 } from "lucide-react";

// Dashboard 3D/motion redesign — reference: reference/tally-ai-dashboard.html's
// .bars i (transform:scaleY, transform-origin:bottom, 0.9s cubic-bezier,
// 60ms-per-bar stagger). recharts' OWN built-in bar animation interpolates
// the SVG `height`/`y` attributes directly, not transform/opacity — so a
// custom `shape` renderer is used here instead, applying the exact same
// app/globals.css `.animate-bar-grow` class every other reference-matched
// bar on this dashboard uses, keeping this chart's entrance transform-only
// like the rest of the redesign.
function AnimatedBar(props: { x?: number; y?: number; width?: number; height?: number; index?: number }) {
  const { x = 0, y = 0, width = 0, height = 0, index = 0 } = props;
  return (
    <rect
      x={x}
      y={y}
      width={width}
      height={height}
      rx={6}
      fill="var(--accent)"
      className="animate-bar-grow"
      style={{ transformOrigin: `${x + width / 2}px ${y + height}px`, animationDelay: `${index * 60 + 300}ms` }}
    />
  );
}

export function RevenueTrendChart({ data }: { data: { year: string; overview: OverviewData | null }[] }) {
  const points = data.filter((d): d is { year: string; overview: OverviewData } => d.overview !== null);

  if (points.length < 2) {
    return (
      <EmptyState
        icon={BarChart3}
        title="Not enough history yet"
        description="A trend needs at least two fiscal years of real overview data — only one is currently available."
      />
    );
  }

  const chartData = points.map((p) => ({ year: p.year, revenue: p.overview.total_revenue }));

  return (
    <ResponsiveContainer width="100%" height={260}>
      <BarChart data={chartData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
        <XAxis dataKey="year" tick={{ fontSize: 12, fill: "var(--muted-foreground)" }} axisLine={{ stroke: "var(--border)" }} tickLine={false} />
        <YAxis
          tickFormatter={(v) => formatCompactInr(v)}
          tick={{ fontSize: 12, fill: "var(--muted-foreground)" }}
          axisLine={false}
          tickLine={false}
          width={64}
        />
        {/* Exact en-IN ₹ value on hover (formatInr, full precision) — the
            axis itself stays lakh/crore-compact (formatCompactInr), only
            the tooltip is exact, per the explicit instruction. */}
        <Tooltip
          formatter={(value) => [formatInr(Number(value)), "Revenue"]}
          contentStyle={{
            background: "var(--primary)",
            border: "none",
            borderRadius: 8,
            color: "var(--primary-foreground)",
            fontSize: 12,
          }}
          cursor={{ fill: "var(--surface-muted)" }}
        />
        <Bar dataKey="revenue" maxBarSize={56} shape={AnimatedBar} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  );
}
