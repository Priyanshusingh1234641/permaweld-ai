"use client";
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { MetricCard } from "@/components/dashboard/metric-card";
import { NoDataWarning } from "./no-data-warning";
import { useTallyOutstanding } from "@/hooks/use-tally";
import { formatCompactInr, formatNumber } from "@/lib/utils/format";
import { categoricalColor } from "@/lib/utils/chart-colors";

// Port of web/src/pages/Tally.tsx's OutstandingTab. This is Tally's OWN
// outstanding figure, computed from a separate Tally export
// (tally_outstanding.xlsx) — a distinct real source from the
// authoritative Accounts "Outstanding" page (smart_accounts.py, ₹17.5M,
// data/desk3_accounts/outstanding_data.xlsx). The two can legitimately
// differ (different export, possibly different period/scope); this page
// never merges or compares them — each is labeled by its own real source.
export function TallyOutstandingTab() {
  const { data, isLoading, isError, refetch } = useTallyOutstanding();

  if (isLoading) return <SectionSkeleton rows={4} />;
  if (isError || !data) return <ErrorState description="Could not load Tally outstanding data." onRetry={() => refetch()} />;
  if (data.total_bills === 0) return <NoDataWarning hint="Export tally_outstanding.xlsx from Tally → Bills Receivable." />;

  return (
    <div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
        <MetricCard label="Outstanding (Tally)" value={formatCompactInr(data.total_outstanding)} tone="warning" />
        <MetricCard label="Bills" value={formatNumber(data.total_bills)} />
        <MetricCard label="Overdue" value={data.overdue_count} tone="warning" />
        <MetricCard label="Critical >45d" value={data.critical_count} tone="danger" />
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
                <Pie data={data.ageing} dataKey="count" nameKey="bucket" innerRadius={50} outerRadius={90}>
                  {data.ageing.map((_, i) => (
                    <Cell key={i} fill={categoricalColor(i)} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
