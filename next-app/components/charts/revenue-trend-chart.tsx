"use client";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { OverviewData } from "@/types/dashboard";
import { formatCompactInr } from "@/lib/utils/format";
import { EmptyState } from "@/components/shared/state-views";
import { BarChart3 } from "lucide-react";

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
        <Tooltip
          formatter={(value) => [formatCompactInr(Number(value)), "Revenue"]}
          contentStyle={{
            background: "var(--primary)",
            border: "none",
            borderRadius: 8,
            color: "var(--primary-foreground)",
            fontSize: 12,
          }}
          cursor={{ fill: "var(--surface-muted)" }}
        />
        <Bar dataKey="revenue" fill="var(--accent)" radius={[6, 6, 0, 0]} maxBarSize={56} />
      </BarChart>
    </ResponsiveContainer>
  );
}
