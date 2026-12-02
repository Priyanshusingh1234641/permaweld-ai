"use client";
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { MetricCard } from "@/components/dashboard/metric-card";
import { NoDataWarning } from "./no-data-warning";
import { useTallyOutstanding } from "@/hooks/use-tally";
import { formatCompactInr, formatNumber } from "@/lib/utils/format";
import { categoricalColor } from "@/lib/utils/chart-colors";

// Port of web/src/pages/Tally.tsx's OutstandingTab. Batch 2 (2026-12-02)
// — now the real, Tally-synced per-customer rollup (agent_core.
// tally_history.outstanding_rollup), not the old tally_outstanding.xlsx
// export. A distinct real source/scope from the Accounts "Outstanding"
// page (smart_accounts.py) — the two can legitimately differ; this page
// never merges or compares them, each is labeled by its own real source.
export function TallyOutstandingTab() {
  const { data, isLoading, isError, refetch } = useTallyOutstanding();

  if (isLoading) return <SectionSkeleton rows={4} />;
  if (isError || !data) return <ErrorState description="Could not load Tally outstanding data." onRetry={() => refetch()} />;
  if (!data.total_clients) return <NoDataWarning hint="Waiting for the real Tally outstanding sync to run." />;

  return (
    <div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
        <MetricCard label="Outstanding (Tally)" value={data.total_outstanding != null ? formatCompactInr(data.total_outstanding) : null} tone="warning" />
        <MetricCard label="Clients" value={data.total_clients != null ? formatNumber(data.total_clients) : null} />
        <MetricCard label="High Risk (180-360d)" value={data.high_risk_count} tone="warning" />
        <MetricCard label="Critical >360d" value={data.critical_count} tone="danger" />
      </div>
      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Top Outstanding Parties</CardTitle>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={data.top_outstanding} layout="vertical" margin={{ left: 80 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis type="number" tick={{ fontSize: 11 }} tickFormatter={(v) => formatCompactInr(Number(v))} />
                <YAxis type="category" dataKey="client" tick={{ fontSize: 9 }} width={120} />
                <Tooltip formatter={(v) => formatCompactInr(Number(v ?? 0))} />
                <Bar dataKey="amount" fill="var(--danger)" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Ageing Analysis</CardTitle>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={260}>
              <PieChart>
                <Pie data={data.ageing} dataKey="amount" nameKey="bucket" innerRadius={50} outerRadius={90}>
                  {data.ageing.map((_, i) => (
                    <Cell key={i} fill={categoricalColor(i)} />
                  ))}
                </Pie>
                <Tooltip formatter={(v) => formatCompactInr(Number(v ?? 0))} />
              </PieChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
