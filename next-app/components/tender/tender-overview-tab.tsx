"use client";
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { MetricCard } from "@/components/dashboard/metric-card";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { formatCompactInr } from "@/lib/utils/format";
import { CHART_PRIMARY, categoricalColor } from "@/lib/utils/chart-colors";
import { useTenderOverview } from "@/hooks/use-tender";

// Port of web/src/pages/Tender.tsx's Overview tab.
export function TenderOverviewTab() {
  const { data, isLoading, isError, refetch } = useTenderOverview();

  if (isLoading) {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <CardSkeleton key={i} />
        ))}
      </div>
    );
  }
  if (isError || !data) return <ErrorState description="Could not load the tender overview." onRetry={() => refetch()} />;

  return (
    <div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard label="Total Tenders" value={data.total_tenders.toLocaleString("en-IN")} tone="success" />
        <MetricCard label="Total Value" value={formatCompactInr(data.total_value)} />
        <MetricCard label="PO Received" value={data.po_received.toLocaleString("en-IN")} tone="warning" />
        <MetricCard label="Win Rate" value={`${data.win_rate}%`} tone={data.win_rate > 30 ? "success" : "danger"} />
      </div>

      <div className="mt-6 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>PO Status Breakdown</CardTitle>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={260}>
              <PieChart>
                <Pie data={data.po_status_breakdown} dataKey="count" nameKey="status" innerRadius={50} outerRadius={90}>
                  {data.po_status_breakdown.map((_, i) => (
                    <Cell key={i} fill={categoricalColor(i)} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Top Clients by Value</CardTitle>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={data.top_clients} layout="vertical" margin={{ left: 60 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis type="number" tick={{ fontSize: 11 }} tickFormatter={(v) => formatCompactInr(Number(v))} />
                <YAxis type="category" dataKey="client" tick={{ fontSize: 10 }} width={100} />
                <Tooltip formatter={(v) => formatCompactInr(Number(v ?? 0))} />
                <Bar dataKey="value" fill={CHART_PRIMARY} radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
