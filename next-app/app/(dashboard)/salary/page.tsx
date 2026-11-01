"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { MetricCard } from "@/components/dashboard/metric-card";
import { DataTable } from "@/components/shared/data-table";
import { Badge } from "@/components/ui/badge";
import { Reveal } from "@/components/motion/stagger";
import { ACCOUNTS_ROLES } from "@/lib/domain/roles";
import { useSalary } from "@/hooks/use-accounts";
import { formatInr, formatNumber } from "@/lib/utils/format";

// Port of web/src/pages/Accounts.tsx's SalaryTab — same 4 KPI cards
// (Employees, Monthly/Annual CTC, % of Revenue), plus the real
// salary-component breakdown (base/PF/ESI), department structure, and
// identified-employee list the legacy tab's own API response returns but
// never rendered.
function SalaryContent() {
  usePageHeader("Salary", "Headcount, CTC, and department structure");
  const { data, isLoading, isError, refetch } = useSalary();

  if (isLoading) {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <CardSkeleton key={i} variant="shimmer" />
        ))}
      </div>
    );
  }
  if (isError || !data) return <ErrorState description="Could not load salary data." onRetry={() => refetch()} />;

  const structureRows = Object.entries(data.salary_structure).map(([dept, info]) => ({
    Department: dept,
    Headcount: info.count,
    "Avg. Salary": formatInr(info.avg_salary),
    Subtotal: formatInr(info.count * info.avg_salary),
  }));

  return (
    // UI-match pass (app-wide sweep, batch 10) — same `.ai-workspace`
    // token scope as the other pages. Purely a token-cascade change.
    <div className="ai-workspace space-y-6 rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Reveal index={0}>
          <MetricCard label="Employees" value={data.emp_count} numericValue={data.emp_count} formatValue={formatNumber} />
        </Reveal>
        <Reveal index={1}>
          <MetricCard label="Monthly CTC" value={data.monthly_total_ctc} numericValue={data.monthly_total_ctc} formatValue={formatInr} tone="warning" />
        </Reveal>
        <Reveal index={2}>
          <MetricCard label="Annual CTC" value={data.total_annual_ctc} numericValue={data.total_annual_ctc} formatValue={formatInr} />
        </Reveal>
        <Reveal index={3}>
          <MetricCard label="% of Revenue" value={`${data.salary_pct_revenue.toFixed(1)}%`} tone="success" />
        </Reveal>
      </div>

      <Reveal index={4}>
        <Card>
          <CardHeader>
            <CardTitle>CTC Breakdown</CardTitle>
            <CardDescription>Monthly components rolling up to the total CTC above.</CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-3 gap-4">
            <div>
              <p className="text-xs text-muted-foreground">Base Salary</p>
              <p className="tabular-nums text-sm font-semibold text-foreground">{formatInr(data.monthly_salary)}</p>
            </div>
            <div>
              <p className="text-xs text-muted-foreground">PF (12%)</p>
              <p className="tabular-nums text-sm font-semibold text-foreground">{formatInr(data.monthly_pf)}</p>
            </div>
            <div>
              <p className="text-xs text-muted-foreground">ESI (3.25%)</p>
              <p className="tabular-nums text-sm font-semibold text-foreground">{formatInr(data.monthly_esi)}</p>
            </div>
          </CardContent>
        </Card>
      </Reveal>

      <Reveal index={5}>
        {/* Master task Part 2/4 convention — a big data-table card gets
            shadow-only hover, not the default translate+shadow "lift"
            (which reads oddly on a dense table). */}
        <Card hoverLift="shadow">
          <CardHeader>
            <CardTitle>Department Structure</CardTitle>
          </CardHeader>
          <CardContent>
            <DataTable rows={structureRows} emptyLabel="No department structure available." />
          </CardContent>
        </Card>
      </Reveal>

      {data.employees_identified.length > 0 && (
        <Reveal index={6}>
          <Card>
            <CardHeader>
              <CardTitle>Employees Identified from Billing Records</CardTitle>
              <CardDescription>Names found in the billing register&apos;s assigned-to field — not an HR roster.</CardDescription>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-2">
              {data.employees_identified.map((name) => (
                <Badge key={name} variant="neutral">
                  {name}
                </Badge>
              ))}
            </CardContent>
          </Card>
        </Reveal>
      )}
    </div>
  );
}

export default function SalaryPage() {
  return (
    <RequireRole allow={ACCOUNTS_ROLES}>
      <SalaryContent />
    </RequireRole>
  );
}
