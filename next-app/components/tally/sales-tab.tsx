"use client";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { MetricCard } from "@/components/dashboard/metric-card";
import { NoDataWarning } from "./no-data-warning";
import { useTallySales } from "@/hooks/use-tally";
import { formatCompactInr, formatNumber } from "@/lib/utils/format";
import { CHART_PRIMARY, CHART_SECONDARY } from "@/lib/utils/chart-colors";

// Port of web/src/pages/Tally.tsx's SalesTab.
export function TallySalesTab() {
  const { data, isLoading, isError, refetch } = useTallySales();

  if (isLoading) return <SectionSkeleton rows={4} />;
  if (isError || !data) return <ErrorState description="Could not load Tally sales data." onRetry={() => refetch()} />;
  if (data.total_transactions === 0) return <NoDataWarning hint="Export tally_sales.xlsx from Tally → Sales Register." />;

  return (
    <div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <MetricCard label="Revenue" value={formatCompactInr(data.total_revenue)} tone="success" />
        <MetricCard label="Clients" value={formatNumber(data.total_clients)} />
        <MetricCard label="Transactions" value={formatNumber(data.total_transactions)} tone="warning" />
      </div>
      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Top 10 Clients</CardTitle>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={data.top_clients} layout="vertical" margin={{ left: 80 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis type="number" tick={{ fontSize: 11 }} tickFormatter={(v) => formatCompactInr(Number(v))} />
                <YAxis type="category" dataKey="client" tick={{ fontSize: 9 }} width={120} />
                <Tooltip formatter={(v) => formatCompactInr(Number(v ?? 0))} />
                <Bar dataKey="revenue" fill={CHART_SECONDARY} radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Monthly Revenue Trend</CardTitle>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={280}>
              <LineChart data={data.monthly}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="month" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => formatCompactInr(Number(v))} />
                <Tooltip formatter={(v) => formatCompactInr(Number(v ?? 0))} />
                <Line type="monotone" dataKey="revenue" stroke={CHART_PRIMARY} strokeWidth={2} dot={{ r: 3 }} />
              </LineChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
