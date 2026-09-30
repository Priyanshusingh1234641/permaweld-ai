"use client";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { LineChart as LineChartIcon } from "lucide-react";
import type { DailySnapshot } from "@/types/daily-snapshot";
import { formatCompactInr, formatLongDate } from "@/lib/utils/format";
import { EmptyState } from "@/components/shared/state-views";

// Smart Features Phase 2. Every point plotted here comes from a real,
// already-persisted DailySnapshot with outstanding.data_quality === "real"
// — a snapshot whose outstanding figure was itself unavailable is simply
// excluded from the line, never interpolated or assumed. If fewer than 2
// real points remain, no chart is drawn at all (a "trend" of one point is
// not a trend).
export function OutstandingHistoryChart({ snapshots }: { snapshots: DailySnapshot[] }) {
  const points = snapshots
    .filter((s) => s.outstanding.data_quality === "real" && typeof s.outstanding.total_outstanding === "number")
    .map((s) => ({ date: s.snapshot_date, outstanding: s.outstanding.total_outstanding as number }));

  if (points.length < 2) {
    return (
      <EmptyState
        icon={LineChartIcon}
        title="Not enough history yet"
        description="Historical trend will become available after more daily snapshots."
      />
    );
  }

  return (
    <ResponsiveContainer width="100%" height={220}>
      <LineChart data={points} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
        <XAxis
          dataKey="date"
          tickFormatter={(v) => formatLongDate(v)}
          tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
          axisLine={{ stroke: "var(--border)" }}
          tickLine={false}
        />
        <YAxis
          tickFormatter={(v) => formatCompactInr(v)}
          tick={{ fontSize: 12, fill: "var(--muted-foreground)" }}
          axisLine={false}
          tickLine={false}
          width={64}
        />
        <Tooltip
          labelFormatter={(v) => formatLongDate(String(v))}
          formatter={(value) => [formatCompactInr(Number(value)), "Outstanding"]}
          contentStyle={{
            background: "var(--primary)",
            border: "none",
            borderRadius: 8,
            color: "var(--primary-foreground)",
            fontSize: 12,
          }}
        />
        <Line type="monotone" dataKey="outstanding" stroke="var(--accent)" strokeWidth={2} dot={{ r: 3 }} />
      </LineChart>
    </ResponsiveContainer>
  );
}
