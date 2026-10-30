"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, IndianRupee, Landmark, PackageX, FileText, ShieldAlert, HeartPulse, Gauge } from "lucide-react";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { MetricCard } from "@/components/dashboard/metric-card";
import { MetricComparisonTile } from "@/components/dashboard/metric-comparison-tile";
import { SourceBadge, HealthBadge, DataQualityBadge, RiskBadge } from "@/components/ui/badge";
import { AlertList, type AlertListActions } from "@/components/alerts/alert-list";
import { buildUnifiedAlerts, sortAlertsBySeverity } from "@/lib/domain/alert-center";
import { formatCompactInr, formatNumber, formatRelativeTime } from "@/lib/utils/format";
import { getDailySummary } from "@/lib/api/daily-intelligence";
import { getOutstandingIntelligence } from "@/lib/api/outstanding-intelligence";
import { getStockIntelligence } from "@/lib/api/stock-intelligence";
import { getQuotationIntelligenceSummary } from "@/lib/api/quotation";
import { getAutomationStatus } from "@/lib/api/automation";
import { listApprovals } from "@/lib/api/approvals";
import { getDailyComparison } from "@/lib/api/daily-snapshot";
import { useAcknowledgeAlertMutation, useAcknowledgements } from "@/hooks/use-alert-acknowledgements";
import { useAlertHistory } from "@/hooks/use-alert-history";
import { daysActive, longestActiveFirst, mostRepeatedFirst, recentlyResolved } from "@/lib/domain/alert-lifecycle";
import { formatDateTime } from "@/lib/utils/format";
import { SendDailyBriefingButton } from "@/components/dashboard/send-daily-briefing-button";
import { BusinessIntelligencePanel } from "@/components/dashboard/business-intelligence-panel";
import { BusinessAiChatPanel } from "@/components/dashboard/business-ai-chat-panel";
import { DataFreshnessPanel } from "@/components/command-center/data-freshness-panel";

// Smart Features Phase 7 (base) / Phase 8 Part 5 (Top Priority Issues,
// Acknowledged vs Active, Sales Attention Summary, Data Quality Summary,
// System/Agent Health) — MD Daily Command Center. Every section below
// reuses an already-existing Phase 1/2/3/4/5/6/8 endpoint through the exact
// same query key its own dedicated page/hook already uses — nothing here
// recomputes a business figure, and no section blocks another: each
// degrades independently and honestly if its own source errors. See
// MANAGEMENT_COMMAND_CENTER_ARCHITECTURE.md.
function BriefingSection({ title, lines }: { title: string; lines: string[] }) {
  if (lines.length === 0) return null;
  return (
    <div className="rounded-[var(--radius-control)] border border-border bg-surface-muted/40 p-3">
      <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{title}</p>
      <ul className="mt-1.5 space-y-1">
        {lines.map((line, i) => (
          <li key={i} className="text-sm text-foreground">
            {line}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function CommandCenterContent() {
  usePageHeader("Command Center", "One-page daily briefing — real business status, real change since yesterday, real attention items");

  const summary = useQuery({ queryKey: ["daily-summary"], queryFn: getDailySummary, staleTime: 5 * 60_000 });
  const outstanding = useQuery({ queryKey: ["outstanding-intelligence"], queryFn: getOutstandingIntelligence, staleTime: 5 * 60_000 });
  const stock = useQuery({ queryKey: ["stock-intelligence"], queryFn: getStockIntelligence, staleTime: 5 * 60_000 });
  const quotation = useQuery({ queryKey: ["quotation-intelligence-summary"], queryFn: getQuotationIntelligenceSummary, staleTime: 30_000 });
  const automation = useQuery({ queryKey: ["automation-status"], queryFn: getAutomationStatus, refetchInterval: 15_000 });
  const approvals = useQuery({ queryKey: ["approvals", "all"], queryFn: () => listApprovals(undefined), refetchInterval: 20_000 });
  const comparison = useQuery({ queryKey: ["daily-comparison"], queryFn: getDailyComparison, staleTime: 5 * 60_000 });
  const acknowledgements = useAcknowledgements();
  const ackMutation = useAcknowledgeAlertMutation();
  const history = useAlertHistory();

  if (summary.isLoading) {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {Array.from({ length: 8 }).map((_, i) => (
          <CardSkeleton key={i} />
        ))}
      </div>
    );
  }

  if (summary.isError || !summary.data) {
    return <ErrorState description="Could not load the Daily Business Intelligence summary this center is built on." onRetry={() => summary.refetch()} />;
  }

  const s = summary.data;

  const attentionAlerts = buildUnifiedAlerts({
    outstanding: outstanding.data?.alerts,
    stock: stock.data?.alerts,
    quotation: quotation.data,
    automation: automation.data,
    approvals: approvals.data?.approvals,
    sales: { result: s.sales, generatedAt: s.generated_at },
    acknowledgements: acknowledgements.data?.acknowledgements,
  });

  // Part 5 #1 — Top Priority Issues: the same real, already-sorted alerts,
  // just the first few — no separate ranking logic invented. Phase 12,
  // Part 6: shows up to 5 (never padded with filler — a real array slice
  // naturally returns fewer if fewer genuine alerts exist).
  const topPriority = sortAlertsBySeverity(attentionAlerts).slice(0, 5);

  // Part 5 #3 — Acknowledged vs Active. Plain counts of the same real
  // alerts already computed above — never a fabricated ratio.
  const activeCount = attentionAlerts.filter((a) => a.status === "ACTIVE").length;
  const acknowledgedCount = attentionAlerts.filter((a) => a.status === "ACKNOWLEDGED").length;

  // Part 5 #5 — Data Quality Summary. Reuses each source's own already-real
  // data_quality/freshness fields — never a new quality score.
  const dataQualityRows: { label: string; quality: "HIGH" | "MEDIUM" | "LOW" | null }[] = [
    { label: "Outstanding", quality: s.outstanding.data.total_outstanding?.data_quality === "real" ? "HIGH" : null },
    { label: "Stock", quality: s.stock.data.summary?.data_quality === "real" ? "HIGH" : null },
    { label: "Sales", quality: s.sales.most_recent_day.data_quality === "real" ? "HIGH" : null },
  ];

  const actions: AlertListActions = {
    canAcknowledge: () => true, // Command Center is md-only; md sees and may acknowledge every category (see SMART_ALERT_CENTER_RULES.md)
    isAcknowledging: (alert) => ackMutation.isPending && ackMutation.variables?.alertId === alert.id,
    onAcknowledge: (alert) => ackMutation.mutate({ alertId: alert.id, category: alert.category, explanation: alert.explanation }),
  };

  return (
    // UI-match pass (app-wide rollout, batch 9) — same `.ai-workspace`
    // token scope as the other named pages. Purely a token-cascade
    // change; every query, alert, and data-quality section below is
    // untouched. BusinessAiChatPanel is already confirmed theme-
    // reactive regardless of this scope (see its own header comment).
    <div className="ai-workspace space-y-8 rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      {/* A — Today's Business Status */}
      <section className="space-y-3">
        <h2 className="font-display text-sm font-semibold text-foreground">Today&apos;s Business Status</h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <MetricCard label="Total Outstanding" value={formatCompactInr(s.outstanding.data.total_outstanding?.total_outstanding)} icon={Landmark} tone="warning" />
          <MetricCard
            label={s.sales.most_recent_day.is_today ? "Today's Sales" : "Most Recent Sales"}
            value={formatCompactInr(s.sales.most_recent_day.revenue)}
            icon={IndianRupee}
            hint={s.sales.most_recent_day.date ?? undefined}
          />
          <MetricCard label="Low Stock" value={formatNumber(s.stock.data.summary?.low_stock)} tone={s.stock.data.summary?.low_stock ? "warning" : "success"} />
          <MetricCard
            label="Out of Stock"
            value={formatNumber(s.stock.data.summary?.out_of_stock)}
            icon={PackageX}
            tone={s.stock.data.summary?.out_of_stock ? "danger" : "success"}
          />
          <MetricCard
            label="Quotations on Record"
            value={quotation.isLoading ? undefined : formatNumber(quotation.data?.total_quotations)}
            icon={FileText}
            hint={quotation.data && quotation.data.possible_duplicates.count > 0 ? `${quotation.data.possible_duplicates.count} possible duplicate(s)` : undefined}
            tone={quotation.data && quotation.data.possible_duplicates.count > 0 ? "warning" : "neutral"}
          />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <SourceBadge kind="REAL" />
          <span className="text-xs text-muted-foreground">Outstanding, sales, and stock counts above are live figures.</span>
          {s.stock.stock_value_sqlite_freshness_warning && (
            <>
              <SourceBadge kind="STALE" />
              <span className="text-xs text-muted-foreground">{s.stock.stock_value_sqlite_freshness_warning}</span>
            </>
          )}
        </div>
      </section>

      {/* Phase 8 Part 5 #1 — Top Priority Issues */}
      <Card>
        <CardHeader>
          <CardTitle>Top Priority Issues</CardTitle>
          <CardDescription>The highest-severity items from the Management Attention Panel below — same real alerts, just the top few.</CardDescription>
        </CardHeader>
        <CardContent>
          {topPriority.length === 0 ? (
            <p className="text-sm text-muted-foreground">No active alerts right now.</p>
          ) : (
            <ul className="space-y-2">
              {topPriority.map((a) => (
                <li key={a.id} className="flex items-center gap-2 text-sm">
                  <RiskBadge level={a.severity.toLowerCase() as "low" | "medium" | "high" | "critical"} />
                  <Link href={a.href} className="truncate text-foreground hover:underline">
                    {a.explanation}
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      {/* B — What Changed Since Last Snapshot */}
      <Card>
        <CardHeader className="flex flex-row items-baseline justify-between space-y-0">
          <div>
            <CardTitle>What Changed Since Last Snapshot</CardTitle>
            <CardDescription>Compares the two most recently captured daily snapshots — never a calendar assumption.</CardDescription>
          </div>
          {comparison.data?.status === "AVAILABLE" && (
            <p className="whitespace-nowrap text-xs text-muted-foreground">
              vs. {comparison.data.previous_snapshot_date}
            </p>
          )}
        </CardHeader>
        <CardContent>
          {comparison.isLoading && <CardSkeleton />}
          {comparison.data?.status === "DATA_NOT_AVAILABLE" && (
            <p className="text-sm italic text-muted-foreground">{comparison.data.reason ?? "Comparison data not available yet."}</p>
          )}
          {comparison.data?.status === "AVAILABLE" && (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <MetricComparisonTile label="Outstanding Change" comparison={comparison.data.comparisons.outstanding} formatValue={formatCompactInr} higherIsBetter={false} />
              <MetricComparisonTile label="Sales Change" comparison={comparison.data.comparisons.sales} formatValue={formatCompactInr} higherIsBetter />
              <MetricComparisonTile label="Low Stock Change" comparison={comparison.data.comparisons.low_stock} formatValue={formatNumber} higherIsBetter={false} />
              <MetricComparisonTile label="Out of Stock Change" comparison={comparison.data.comparisons.out_of_stock} formatValue={formatNumber} higherIsBetter={false} />
            </div>
          )}
          {/* Phase 15, Part 5 — Historical Intelligence shows this exact
             same daily-comparison data (useDailyComparison, same query key)
             in full, over more than just the two most recent snapshots.
             Both pages are md-only; safe to link. */}
          <div className="mt-3">
            <Link href="/historical-intelligence" className="inline-flex items-center gap-1 text-xs text-primary hover:underline">
              View full history in Historical Intelligence <ArrowRight className="size-3" />
            </Link>
          </div>
        </CardContent>
      </Card>

      {/* Phase 8 Part 5 #2 — New Alerts Since Previous Snapshot. Honestly
         not available: daily snapshots store business METRICS (outstanding
         total, sales, stock counts), never a list of past alerts to diff
         against — inventing that comparison would fabricate a trend, so
         this says so plainly instead (see PHASE8_KNOWN_LIMITATIONS.md). */}
      <Card>
        <CardHeader>
          <CardTitle>New Alerts Since Previous Snapshot</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-sm italic text-muted-foreground">
            Comparison data not available yet — daily snapshots record business metrics, not a historical log of past alerts, so there is
            nothing real to diff against yet.
          </p>
        </CardContent>
      </Card>

      {/* C — Management Attention Panel (Phase 8 Part 5 #3 — Acknowledged
         vs Active shown as real counts alongside it) */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <ShieldAlert className="size-4 text-muted-foreground" />
            <h2 className="font-display text-sm font-semibold text-foreground">Management Attention Panel</h2>
            <span className="text-xs text-muted-foreground">
              ({activeCount} active, {acknowledgedCount} acknowledged)
            </span>
          </div>
          <Button asChild variant="outline" size="sm">
            <Link href="/alert-center">
              Open Alert Center <ArrowRight className="size-3.5" />
            </Link>
          </Button>
        </div>
        {(outstanding.isLoading || stock.isLoading || quotation.isLoading || automation.isLoading || approvals.isLoading) && <SectionSkeletonInline />}
        <AlertList alerts={attentionAlerts} actions={actions} />
      </section>

      {/* Phase 37 — Unified Business Intelligence. Cross-module insights
         composed from Sales/Outstanding/Stock/Quotation/Customer Identity/
         Tally — see agent_core/business_intelligence/service.py. Self-
         contained (own Card, own query) so it degrades independently. */}
      <BusinessIntelligencePanel />

      {/* Phase 42 — Claude reasoning + controlled tool-calling layer.
         Self-contained (own state, own query) — degrades independently if
         Claude is unavailable; never blocks any other Command Center section. */}
      <BusinessAiChatPanel />

      {/* Phase 55 — Continuous Business Data Ingestion & Freshness.
         Self-contained (own Card, own query) — degrades independently. */}
      <DataFreshnessPanel />

      {/* Phase 8 Part 5 #4 — Sales Attention Summary */}
      <Card>
        <CardHeader>
          <CardTitle>Sales Attention Summary</CardTitle>
          <CardDescription>Real findings from SalesIntelligenceAgent — see SALES_ALERT_RULES.md for the exact thresholds.</CardDescription>
        </CardHeader>
        <CardContent>
          {s.sales.findings.length === 0 && !s.sales.most_recent_day.freshness_warning ? (
            <p className="text-sm text-muted-foreground">No sales findings or freshness concerns reported right now.</p>
          ) : (
            <ul className="space-y-1.5">
              {s.sales.findings.map((f, i) => (
                <li key={i} className="text-sm text-foreground">
                  {f.message ?? f.type}
                </li>
              ))}
              {s.sales.most_recent_day.freshness_warning && (
                <li className="flex items-center gap-2 text-sm text-foreground">
                  <SourceBadge kind="STALE" /> {s.sales.most_recent_day.freshness_warning}
                </li>
              )}
            </ul>
          )}
        </CardContent>
      </Card>

      {/* Smart Features Phase 9 Part F — Historical Intelligence, built
         ONLY from real, persisted alert lifecycle records (never the
         daily-snapshot metrics the card above already correctly says
         cannot answer this). Day-one honesty: shown only once the
         scheduler has completed at least one real observation. */}
      <Card>
        <CardHeader>
          <CardTitle>Historical Intelligence</CardTitle>
          <CardDescription>Persistent issues, recent resolutions, and reappearing problems — derived only from real, scheduled observations.</CardDescription>
        </CardHeader>
        <CardContent>
          {history.isLoading && <CardSkeleton />}
          {history.isError && <ErrorState description="Could not load alert history." onRetry={() => history.refetch()} />}
          {history.data && history.data.meta.activation_date === null && (
            <p className="text-sm italic text-muted-foreground">
              History is currently being collected — the Alert Observation scheduler has not completed a first run yet.
            </p>
          )}
          {history.data && history.data.meta.activation_date !== null && (
            <div className="space-y-4">
              <p className="text-xs text-muted-foreground">
                History started {formatDateTime(history.data.meta.activation_date)} · {history.data.meta.run_count} observation(s) recorded.
              </p>

              <div>
                <p className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">Persistent Issues</p>
                {(() => {
                  const longest = longestActiveFirst(history.data.records).slice(0, 3);
                  return longest.length === 0 ? (
                    <p className="text-sm text-muted-foreground">DATA NOT AVAILABLE — no alert has been continuously active long enough yet.</p>
                  ) : (
                    <ul className="space-y-1">
                      {longest.map((r) => (
                        <li key={r.alert_id} className="text-sm text-foreground">
                          {r.explanation} — active for {Math.floor(daysActive(r))} day{Math.floor(daysActive(r)) === 1 ? "" : "s"}
                        </li>
                      ))}
                    </ul>
                  );
                })()}
              </div>

              <div>
                <p className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">Recently Resolved Issues</p>
                {(() => {
                  const resolved = recentlyResolved(history.data.records, 7 * 24).slice(0, 3);
                  return resolved.length === 0 ? (
                    <p className="text-sm text-muted-foreground">DATA NOT AVAILABLE — nothing has genuinely resolved in the last 7 days.</p>
                  ) : (
                    <ul className="space-y-1">
                      {resolved.map((r) => (
                        <li key={r.alert_id} className="text-sm text-foreground">
                          {r.explanation}
                        </li>
                      ))}
                    </ul>
                  );
                })()}
              </div>

              <div>
                <p className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">Reappearing Issues</p>
                {(() => {
                  const repeated = mostRepeatedFirst(history.data.records).slice(0, 3);
                  return repeated.length === 0 ? (
                    <p className="text-sm text-muted-foreground">DATA NOT AVAILABLE — no alert has genuinely reappeared after resolving yet.</p>
                  ) : (
                    <ul className="space-y-1">
                      {repeated.map(({ record, reactivations }) => (
                        <li key={record.alert_id} className="text-sm text-foreground">
                          {record.explanation} — reappeared {reactivations} time{reactivations === 1 ? "" : "s"} in the recorded history
                        </li>
                      ))}
                    </ul>
                  );
                })()}
              </div>

              <Button asChild variant="outline" size="sm">
                <Link href="/alert-history">
                  Open Alert History <ArrowRight className="size-3.5" />
                </Link>
              </Button>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Phase 8 Part 5 #5 — Data Quality Summary */}
      <Card>
        <CardHeader>
          <CardTitle>Data Quality Summary</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="flex flex-wrap gap-3">
            {dataQualityRows.map((row) => (
              <div key={row.label} className="flex items-center gap-2 text-sm text-foreground">
                {row.label}: <DataQualityBadge quality={row.quality} />
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* Phase 8 Part 5 #6 — System / Agent Health */}
      <Card>
        <CardHeader>
          <CardTitle>System / Agent Health</CardTitle>
          <CardDescription>Live snapshot from the Production Reliability layer.</CardDescription>
        </CardHeader>
        <CardContent>
          {automation.isLoading && <CardSkeleton />}
          {automation.isError && <ErrorState description="Could not load automation status." onRetry={() => automation.refetch()} />}
          {automation.data && (
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              <div>
                <p className="text-xs uppercase tracking-wide text-muted-foreground">System</p>
                <div className="mt-1.5">
                  <HealthBadge status={automation.data.system_status} />
                </div>
              </div>
              <div>
                <p className="text-xs uppercase tracking-wide text-muted-foreground">Kill Switch</p>
                <p className={`mt-1.5 flex items-center gap-1.5 text-sm font-semibold ${automation.data.kill_switch.active ? "text-danger" : "text-success"}`}>
                  <HeartPulse className="size-3.5" /> {automation.data.kill_switch.active ? "DISABLED" : "ENABLED"}
                </p>
              </div>
              <div>
                <p className="text-xs uppercase tracking-wide text-muted-foreground">Active Workflows</p>
                <p className="mt-1.5 flex items-center gap-1.5 text-sm font-semibold tabular-nums text-foreground">
                  <Gauge className="size-3.5" /> {automation.data.active_workflows}
                </p>
              </div>
              <div>
                <p className="text-xs uppercase tracking-wide text-muted-foreground">Last Activity</p>
                <p className="mt-1.5 text-sm text-foreground">{formatRelativeTime(automation.data.last_activity) || "None yet"}</p>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Daily Briefing */}
      <div>
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm font-semibold text-foreground">Daily Briefing</p>
          <SendDailyBriefingButton />
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <BriefingSection title="Sales" lines={s.briefing.sections.sales} />
          <BriefingSection title="Outstanding" lines={s.briefing.sections.outstanding} />
          <BriefingSection title="Stock" lines={s.briefing.sections.stock} />
          <BriefingSection title="Risks" lines={s.briefing.sections.risks} />
        </div>
        <div className="mt-3">
          <BriefingSection title="Important Actions" lines={s.briefing.sections.actions} />
        </div>
        {/* Phase 15, Part 5 — Recommendations shows the fuller, per-item
           version of this same deterministic composition (source, why,
           data quality, severity, related page per item), reusing the
           same real data. Both pages are md-only; safe to link. */}
        <div className="mt-3">
          <Link href="/recommendations" className="inline-flex items-center gap-1 text-xs text-primary hover:underline">
            View the full Recommendation Feed <ArrowRight className="size-3" />
          </Link>
        </div>
      </div>

      <p className="text-xs italic text-muted-foreground">
        {s.briefing.generated_by} · {s.data_authority_note} · Generated {formatRelativeTime(s.generated_at)}
      </p>
    </div>
  );
}

function SectionSkeletonInline() {
  return (
    <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
      {Array.from({ length: 2 }).map((_, i) => (
        <CardSkeleton key={i} />
      ))}
    </div>
  );
}

export default function CommandCenterPage() {
  return (
    <RequireRole allow={["md"]}>
      <CommandCenterContent />
    </RequireRole>
  );
}
