"use client";
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { formatCompactInr } from "@/lib/utils/format";
import { categoricalColor } from "@/lib/utils/chart-colors";
import { useTenderOverview } from "@/hooks/use-tender";

// Port of web/src/pages/Tender.tsx's Overview tab.
//
// Visual acceptance audit — the Top Clients bar fill here was still the
// hardcoded CHART_PRIMARY hex constant, missed by the Tender page's own
// UI-match batch (batch 2, which predated the CHART_PRIMARY pattern
// being discovered on P&L in batch 4). Found via live screenshot
// comparison — fixed to var(--accent), same pattern as every other
// chart in the app. categoricalColor's PO Status pie palette is
// untouched, same out-of-scope rationale as every other
// multi-category chart.
//
// Master task Part 2 — the 4 MetricCard tiles this component used to
// render up top are gone: the page now has its own CountUp/hoverLift KPI
// row showing the same real figures (app/(dashboard)/tender/page.tsx,
// which fetches via the SAME useTenderOverview() queryKey — no second
// fetch), so keeping a second, plainer copy here was pure visual
// duplication.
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
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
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
                <Bar dataKey="value" fill="var(--accent)" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
