"use client";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { MetricCard } from "@/components/dashboard/metric-card";
import { SourceBadge } from "@/components/ui/badge";
import { Reveal } from "@/components/motion/stagger";
import { useRevenueForecast } from "@/hooks/use-forecasting";
import { formatCompactInr } from "@/lib/utils/format";

// Port of web/src/pages/Forecasting.tsx's RevenueTab —
// GET /api/forecasting/revenue. STALE + ESTIMATED: confirmed live this
// session that data/permaweld.db's `sales` table (the source this
// endpoint reads) contains only FY2022-23 rows — the "next month
// forecast" is a 3-month moving average projected off 2022-23 monthly
// figures, not current data. This is a genuine, disclosed data-freshness
// gap in the underlying source, not a bug this migration can fix (it
// would require re-populating the SQLite table from a live feed).
export function RevenueTab() {
  const { data, isLoading, isError, refetch } = useRevenueForecast();

  if (isLoading) return <SectionSkeleton rows={4} variant="shimmer" />;
  if (isError || !data) return <ErrorState description="Could not load the revenue forecast." onRetry={() => refetch()} />;

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <SourceBadge kind="STALE" />
        <SourceBadge kind="ESTIMATED" />
        <p className="text-xs text-muted-foreground">
          Source: data/permaweld.db&apos;s `sales` table — confirmed this session to contain only FY2022-23 data, not
          current sales. The forecast below is a 3-month moving-average projection computed from that old data, not a
          live prediction.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Reveal index={0}>
          <MetricCard label="Next Month Forecast" value={formatCompactInr(data.forecast)} numericValue={data.forecast} formatValue={formatCompactInr} tone="success" />
        </Reveal>
        <Reveal index={1}>
          <MetricCard label="Confidence" value={data.confidence} tone={data.confidence === "Low" ? "warning" : "neutral"} />
        </Reveal>
        <Reveal index={2}>
          <MetricCard label="Trend" value={data.trend} />
        </Reveal>
      </div>
      {data.confidence === "Low" && (
        <p className="mt-3 text-sm text-muted-foreground">
          Need at least 3 months of data in permaweld.db for a reliable forecast — currently limited.
        </p>
      )}
      {data.monthly_data && data.monthly_data.length > 0 && (
        <Reveal index={3}>
          <Card className="mt-6">
            <CardHeader>
              <CardTitle>Monthly Revenue (source data)</CardTitle>
            </CardHeader>
            <CardContent>
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={data.monthly_data}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => formatCompactInr(Number(v))} />
                  <Tooltip formatter={(v) => formatCompactInr(Number(v ?? 0))} />
                  <Bar dataKey="revenue" fill="var(--accent)" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>
        </Reveal>
      )}
    </div>
  );
}
