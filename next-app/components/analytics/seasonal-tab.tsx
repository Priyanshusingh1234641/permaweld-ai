"use client";
import * as React from "react";
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { nativeSelectClass } from "@/components/shared/form-field";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { MetricCard } from "@/components/dashboard/metric-card";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { Reveal } from "@/components/motion/stagger";
import { useSeasonal } from "@/hooks/use-analytics";
import { formatCompactInr } from "@/lib/utils/format";
import { categoricalColor } from "@/lib/utils/chart-colors";

// Port of web/src/pages/Analytics.tsx's SeasonalTab.
export function SeasonalTab({ years }: { years: string[] }) {
  const [yearOverride, setYearOverride] = React.useState<string | null>(null);
  const year = yearOverride ?? years[years.length - 1];
  const { data, isLoading, isError, refetch } = useSeasonal(year);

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
      {isError && <ErrorState description="Could not load seasonal data." onRetry={() => refetch()} />}
      {data && (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Reveal index={0}>
              <MetricCard label="Peak Month" value={data.peak_month ? `${data.peak_month.month} (${formatCompactInr(data.peak_month.revenue)})` : "—"} tone="success" />
            </Reveal>
            <Reveal index={1}>
              <MetricCard label="Low Month" value={data.low_month ? `${data.low_month.month} (${formatCompactInr(data.low_month.revenue)})` : "—"} tone="warning" />
            </Reveal>
          </div>
          <div className="mt-6 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Reveal index={2}>
              <Card>
                <CardHeader>
                  <CardTitle>Monthly Revenue Pattern</CardTitle>
                </CardHeader>
                <CardContent>
                  <ResponsiveContainer width="100%" height={280}>
                    <BarChart data={data.months}>
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                      <XAxis dataKey="month" tick={{ fontSize: 9 }} angle={-35} textAnchor="end" height={60} />
                      <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => formatCompactInr(Number(v))} />
                      <Tooltip formatter={(v) => formatCompactInr(Number(v ?? 0))} />
                      <Bar dataKey="total_revenue" fill="var(--accent)" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </CardContent>
              </Card>
            </Reveal>
            <Reveal index={3}>
              <Card>
                <CardHeader>
                  <CardTitle>Revenue by Quarter</CardTitle>
                </CardHeader>
                <CardContent>
                  <ResponsiveContainer width="100%" height={280}>
                    <PieChart>
                      <Pie data={data.quarters} dataKey="revenue" nameKey="quarter" innerRadius={50} outerRadius={90}>
                        {data.quarters.map((_, i) => (
                          <Cell key={i} fill={categoricalColor(i)} />
                        ))}
                      </Pie>
                      <Tooltip formatter={(v) => formatCompactInr(Number(v ?? 0))} />
                    </PieChart>
                  </ResponsiveContainer>
                </CardContent>
              </Card>
            </Reveal>
          </div>
        </>
      )}
    </div>
  );
}
