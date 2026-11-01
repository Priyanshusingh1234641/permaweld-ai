"use client";
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { MetricCard } from "@/components/dashboard/metric-card";
import { Reveal } from "@/components/motion/stagger";
import { ACCOUNTS_ROLES } from "@/lib/domain/roles";
import { useCashflow } from "@/hooks/use-accounts";
import { formatCompactInr } from "@/lib/utils/format";
import { categoricalColor } from "@/lib/utils/chart-colors";

// Port of web/src/pages/Accounts.tsx's CashFlowTab — same 2 KPI cards,
// same Payment Status pie + Monthly Billing bar. `total_outstanding` here
// comes from the same calculate_outstanding_analysis() call the dedicated
// Outstanding page uses (fastapi_service/routers/accounts.py's cashflow()
// calls it directly) — the two pages will always agree, by construction,
// not by coincidence.
function CashFlowContent() {
  usePageHeader("Cash Flow", "Revenue, outstanding, and billing trend");
  const { data, isLoading, isError, refetch } = useCashflow();

  if (isLoading) {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        {Array.from({ length: 2 }).map((_, i) => (
          <CardSkeleton key={i} variant="shimmer" />
        ))}
      </div>
    );
  }
  if (isError || !data) return <ErrorState description="Could not load cash flow data." onRetry={() => refetch()} />;

  return (
    // UI-match pass (app-wide sweep, batch 10) — same `.ai-workspace`
    // token scope as the other pages. Monthly Billing bar fill switched
    // from CHART_PRIMARY to var(--accent), same fix as earlier batches.
    //
    // Master task Part 4 — motion rollout: Reveal/stagger, CountUp on the
    // 2 KPI numbers, shimmer skeleton. Card's hoverLift already defaults
    // to "lift" — no per-card change needed.
    <div className="ai-workspace space-y-6 rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Reveal index={0}>
          <MetricCard label="Total Revenue" value={data.total_revenue} numericValue={data.total_revenue} formatValue={formatCompactInr} tone="success" />
        </Reveal>
        <Reveal index={1}>
          <MetricCard label="Outstanding" value={data.total_outstanding} numericValue={data.total_outstanding} formatValue={formatCompactInr} tone="warning" />
        </Reveal>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Reveal index={2}>
          <Card>
            <CardHeader>
              <CardTitle>Payment Status</CardTitle>
            </CardHeader>
            <CardContent>
              {data.payment_status.length === 0 ? (
                <p className="text-sm text-muted-foreground">No payment-status data available.</p>
              ) : (
                <ResponsiveContainer width="100%" height={240}>
                  <PieChart>
                    <Pie data={data.payment_status} dataKey="count" nameKey="status" innerRadius={40} outerRadius={80}>
                      {data.payment_status.map((_, i) => (
                        <Cell key={i} fill={categoricalColor(i)} />
                      ))}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              )}
            </CardContent>
          </Card>
        </Reveal>

        <Reveal index={3}>
          <Card>
            <CardHeader>
              <CardTitle>Monthly Billing</CardTitle>
            </CardHeader>
            <CardContent>
              {data.monthly_billing.length === 0 ? (
                <p className="text-sm text-muted-foreground">No monthly billing data available.</p>
              ) : (
                <ResponsiveContainer width="100%" height={240}>
                  <BarChart data={data.monthly_billing}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis dataKey="month" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 10 }} tickFormatter={(v) => formatCompactInr(Number(v))} />
                    <Tooltip formatter={(v) => formatCompactInr(Number(v ?? 0))} />
                    <Bar dataKey="amount" fill="var(--accent)" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              )}
            </CardContent>
          </Card>
        </Reveal>
      </div>
    </div>
  );
}

export default function CashFlowPage() {
  return (
    <RequireRole allow={ACCOUNTS_ROLES}>
      <CashFlowContent />
    </RequireRole>
  );
}
