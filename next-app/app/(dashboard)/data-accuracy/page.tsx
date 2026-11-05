"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { RiskBadge } from "@/components/ui/badge";
import { INTELLIGENCE_ROLES } from "@/lib/domain/roles";
import { useDataAccuracyReport, useRebuildAnalyticsStoreMutation } from "@/hooks/use-data-accuracy";
import { formatCompactInr, formatDateTime, formatNumber } from "@/lib/utils/format";
import { TallyDataAsOfBadge } from "@/components/shared/tally-data-as-of-badge";
import type { DataAccuracyFinding, OutstandingFigure, SalesMonthRow, StockMismatchRow, TallyConnectionCheck } from "@/types/data-accuracy";

// MASTER TASK v3, Part 2 — Data Accuracy Agent page. Reconciles the app's
// own figures against Tally for sales, outstanding, and stock, and
// quantifies the /invoices double-deduction risk — see agent_core/
// data_accuracy/service.py. Every section degrades independently and
// honestly (DATA NOT AVAILABLE, never a fabricated number) if its own
// check could not run.

// MASTER TASK v3 — company-targeting fix. A dedicated, prominent banner
// (not just one line buried in the findings list) — this status answers
// a different question than the findings below ("is Tally even the
// right company right now"), and should never be easy to miss.
function TallyConnectionBanner({ check, dataAsOf }: { check: TallyConnectionCheck; dataAsOf: string | null }) {
  if (check.status === "OK") {
    return (
      <div className="rounded-[var(--radius-control)] border border-border bg-surface-muted/40 p-3 text-sm text-muted-foreground">
        <p>Tally connection: OK — answering as &ldquo;{check.actual_company}&rdquo;.</p>
        <TallyDataAsOfBadge asOf={dataAsOf} className="mt-1 block text-xs font-medium text-risk-critical" />
      </div>
    );
  }
  const text =
    check.status === "COMPANY_MISMATCH"
      ? `Tally: wrong company open — configured "${check.configured_company}", Tally is answering as "${check.actual_company}". Figures below may be stale or from a different company.`
      : check.status === "NOT_CONFIGURED"
        ? "Tally: TALLY_COMPANY is not set in the root .env."
        : "Tally: the Tally HTTP server is not reachable right now.";
  return (
    <div className="rounded-[var(--radius-control)] border border-transparent bg-risk-critical-soft p-3 text-sm font-medium text-risk-critical">
      {text}
    </div>
  );
}

function FindingsList({ findings }: { findings: DataAccuracyFinding[] }) {
  if (findings.length === 0) {
    return <p className="text-sm text-muted-foreground">No findings — every check that ran found no discrepancy above its threshold.</p>;
  }
  return (
    <ul className="space-y-2">
      {findings.map((f, i) => (
        <li key={f.id ?? i} className="flex items-start gap-2 rounded-[var(--radius-control)] border border-border bg-surface-muted/40 p-3">
          <RiskBadge level={f.severity} />
          <span className="text-sm text-foreground">{f.message}</span>
        </li>
      ))}
    </ul>
  );
}

function SalesMonthsTable({ months }: { months: SalesMonthRow[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-xs tracking-wide text-muted-foreground">
            <th className="py-1.5 pr-3">Month</th>
            <th className="py-1.5 pr-3">App (GST-excl.)</th>
            <th className="py-1.5 pr-3">Tally (GST-excl.)</th>
            <th className="py-1.5 pr-3">Difference</th>
            <th className="py-1.5 pr-3">Status</th>
          </tr>
        </thead>
        <tbody>
          {months.map((row) => (
            <tr key={row.month} className="border-t border-border">
              <td className="py-1.5 pr-3">{row.month}</td>
              <td className="py-1.5 pr-3">{formatCompactInr(row.app_total)}</td>
              <td className="py-1.5 pr-3">{formatCompactInr(row.tally_total)}</td>
              <td className="py-1.5 pr-3">{row.difference != null ? formatCompactInr(row.difference) : "—"}</td>
              <td className="py-1.5 pr-3">{row.status}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// Fix 7 — figures' keys are raw backend identifiers (e.g. "app_excel",
// "ledger_outstanding"); this label previously relied on a CSS
// `uppercase` transform to look intentional regardless of casing. Now
// that label text is shown as written, it needs real sentence case.
function humanizeKey(key: string): string {
  const words = key.replace(/_/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

function OutstandingFigures({ figures }: { figures: Record<string, OutstandingFigure> }) {
  return (
    <div className="grid gap-3 sm:grid-cols-3">
      {Object.entries(figures).map(([key, fig]) => (
        <div key={key} className="rounded-[var(--radius-control)] border border-border bg-surface-muted/40 p-3">
          <p className="text-xs tracking-wide text-muted-foreground">{humanizeKey(key)}</p>
          <p className="mt-1 text-lg font-semibold text-foreground">{fig.total != null ? formatCompactInr(fig.total) : "Unavailable"}</p>
          <p className="mt-1 text-xs text-muted-foreground">{fig.error ?? fig.source}</p>
        </div>
      ))}
    </div>
  );
}

function StockMismatchTable({ rows }: { rows: StockMismatchRow[] }) {
  if (rows.length === 0) {
    return <p className="text-sm text-muted-foreground">No matched products showed a discrepancy above the threshold.</p>;
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-xs tracking-wide text-muted-foreground">
            <th className="py-1.5 pr-3">Product</th>
            <th className="py-1.5 pr-3">App qty</th>
            <th className="py-1.5 pr-3">Tally qty</th>
            <th className="py-1.5 pr-3">Difference</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.product} className="border-t border-border">
              <td className="py-1.5 pr-3">{row.product} <span className="text-xs text-muted-foreground">({row.tally_name})</span></td>
              <td className="py-1.5 pr-3">{formatNumber(row.app_quantity)}</td>
              <td className="py-1.5 pr-3">{formatNumber(row.tally_quantity)}</td>
              <td className="py-1.5 pr-3">{formatNumber(row.difference)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function DataAccuracyContent() {
  usePageHeader("Data Accuracy", "Reconciles the app's own figures against Tally — every mismatch shown, nothing auto-corrected");
  const report = useDataAccuracyReport();
  const rebuild = useRebuildAnalyticsStoreMutation();

  if (report.isLoading) return <CardSkeleton />;
  if (report.isError || !report.data) {
    return <ErrorState description="Could not load the Data Accuracy report." onRetry={() => report.refetch()} />;
  }

  const data = report.data;

  return (
    <div className="ai-workspace space-y-6">
      <TallyConnectionBanner check={data.tally_connection} dataAsOf={data.tally_data_as_of} />

      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <div>
            <CardTitle className="flex items-center gap-2">
              Summary <RiskBadge level={data.risk_level} />
            </CardTitle>
            <CardDescription>{data.summary} — checked {formatDateTime(data.checked_at)}.</CardDescription>
          </div>
          <Button variant="outline" size="sm" onClick={() => rebuild.mutate()} disabled={rebuild.isPending}>
            {rebuild.isPending ? "Rebuilding…" : "Rebuild from latest Tally data"}
          </Button>
        </CardHeader>
        <CardContent>
          <FindingsList findings={data.findings} />
          {data.errors.length > 0 && (
            <p className="mt-3 text-xs text-muted-foreground">
              {data.errors.length} check(s) could not run: {data.errors.join("; ")}
            </p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Sales — app vs. Tally, by month</CardTitle>
          <CardDescription>{data.sales.note ?? data.sales.reason}</CardDescription>
        </CardHeader>
        <CardContent>
          {data.sales.months ? <SalesMonthsTable months={data.sales.months} /> : <p className="text-sm text-muted-foreground">Data not available.</p>}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Outstanding receivables — three independent figures</CardTitle>
          <CardDescription>{data.outstanding.note}</CardDescription>
        </CardHeader>
        <CardContent>
          {data.outstanding.figures ? <OutstandingFigures figures={data.outstanding.figures} /> : <p className="text-sm text-muted-foreground">Data not available.</p>}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Stock — app vs. Tally, matched products</CardTitle>
          <CardDescription>
            {data.stock.note ?? data.stock.reason}
            {data.stock.products_checked != null && (
              <span className="mt-1 block">
                {data.stock.products_checked} matched, {data.stock.unmatched_count} unmatched, {data.stock.discrepancy_count} discrepanc{data.stock.discrepancy_count === 1 ? "y" : "ies"}.
              </span>
            )}
          </CardDescription>
        </CardHeader>
        <CardContent>
          {data.stock.discrepancies ? <StockMismatchTable rows={data.stock.discrepancies} /> : <p className="text-sm text-muted-foreground">Data not available.</p>}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Stock — direct from Tally</CardTitle>
          <CardDescription>Service items (Survey/Monitoring, etc.) excluded from physical counts and value — negative stock flagged, never hidden.</CardDescription>
        </CardHeader>
        <CardContent>
          {"total_items" in data.tally_stock_summary ? (
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="rounded-[var(--radius-control)] border border-border p-3">
                  <p className="text-xs text-muted-foreground">Physical products</p>
                  <p className="text-lg font-semibold text-foreground">{formatNumber(data.tally_stock_summary.physical_product_count)}</p>
                </div>
                <div className="rounded-[var(--radius-control)] border border-border p-3">
                  <p className="text-xs text-muted-foreground">Service items (excluded)</p>
                  <p className="text-lg font-semibold text-foreground">{formatNumber(data.tally_stock_summary.service_item_count)}</p>
                </div>
                <div className="rounded-[var(--radius-control)] border border-border p-3">
                  <p className="text-xs text-muted-foreground">Physical stock value</p>
                  <p className="text-lg font-semibold text-foreground">{formatCompactInr(data.tally_stock_summary.physical_total_value)}</p>
                </div>
                <div className="rounded-[var(--radius-control)] border border-transparent bg-risk-critical-soft p-3">
                  <p className="text-xs text-risk-critical">Negative stock items</p>
                  <p className="text-lg font-semibold text-risk-critical">{formatNumber(data.tally_stock_summary.negative_stock_count)}</p>
                </div>
              </div>
              {data.tally_stock_summary.negative_stock_count > 0 && (
                <ul className="flex flex-wrap gap-2">
                  {data.tally_stock_summary.negative_stock_items.map((item) => (
                    <li key={item.product_name} className="rounded-full border border-transparent bg-risk-critical-soft px-2 py-1 text-xs text-risk-critical">
                      {item.product_name}: {item.current_stock_display}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">{data.tally_stock_summary.reason}</p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Dispatch / invoice double-deduction risk</CardTitle>
          <CardDescription>Quantified, not fixed — a fix is proposed for a later part, pending approval.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-2 text-sm text-foreground">
          <p>{data.dispatch_invoice_risk.risk}</p>
          <p className="text-muted-foreground">{data.dispatch_invoice_risk.real_world_impact_so_far}</p>
          <p className="text-muted-foreground">Proposed fix: {data.dispatch_invoice_risk.proposed_fix}</p>
        </CardContent>
      </Card>
    </div>
  );
}

export default function DataAccuracyPage() {
  return (
    <RequireRole allow={INTELLIGENCE_ROLES}>
      <DataAccuracyContent />
    </RequireRole>
  );
}
