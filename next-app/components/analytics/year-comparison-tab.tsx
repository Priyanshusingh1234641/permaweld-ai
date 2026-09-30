"use client";
import * as React from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis, Legend } from "recharts";
import { nativeSelectClass } from "@/components/shared/form-field";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { MetricCard } from "@/components/dashboard/metric-card";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { useYearComparison } from "@/hooks/use-analytics";
import { formatCompactInr, formatNumber } from "@/lib/utils/format";
import { CHART_GRID, CHART_PRIMARY } from "@/lib/utils/chart-colors";

// Port of web/src/pages/Analytics.tsx's YearComparisonTab.
export function YearComparisonTab({ years }: { years: string[] }) {
  const [year1Override, setYear1Override] = React.useState<string | null>(null);
  const [year2Override, setYear2Override] = React.useState<string | null>(null);
  const year1 = year1Override ?? (years.length >= 2 ? years[years.length - 2] : years[0]);
  const year2 = year2Override ?? years[years.length - 1];

  const { data, isLoading, isError, refetch } = useYearComparison(year1, year2);

  return (
    <div>
      <div className="mb-4 flex items-center gap-3">
        <select className={`${nativeSelectClass} w-fit`} value={year1} onChange={(e) => setYear1Override(e.target.value)}>
          {years.map((y) => (
            <option key={y} value={y}>
              {y}
            </option>
          ))}
        </select>
        <span className="text-sm text-muted-foreground">vs</span>
        <select className={`${nativeSelectClass} w-fit`} value={year2} onChange={(e) => setYear2Override(e.target.value)}>
          {years.map((y) => (
            <option key={y} value={y}>
              {y}
            </option>
          ))}
        </select>
      </div>

      {isLoading && <SectionSkeleton rows={4} />}
      {isError && <ErrorState description="Could not load year comparison." onRetry={() => refetch()} />}
      {data?.error && <p className="text-sm text-muted-foreground">{data.error}</p>}
      {data && !data.error && (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <MetricCard
              label="Revenue"
              value={formatCompactInr(data.revenue2)}
              delta={`${data.revenue_growth_pct >= 0 ? "+" : ""}${data.revenue_growth_pct}% vs ${year1}`}
              deltaDirection={data.revenue_growth_pct >= 0 ? "up" : "down"}
              tone="success"
            />
            <MetricCard
              label="Clients"
              value={formatNumber(data.clients2)}
              delta={`${data.client_growth_pct >= 0 ? "+" : ""}${data.client_growth_pct}% vs ${year1}`}
              deltaDirection={data.client_growth_pct >= 0 ? "up" : "down"}
            />
            <MetricCard label="New / Lost / Retained" value={`${data.new_clients} / ${data.lost_clients} / ${data.retained_clients}`} tone="warning" />
          </div>
          <Card className="mt-6">
            <CardHeader>
              <CardTitle>Monthly Revenue Comparison</CardTitle>
            </CardHeader>
            <CardContent>
              <ResponsiveContainer width="100%" height={280}>
                <BarChart data={data.monthly_comparison}>
                  <CartesianGrid strokeDasharray="3 3" stroke={CHART_GRID} />
                  <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => formatCompactInr(Number(v))} />
                  <Tooltip formatter={(v) => formatCompactInr(Number(v ?? 0))} />
                  <Legend />
                  <Bar dataKey="year1" name={year1} fill="var(--muted-foreground)" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="year2" name={year2} fill={CHART_PRIMARY} radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
