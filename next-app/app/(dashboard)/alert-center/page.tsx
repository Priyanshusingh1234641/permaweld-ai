"use client";
import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { usePageHeader } from "@/hooks/use-page-header";
import { useAuthStore } from "@/stores/auth-store";
import { RequireRole } from "@/components/shared/auth-guard";
import { ACCOUNTS_ROLES, STOCK_ROLES, QUOTATION_ROLES } from "@/lib/domain/roles";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { AlertList, type AlertListActions } from "@/components/alerts/alert-list";
import { buildUnifiedAlerts } from "@/lib/domain/alert-center";
import { nativeSelectClass } from "@/components/shared/form-field";
import { getOutstandingIntelligence } from "@/lib/api/outstanding-intelligence";
import { getStockIntelligence } from "@/lib/api/stock-intelligence";
import { getSmartStockReport } from "@/lib/api/smart-stock";
import { getQuotationIntelligenceSummary } from "@/lib/api/quotation";
import { getAutomationStatus } from "@/lib/api/automation";
import { listApprovals } from "@/lib/api/approvals";
import { getDailySummary } from "@/lib/api/daily-intelligence";
import { getDataAccuracyReport } from "@/lib/api/data-accuracy";
import { useAcknowledgeAlertMutation, useAcknowledgements } from "@/hooks/use-alert-acknowledgements";
import type { AlertCategory, AlertSeverity } from "@/types/alerts";

const ALL_SEVERITIES: AlertSeverity[] = ["CRITICAL", "HIGH", "MEDIUM", "LOW"];
const CATEGORY_LABEL: Record<AlertCategory, string> = {
  outstanding: "Outstanding",
  stock: "Stock",
  smart_stock: "Smart Stock",
  quotation: "Quotation",
  automation: "Automation",
  data_quality: "Data Quality",
  sales: "Sales",
  data_accuracy: "Data Accuracy",
};

// Smart Features Phase 7 (base) / Phase 8 Part 4 (filters + acknowledgement) /
// MASTER TASK v3 Part 5 (data_accuracy) — Smart Alert Center. Read-only
// aggregation of SEVEN already-authoritative alert sources (see
// lib/domain/alert-center.ts::buildUnifiedAlerts). Every section is fetched
// through the IDENTICAL query key + query function the section's own
// dedicated page already uses (`outstanding-intelligence`,
// `stock-intelligence`, `quotation-intelligence-summary`,
// `automation-status`, `approvals`, `daily-summary`, `data-accuracy-report`),
// so this page can never diverge from what those pages themselves show. Role
// gating mirrors — never duplicates — the exact backend gate each source
// already enforces: a desk role only ever triggers the fetches its own role
// is authorized for. See SMART_ALERT_CENTER_RULES.md / SALES_ALERT_RULES.md.
export function AlertCenterContent() {
  usePageHeader(
    "Alert Center",
    "Every alert here is read directly from an existing, already-authoritative source — nothing is calculated on this page"
  );
  const role = useAuthStore((s) => s.user?.role);

  const canSeeOutstanding = Boolean(role && ACCOUNTS_ROLES.includes(role));
  const canSeeStock = Boolean(role && STOCK_ROLES.includes(role));
  const canSeeQuotation = Boolean(role && QUOTATION_ROLES.includes(role));
  const canSeeAutomation = role === "md";
  const canSeeSales = role === "md";
  // MASTER TASK v3, Part 5 — matches alert_categories.py's
  // ALERT_CATEGORY_ROLES["data_accuracy"] = frozenset({"md"}).
  const canSeeDataAccuracy = role === "md";

  const CATEGORY_VISIBLE: Record<AlertCategory, boolean> = {
    outstanding: canSeeOutstanding,
    stock: canSeeStock,
    smart_stock: canSeeStock,
    quotation: canSeeQuotation,
    automation: canSeeAutomation,
    data_quality: canSeeAutomation,
    sales: canSeeSales,
    data_accuracy: canSeeDataAccuracy,
  };

  const outstanding = useQuery({
    queryKey: ["outstanding-intelligence"],
    queryFn: getOutstandingIntelligence,
    enabled: canSeeOutstanding,
    staleTime: 5 * 60_000,
  });
  const stock = useQuery({
    queryKey: ["stock-intelligence"],
    queryFn: getStockIntelligence,
    enabled: canSeeStock,
    staleTime: 5 * 60_000,
  });
  const smartStock = useQuery({
    queryKey: ["smart-stock-report"],
    queryFn: getSmartStockReport,
    enabled: canSeeStock,
    staleTime: 5 * 60_000,
  });
  const quotation = useQuery({
    queryKey: ["quotation-intelligence-summary"],
    queryFn: getQuotationIntelligenceSummary,
    enabled: canSeeQuotation,
    staleTime: 30_000,
  });
  const automation = useQuery({
    queryKey: ["automation-status"],
    queryFn: getAutomationStatus,
    enabled: canSeeAutomation,
    refetchInterval: 15_000,
  });
  const approvals = useQuery({
    queryKey: ["approvals", "all"],
    queryFn: () => listApprovals(undefined),
    enabled: canSeeAutomation,
    refetchInterval: 20_000,
  });
  const summary = useQuery({
    queryKey: ["daily-summary"],
    queryFn: getDailySummary,
    enabled: canSeeSales,
    staleTime: 5 * 60_000,
  });
  const dataAccuracy = useQuery({
    queryKey: ["data-accuracy-report"],
    queryFn: getDataAccuracyReport,
    enabled: canSeeDataAccuracy,
    staleTime: 5 * 60_000,
  });

  const enabledQueries = [
    canSeeOutstanding ? outstanding : null,
    canSeeStock ? stock : null,
    canSeeStock ? smartStock : null,
    canSeeQuotation ? quotation : null,
    canSeeAutomation ? automation : null,
    canSeeAutomation ? approvals : null,
    canSeeSales ? summary : null,
    canSeeDataAccuracy ? dataAccuracy : null,
  ].filter((q): q is NonNullable<typeof q> => q !== null);

  const acknowledgements = useAcknowledgements(enabledQueries.length > 0);
  const ackMutation = useAcknowledgeAlertMutation();

  const anyLoading = enabledQueries.some((q) => q.isLoading);
  const anyErrored = enabledQueries.filter((q) => q.isError);
  const nothingEnabled = enabledQueries.length === 0;

  const [severityFilter, setSeverityFilter] = React.useState<Set<AlertSeverity>>(new Set(ALL_SEVERITIES));
  const [categoryFilter, setCategoryFilter] = React.useState<Set<AlertCategory>>(
    new Set(Object.keys(CATEGORY_VISIBLE) as AlertCategory[])
  );
  const [statusFilter, setStatusFilter] = React.useState<"all" | "active" | "acknowledged">("all");
  const [freshnessFilter, setFreshnessFilter] = React.useState<"all" | "real" | "stale" | "unknown">("all");

  if (nothingEnabled) {
    return (
      <ErrorState
        title="No alert sources available for your role"
        description="Your role is not authorized for any of the sources this center aggregates."
      />
    );
  }

  if (anyLoading) return <SectionSkeleton rows={6} />;

  const allAlerts = buildUnifiedAlerts({
    outstanding: canSeeOutstanding && outstanding.data ? outstanding.data.alerts : undefined,
    stock: canSeeStock && stock.data ? stock.data.alerts : undefined,
    smartStock: canSeeStock && smartStock.data ? smartStock.data : undefined,
    quotation: canSeeQuotation && quotation.data ? quotation.data : undefined,
    automation: canSeeAutomation && automation.data ? automation.data : undefined,
    approvals: canSeeAutomation && approvals.data ? approvals.data.approvals : undefined,
    sales: canSeeSales && summary.data ? { result: summary.data.sales, generatedAt: summary.data.generated_at } : undefined,
    dataAccuracy: canSeeDataAccuracy && dataAccuracy.data ? dataAccuracy.data : undefined,
    acknowledgements: acknowledgements.data?.acknowledgements,
  });

  const alerts = allAlerts.filter(
    (a) =>
      severityFilter.has(a.severity) &&
      categoryFilter.has(a.category) &&
      (statusFilter === "all" || (statusFilter === "active" ? a.status === "ACTIVE" : a.status === "ACKNOWLEDGED")) &&
      (freshnessFilter === "all" || a.dataFreshness === freshnessFilter)
  );

  const actions: AlertListActions = {
    canAcknowledge: (alert) => CATEGORY_VISIBLE[alert.category],
    isAcknowledging: (alert) => ackMutation.isPending && ackMutation.variables?.alertId === alert.id,
    onAcknowledge: (alert) => ackMutation.mutate({ alertId: alert.id, category: alert.category, explanation: alert.explanation }),
  };

  function toggle<T>(set: Set<T>, value: T, setter: (s: Set<T>) => void) {
    const next = new Set(set);
    if (next.has(value)) next.delete(value);
    else next.add(value);
    setter(next);
  }

  return (
    // UI-match pass (app-wide sweep, batch 14) — same `.ai-workspace`
    // token scope as the other pages. Purely a token-cascade change;
    // the per-role source gating and filter/acknowledge logic above are
    // untouched.
    <div className="ai-workspace space-y-6">
      {anyErrored.length > 0 && (
        <ErrorState
          title="Some alert sources could not be loaded"
          description="Alerts shown below are only from sources that loaded successfully — nothing here is a partial or estimated figure."
        />
      )}
      <p className="rounded-[var(--radius-control)] border border-border bg-surface-muted px-3 py-2 text-xs text-muted-foreground">
        Sources visible to your role:{" "}
        {[
          canSeeOutstanding && "Outstanding Intelligence",
          canSeeStock && "Smart Stock Intelligence",
          canSeeQuotation && "Smart Quotation Intelligence",
          canSeeSales && "Sales Intelligence",
          canSeeAutomation && "Agent Core monitoring + data-source discrepancy flags",
          canSeeDataAccuracy && "Data Accuracy Agent",
        ]
          .filter(Boolean)
          .join(", ")}
        .
      </p>

      {/* Smart Features Phase 8 Part 4 — filters. Counts below always
         reflect what buildUnifiedAlerts actually returned, never a fixed
         or estimated number. */}
      <div className="flex flex-wrap items-end gap-4 rounded-[var(--radius-card)] border border-border bg-surface p-4">
        <fieldset>
          <legend className="mb-1.5 text-xs font-medium text-muted-foreground">Severity</legend>
          <div className="flex flex-wrap gap-3">
            {ALL_SEVERITIES.map((sev) => (
              <label key={sev} className="flex items-center gap-1.5 text-xs text-foreground">
                <input type="checkbox" checked={severityFilter.has(sev)} onChange={() => toggle(severityFilter, sev, setSeverityFilter)} />
                {sev}
              </label>
            ))}
          </div>
        </fieldset>
        <fieldset>
          <legend className="mb-1.5 text-xs font-medium text-muted-foreground">Category</legend>
          <div className="flex flex-wrap gap-3">
            {(Object.keys(CATEGORY_VISIBLE) as AlertCategory[])
              .filter((c) => CATEGORY_VISIBLE[c])
              .map((cat) => (
                <label key={cat} className="flex items-center gap-1.5 text-xs text-foreground">
                  <input type="checkbox" checked={categoryFilter.has(cat)} onChange={() => toggle(categoryFilter, cat, setCategoryFilter)} />
                  {CATEGORY_LABEL[cat]}
                </label>
              ))}
          </div>
        </fieldset>
        <label className="flex flex-col gap-1.5 text-xs font-medium text-muted-foreground">
          Status
          <select
            className={nativeSelectClass}
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as typeof statusFilter)}
          >
            <option value="all">All</option>
            <option value="active">Active only</option>
            <option value="acknowledged">Acknowledged only</option>
          </select>
        </label>
        <label className="flex flex-col gap-1.5 text-xs font-medium text-muted-foreground">
          Data freshness
          <select
            className={nativeSelectClass}
            value={freshnessFilter}
            onChange={(e) => setFreshnessFilter(e.target.value as typeof freshnessFilter)}
          >
            <option value="all">All</option>
            <option value="real">Real only</option>
            <option value="unknown">Unknown only</option>
          </select>
        </label>
      </div>

      <p className="text-xs text-muted-foreground">
        Showing {alerts.length} of {allAlerts.length} alert(s).
      </p>

      <AlertList alerts={alerts} actions={actions} />
    </div>
  );
}

export default function AlertCenterPage() {
  return (
    <RequireRole allow={["md", "desk1", "desk2", "desk3", "desk4"]}>
      <AlertCenterContent />
    </RequireRole>
  );
}
