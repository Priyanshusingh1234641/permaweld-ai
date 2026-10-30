"use client";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { MetricCard } from "@/components/dashboard/metric-card";
import { HeadlineMetric } from "@/components/accounts/headline-metric";
import { ACCOUNTS_ROLES } from "@/lib/domain/roles";
import { useGst } from "@/hooks/use-accounts";
import { sortedMonthEntries } from "@/lib/domain/accounts";
import { formatCompactInr } from "@/lib/utils/format";

// Port of web/src/pages/Accounts.tsx's GSTTab — same 6 KPI cards
// (Karnataka/Other-State revenue, Total GST, CGST/SGST/IGST), plus the
// real total revenue/effective-rate and monthly GST trend the legacy
// tab's own API response returns but never rendered. Same Karnataka →
// CGST+SGST vs. outside-Karnataka → IGST split used everywhere else in
// this app (GstBreakdown), computed once, server-side, in
// calculate_gst_analysis() — never re-derived here.
function GstContent() {
  usePageHeader("GST", "Karnataka vs. other-state revenue and tax split");
  const { data, isLoading, isError, refetch } = useGst();

  if (isLoading) {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {Array.from({ length: 6 }).map((_, i) => (
          <CardSkeleton key={i} />
        ))}
      </div>
    );
  }
  if (isError || !data) return <ErrorState description="Could not load GST data." onRetry={() => refetch()} />;

  const monthly = sortedMonthEntries(data.monthly_gst);

  return (
    // UI-match pass (app-wide sweep, batch 10) — same `.ai-workspace`
    // token scope. Monthly GST bar fill switched from CHART_PRIMARY to
    // var(--accent), same fix as earlier batches.
    <div className="ai-workspace space-y-6 rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <HeadlineMetric
        label="Total GST Liability"
        value={formatCompactInr(data.total_gst)}
        caption={`${data.effective_rate.toFixed(1)}% effective rate on ${formatCompactInr(data.total_revenue)} total revenue`}
      />

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <MetricCard label="Karnataka Revenue" value={formatCompactInr(data.karnataka_rev)} tone="success" />
        <MetricCard label="Other State Revenue" value={formatCompactInr(data.other_state_rev)} />
        <MetricCard label="Total GST" value={formatCompactInr(data.total_gst)} tone="warning" />
        <MetricCard label="CGST" value={formatCompactInr(data.cgst)} tone="success" />
        <MetricCard label="SGST" value={formatCompactInr(data.sgst)} tone="success" />
        <MetricCard label="IGST" value={formatCompactInr(data.igst)} />
      </div>

      {monthly.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Monthly GST</CardTitle>
            <CardDescription>Real per-month GST totals from the same GST response, charted for trend visibility.</CardDescription>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={monthly}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => formatCompactInr(Number(v))} />
                <Tooltip formatter={(v) => formatCompactInr(Number(v ?? 0))} />
                <Bar dataKey="value" fill="var(--accent)" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

export default function GstPage() {
  return (
    <RequireRole allow={ACCOUNTS_ROLES}>
      <GstContent />
    </RequireRole>
  );
}
