"use client";
import * as React from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { nativeSelectClass } from "@/components/shared/form-field";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { MetricCard } from "@/components/dashboard/metric-card";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { Reveal } from "@/components/motion/stagger";
import { useGrowth } from "@/hooks/use-analytics";
import { formatCompactInr } from "@/lib/utils/format";

// Port of web/src/pages/Analytics.tsx's GrowthTab.
export function GrowthTab({ years }: { years: string[] }) {
  const [yearOverride, setYearOverride] = React.useState<string | null>(null);
  const year = yearOverride ?? years[years.length - 1];
  const { data, isLoading, isError, refetch } = useGrowth(year);

  return (
    <div>
      <select className={`${nativeSelectClass} mb-4 w-fit`} value={year} onChange={(e) => setYearOverride(e.target.value)}>
        {years.map((y) => (
          <option key={y} value={y}>
            {y}
          </option>
        ))}
      </select>

      {isLoading && <SectionSkeleton rows={4} variant="shimmer" />}
      {isError && <ErrorState description="Could not load growth data." onRetry={() => refetch()} />}
      {data && (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <Reveal index={0}>
              <MetricCard label="Best Month" value={data.best_month ? `${data.best_month.month} (${formatCompactInr(data.best_month.revenue)})` : "—"} tone="success" />
            </Reveal>
            <Reveal index={1}>
              <MetricCard label="Worst Month" value={data.worst_month ? `${data.worst_month.month} (${formatCompactInr(data.worst_month.revenue)})` : "—"} tone="danger" />
            </Reveal>
            <Reveal index={2}>
              <MetricCard label="Monthly Avg" value={formatCompactInr(data.monthly_avg)} numericValue={data.monthly_avg} formatValue={formatCompactInr} />
            </Reveal>
          </div>
          <Reveal index={3}>
            <Card className="mt-6">
              <CardHeader>
                <CardTitle>Cumulative Revenue</CardTitle>
              </CardHeader>
              <CardContent>
                <ResponsiveContainer width="100%" height={280}>
                  <LineChart data={data.monthly}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis dataKey="month" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => formatCompactInr(Number(v))} />
                    <Tooltip formatter={(v) => formatCompactInr(Number(v ?? 0))} />
                    <Line type="monotone" dataKey="cumulative" stroke="var(--accent)" strokeWidth={2} dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </CardContent>
            </Card>
          </Reveal>
        </>
      )}
    </div>
  );
}
