"use client";
import * as React from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { OutstandingGapParty } from "@/types/accounts";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { useAuthStore } from "@/stores/auth-store";
import { CardSkeleton, ErrorState, SectionSkeleton, EmptyState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { MetricCard } from "@/components/dashboard/metric-card";
import { MetricComparisonTile } from "@/components/dashboard/metric-comparison-tile";
import { HeadlineMetric } from "@/components/accounts/headline-metric";
import { DataTable } from "@/components/shared/data-table";
import { OutstandingAlertsList } from "@/components/outstanding/outstanding-alerts-list";
import { CustomerIntelligenceTable } from "@/components/outstanding/customer-intelligence-table";
import { CollectionDetailDialog } from "@/components/outstanding/collection-detail-dialog";
import { CollectionFollowupDraftsCard } from "@/components/outstanding/collection-followup-drafts-card";
import { PaymentChaserCard } from "@/components/outstanding/payment-chaser-card";
import { RiskBadge, SourceBadge, Badge } from "@/components/ui/badge";
import { ACCOUNTS_ROLES } from "@/lib/domain/roles";
import { useOutstanding } from "@/hooks/use-accounts";
import { useOutstandingComparison, useOutstandingIntelligence, usePayables } from "@/hooks/use-outstanding-intelligence";
import {
  useCollectionDashboard,
  useCollectionTasks,
  useRunCollectionSweepNow,
  useUpdateCollectionConfig,
  useUpdateCollectionTask,
} from "@/hooks/use-collection-intelligence";
import type { CollectionTask, CollectionTaskStatus } from "@/types/collection-intelligence";
import { sortedAgingEntries } from "@/lib/domain/accounts";
import { formatCompactInr, formatInr, formatLongDate } from "@/lib/utils/format";
import { ClipboardList, RefreshCw } from "lucide-react";
import { HeroStackCard } from "@/components/dashboard/hero-stack-card";
import { AttentionList, sortByUrgency, type AttentionItem } from "@/components/dashboard/attention-list";
import { Reveal } from "@/components/motion/stagger";
import { AnimatedGauge } from "@/components/motion/animated-gauge";
import { fullNameTitleCase } from "@/components/dashboard/desk-page-header";
import { DataFreshnessBadge } from "@/components/shared/data-freshness-badge";

// Phase 59 — Payment Collection Intelligence & Cash Flow Monitoring.
function CollectionTaskRow({ task }: { task: CollectionTask }) {
  const update = useUpdateCollectionTask();
  async function setStatus(status: CollectionTaskStatus) {
    await update.mutateAsync({ taskId: task.task_id, input: { status } });
  }
  return (
    <li className="rounded-[var(--radius-control)] border border-border p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="text-sm font-medium text-foreground">{task.customer_name}</p>
          <p className="text-xs text-muted-foreground">
            assigned to {task.assigned_to} &middot; due {task.due_date} &middot; {task.priority}
            {task.related_amount !== null && <> &middot; {formatInr(task.related_amount)}</>}
          </p>
          {task.reason && <p className="text-xs text-muted-foreground">{task.reason}</p>}
        </div>
        <div className="flex items-center gap-2">
          <Badge variant={task.status === "COMPLETED" ? "success" : task.status === "CANCELLED" ? "danger" : "neutral"}>{task.status}</Badge>
          {task.status === "PENDING" && (
            <>
              <Button size="sm" variant="outline" onClick={() => setStatus("COMPLETED")} disabled={update.isPending}>
                Complete
              </Button>
              <Button size="sm" variant="outline" onClick={() => setStatus("POSTPONED")} disabled={update.isPending}>
                Postpone
              </Button>
            </>
          )}
        </div>
      </div>
    </li>
  );
}

function CollectionConfigForm({ autoTaskCreationEnabled, autoTaskMinRisk }: { autoTaskCreationEnabled: boolean; autoTaskMinRisk: string }) {
  const mutation = useUpdateCollectionConfig();
  const [enabled, setEnabled] = React.useState(autoTaskCreationEnabled);
  const [minRisk, setMinRisk] = React.useState(autoTaskMinRisk);

  return (
    <div className="space-y-3">
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
        Automatically create follow-up tasks for high-risk customers (internal only — never sends a customer message)
      </label>
      <div className="space-y-1.5">
        <Label htmlFor="min-risk">Minimum risk level for an automatic task</Label>
        <select
          id="min-risk"
          className="w-full rounded-[var(--radius-control)] border border-border bg-surface px-3 py-2 text-sm"
          value={minRisk}
          onChange={(e) => setMinRisk(e.target.value)}
        >
          <option value="HIGH">HIGH</option>
          <option value="CRITICAL">CRITICAL</option>
        </select>
      </div>
      <Button
        size="sm"
        onClick={() => mutation.mutate({ auto_task_creation_enabled: enabled, auto_task_min_risk: minRisk as "HIGH" | "CRITICAL" })}
        disabled={mutation.isPending}
      >
        {mutation.isPending ? "Saving…" : "Save Configuration"}
      </Button>
    </div>
  );
}

// New real page — not present as a distinct tab in
// web/src/pages/Accounts.tsx (the legacy Cash Flow tab only shows the
// aggregate `total_outstanding` figure). Built entirely on
// GET /api/accounts/outstanding (smart_accounts.calculate_outstanding_analysis()),
// which FULL_MIGRATION_AUDIT.md confirmed is real and already correct
// (Phase 2.5 fix) but was never rendered by any web/ page.
//
// DATA AUTHORITY: this endpoint is the SOLE authoritative source for
// outstanding totals system-wide (DATA_AUTHORITY_FINAL_AUDIT.md) — a
// separate SQLite forecasting pipeline (ForecastingAgent.trend_projection)
// can disagree and is NEVER fetched, shown, averaged, or merged here.
// There is exactly one outstanding figure on this page, from exactly one
// source, labeled as such.
export function OutstandingContent() {
  // MASTER TASK v2, Part A.3 — TopBar now renders the real greeting +
  // role + AI search + bell + avatar header row itself (greeting=true);
  // this page no longer renders its own duplicate DeskPageHeader.
  usePageHeader("Outstanding", "Accounts receivable pending collection, by age and by client", true);
  const { data, isLoading, isError, refetch } = useOutstanding();
  const role = useAuthStore((s) => s.user?.role);
  const intelligence = useOutstandingIntelligence();
  const comparison = useOutstandingComparison(role === "md");
  const payables = usePayables();
  const collectionDashboard = useCollectionDashboard();
  const collectionTasks = useCollectionTasks();
  const sweep = useRunCollectionSweepNow();
  const [selectedCustomer, setSelectedCustomer] = React.useState<{ client: string; totalOutstanding: number } | null>(null);
  const isMd = role === "md";

  if (isLoading) {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <CardSkeleton key={i} />
        ))}
      </div>
    );
  }
  if (isError || !data) return <ErrorState description="Could not load outstanding data." onRetry={() => refetch()} />;

  // Headline is nullable since 2026-12-07: when the chosen source has
  // nothing synced we show "Not available" with the reason, never a
  // substituted figure from the other source (owner requirement).
  const headlineAvailable = data.total_outstanding !== null && data.total_outstanding !== undefined;
  const headlineSource = data.headline_source;
  const reconciliation = data.reconciliation;
  // `payablesDetail` not `payables`: this page already has a `payables`
  // useQuery result further down, and shadowing it silently broke that.
  const payablesDetail = data.payables;
  const payablesRecon = payablesDetail?.reconciliation;
  const payablesGap: OutstandingGapParty[] = payablesDetail?.gap_by_party ?? [];

  const aging = sortedAgingEntries(data.aging);
  // Live-review fix — od_free/od_limit/od_pct are genuinely 0 in the real
  // data (no OD limit has ever been entered for this account, confirmed
  // via the live API — not a rendering bug), so the highlighted green
  // tile and the Credit Limit Used gauge were both showing a fabricated-
  // looking "₹0" / "0%" as if that were a real measured value. The most
  // important real number this page actually has when no limit is
  // configured is how much is overdue beyond the normal 30-day window —
  // already present in the real aging buckets, just summed here rather
  // than only shown bucket-by-bucket further down the page.
  const hasOdLimit = data.od_limit > 0;
  const overdue30Plus = aging.filter((e) => e.label !== "0-30").reduce((sum, e) => sum + e.value, 0);
  const topOutstanding = data.top_outstanding.map((r) => ({ Client: fullNameTitleCase(r.client), Amount: formatInr(r.amount) }));
  const attentionItems: AttentionItem[] = [
    {
      id: "overdue-risk",
      severity: (data.critical_amount ?? 0) > 0 ? "high" : (data.overdue_count ?? 0) > 0 ? "medium" : "low",
      text:
        (data.critical_amount ?? 0) > 0
          ? `${formatCompactInr(data.critical_amount ?? 0)} across ${data.critical_count ?? 0} bill(s) is overdue more than 360 days — the highest-risk collection priority.`
          : (data.overdue_count ?? 0) > 0
            ? `${data.overdue_count ?? 0} bill(s) are currently overdue, but none in the critical (>360 day) bracket.`
            : "No bills are currently overdue.",
      actionLabel: "Review",
      href: "#top-outstanding-clients",
    },
  ];

  return (
    // UI-match pass (app-wide rollout, batch 7) — same `.ai-workspace`
    // token scope as the other named pages. The aging-breakdown bar's
    // fill is switched from the hardcoded CHART_PRIMARY hex to
    // var(--accent), same fix as batch 4. Every other section —
    // collection intelligence, sweep, config, RBAC gates (role === "md"
    // / isMd) — is untouched.
    // Visual review pass — dashboard-canvas (app/globals.css), not
    // bg-background (a leftover lavender from a different, older scope);
    // no padding/rounding on this div — <main> already provides it, and
    // adding a second rounded/padded wrapper read as a card nested inside
    // a bigger card.
    <div className="ai-workspace dashboard-canvas space-y-6">
      {/* Added 2026-12-04 — freshness badge only, no period selector:
          outstanding is a current-balance snapshot with no historical
          per-date figure to filter to (Tally's own $ClosingBalance has
          no "as of a past date" concept — see fastapi_service/routers/
          tally.py's /overview docstring for the same reasoning applied
          to working_capital). */}
      <DataFreshnessBadge />
      {/* Live-review fix — was "The sole authoritative outstanding
          figure system-wide" (developer-facing data-provenance wording);
          the plain business meaning instead. */}
      {/* The headline names WHICH Tally figure it is. Tally reports two
          different answers for what customers owe and they disagree, so
          an unlabelled big number would be misleading however it was
          chosen. Owner decision 2026-12-07, pending the accountant: the
          Balance Sheet ledger balance leads; the bill register and its
          ageing are the detail below. */}
      <HeadlineMetric
        label="Total Outstanding"
        value={headlineAvailable ? formatCompactInr(data.total_outstanding as number) : "Not available"}
        tone={!headlineAvailable ? "warning" : (data.od_pct ?? 0) > 80 ? "danger" : (data.od_pct ?? 0) > 60 ? "warning" : "neutral"}
        caption={
          headlineAvailable
            ? `Total receivable from all customers — ${headlineSource?.label ?? "Tally"}.`
            : (data.reason ?? "This figure has not been synced from Tally yet.")
        }
      />

      {/* The reconciling line the owner asked for, verbatim:
          "Bill-wise pending ₹X − unadjusted on-account/advances ₹Y
           = Ledger balance ₹Z". Shown whenever both Tally figures are
          available, so the difference is never silently absorbed. */}
      {reconciliation?.comparable && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">How this reconciles</CardTitle>
            <CardDescription>
              Tally reports two figures for what customers owe. Both are shown; the headline above is the one
              {" "}{headlineSource?.label ?? "currently selected"}.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <p className="text-xs text-muted-foreground">Bill-wise pending</p>
                <p className="text-lg font-semibold tabular-nums">{formatInr(reconciliation.bill_wise_total ?? 0)}</p>
                <p className="text-xs text-muted-foreground">{data.overdue_count ?? 0} open bill(s)</p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">− Unadjusted on-account / advances</p>
                <p className="text-lg font-semibold tabular-nums">{formatInr(reconciliation.unadjusted_on_account ?? 0)}</p>
                <p className="text-xs text-muted-foreground">Received but not allocated to a bill</p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">= Ledger balance</p>
                <p className="text-lg font-semibold tabular-nums">{formatInr(reconciliation.ledger_balance ?? 0)}</p>
                <p className="text-xs text-muted-foreground">Tally Balance Sheet, Sundry Debtors</p>
              </div>
            </div>
            {reconciliation.note && <p className="text-xs text-muted-foreground">{reconciliation.note}</p>}
          </CardContent>
        </Card>
      )}

      {/* Payables, with the parties the gap sits with. The owner asked
          for this list by name so the accountant can fix the
          allocations in Tally rather than hunt for them. */}
      {payablesRecon?.comparable && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Payables — what we owe</CardTitle>
            <CardDescription>{payablesRecon.reconciling_line}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <p className="text-xs text-muted-foreground">Headline (ledger balance)</p>
                <p className="text-lg font-semibold tabular-nums">{formatInr(payablesRecon.ledger_balance ?? 0)}</p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">Bill-wise pending</p>
                <p className="text-lg font-semibold tabular-nums">{formatInr(payablesRecon.bill_wise_total ?? 0)}</p>
                <p className="text-xs text-muted-foreground">{payablesDetail?.bill_count ?? 0} open bill(s)</p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">Difference to review</p>
                <p className="text-lg font-semibold tabular-nums">{formatInr(payablesRecon.unadjusted_on_account ?? 0)}</p>
              </div>
            </div>
            {payablesRecon.note && <p className="text-xs text-muted-foreground">{payablesRecon.note}</p>}
            {payablesGap.length > 0 && (
              <div>
                <p className="mb-1 text-sm font-medium">Top parties contributing to the difference</p>
                <p className="mb-2 text-xs text-muted-foreground">
                  For the accountant: these ledgers have open bills in the bill register that their ledger balance no
                  longer shows — most likely payments posted on account without being allocated against the bill.
                </p>
                <DataTable
                  rows={payablesGap.map((g: OutstandingGapParty) => ({
                    Party: fullNameTitleCase(g.party),
                    "Open bills": formatInr(g.bill_wise_pending),
                    "Ledger balance": g.ledger_found ? formatInr(g.ledger_balance ?? 0) : "Ledger not found",
                    "To review": g.gap === null ? "—" : formatInr(g.gap),
                  }))}
                />
              </div>
            )}
          </CardContent>
        </Card>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {/* Live-review fix — the highlighted tile used to be "OD Free",
            which is ₹0 here because no OD limit has ever been entered
            for this account (confirmed via the live API — not a bug);
            showing a real ₹0 as the ONE highlighted figure read as a
            fabricated/broken number. "Overdue > 30 days" is the most
            important real figure available without an OD limit — already
            computed above from the real aging buckets. */}
        <Reveal index={0}>
          <MetricCard
            label="Overdue (30+ days)"
            value={overdue30Plus}
            numericValue={overdue30Plus}
            formatValue={formatCompactInr}
            tone={overdue30Plus > 0 ? "danger" : "success"}
            highlight
          />
        </Reveal>
        <Reveal index={1}>
          {/* Live-review fix — od_limit is genuinely unset (0), not a
              real ₹0 limit; shown honestly instead of as if it were a
              real measured value. */}
          <MetricCard
            label="OD Limit"
            value={hasOdLimit ? data.od_limit : null}
            numericValue={hasOdLimit ? data.od_limit : undefined}
            formatValue={formatCompactInr}
            unavailableLabel="Not set"
          />
        </Reveal>
        <Reveal index={2}>
          <MetricCard
            label="Overdue Bills"
            value={data.overdue_count}
            numericValue={data.overdue_count}
            formatValue={(n) => n.toLocaleString("en-IN")}
            tone={(data.overdue_count ?? 0) > 0 ? "warning" : "success"}
          />
        </Reveal>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Reveal index={3}>
          <Card className="h-full">
            <CardContent className="p-5">
              <HeroStackCard
                eyebrow="Top overdue customer"
                title={data.top_outstanding[0] ? fullNameTitleCase(data.top_outstanding[0].client) : null}
                value={data.top_outstanding[0] ? formatInr(data.top_outstanding[0].amount) : undefined}
                moreLabel={data.top_outstanding.length > 1 ? `+${data.top_outstanding.length - 1} more in Top Outstanding` : null}
                href="#top-outstanding-clients"
                hrefLabel="See all top outstanding clients"
                emptyTitle="No outstanding balances"
                emptyDescription="No outstanding balances are currently on record."
              />
            </CardContent>
          </Card>
        </Reveal>

        <Reveal index={4}>
          <Card className="h-full">
            <CardHeader>
              <CardTitle>Credit Limit Used</CardTitle>
              {/* Live-review fix — was "Real OD utilization... this is
                  the real ratio this page already computes" (developer-
                  facing wording explaining its own data provenance); the
                  plain business meaning in one line. */}
              <CardDescription>Outstanding against the sanctioned OD limit.</CardDescription>
            </CardHeader>
            <CardContent>
              {/* Live-review fix — a 0% gauge reads as "fully free credit,"
                  the opposite of the truth (no limit has ever been set,
                  so this ratio cannot be computed at all); an honest
                  empty state replaces the gauge instead of a fabricated
                  0%. */}
              {hasOdLimit ? (
                <>
                  <AnimatedGauge
                    value={Math.min(100, data.od_pct ?? 0)}
                    label={<span className="font-display text-xl font-semibold text-foreground">{(data.od_pct ?? 0).toFixed(0)}%</span>}
                  />
                  <div className="mt-2 flex items-center justify-between text-xs text-muted-foreground">
                    <span>Limit {formatCompactInr(data.od_limit)}</span>
                    <span>Free {formatCompactInr(data.od_free)}</span>
                  </div>
                </>
              ) : (
                <p className="py-6 text-center text-sm italic text-muted-foreground">No OD limit is set for this account.</p>
              )}
            </CardContent>
          </Card>
        </Reveal>
      </div>

      {/* MASTER TASK v2, Part C — same real "needs attention" visual
          language as /dashboard, built from this page's own
          already-computed overdue-risk insight. */}
      <Reveal index={5}>
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">Needs attention</CardTitle>
            {/* Live-review fix — was "Real, computed from real overdue
                bills" (developer-facing wording); a plain, concrete
                number says the same thing honestly. */}
            <CardDescription>
              {data.overdue_count ?? 0} bill{data.overdue_count === 1 ? "" : "s"} overdue
              {(data.critical_count ?? 0) > 0 ? ` · ${data.critical_count} critical (>360 days)` : ""}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <AttentionList items={sortByUrgency(attentionItems)} />
          </CardContent>
        </Card>
      </Reveal>

      {/* Smart Features Phase 3 — Daily Status + Alerts, immediately visible */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between space-y-0">
          <div>
            <CardTitle>Daily Outstanding Status</CardTitle>
            <CardDescription>Derived from the existing worst-client-risk classification — no new threshold.</CardDescription>
          </div>
          {intelligence.data?.daily_status.status && intelligence.data.daily_status.status !== "DATA_NOT_AVAILABLE" && (
            <RiskBadge level={intelligence.data.daily_status.status.toLowerCase() as "low" | "medium" | "high" | "critical"} />
          )}
        </CardHeader>
        <CardContent>
          {intelligence.isLoading && <CardSkeleton />}
          {intelligence.isError && (
            <ErrorState description="Could not load Outstanding Intelligence." onRetry={() => intelligence.refetch()} />
          )}
          {intelligence.data && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center gap-2 text-sm">
                {intelligence.data.aging_reconciled === true && (
                  <>
                    <SourceBadge kind="REAL" />
                    <span className="text-muted-foreground">Aging buckets reconcile with the authoritative total.</span>
                  </>
                )}
                {intelligence.data.aging_reconciled === false && (
                  <>
                    <RiskBadge level="critical" />
                    <span className="font-medium text-danger">
                      DATA RECONCILIATION ERROR — aging buckets do not sum to the authoritative total (see alerts below).
                    </span>
                  </>
                )}
                {intelligence.data.aging_reconciled === null && (
                  <>
                    <SourceBadge kind="DATA NOT AVAILABLE" />
                    <span className="text-muted-foreground">Aging reconciliation status unavailable.</span>
                  </>
                )}
              </div>
              <OutstandingAlertsList alerts={intelligence.data.alerts} />
            </div>
          )}
        </CardContent>
      </Card>

      {role === "md" && (
        <Card>
          <CardHeader>
            <CardTitle>Compared With Previous Snapshot</CardTitle>
            <CardDescription>
              {comparison.data?.comparison.status === "AVAILABLE"
                ? `Compared with: ${formatLongDate(comparison.data.previous_snapshot_date)}`
                : "Historical outstanding comparison — md only."}
            </CardDescription>
          </CardHeader>
          <CardContent>
            {comparison.isLoading && <CardSkeleton />}
            {comparison.data?.comparison.status === "DATA_NOT_AVAILABLE" && (
              <p className="text-sm italic text-muted-foreground">
                {comparison.data.comparison.reason ?? "Historical trend will become available as more daily snapshots are collected."}
              </p>
            )}
            {comparison.data?.comparison.status === "AVAILABLE" && (
              <MetricComparisonTile
                label={`Outstanding — ${comparison.data.comparison.direction}`}
                comparison={comparison.data.comparison}
                formatValue={(v) => formatCompactInr(v)}
                higherIsBetter={false}
              />
            )}
          </CardContent>
        </Card>
      )}

      {(data.critical_amount ?? 0) > 0 && (
        <MetricCard
          label="Critical (>360 days)"
          value={formatCompactInr(data.critical_amount)}
          hint={`${data.critical_count} bill(s)`}
          tone="danger"
        />
      )}

      <Card>
        <CardHeader>
          <CardTitle>Aging Breakdown</CardTitle>
          <CardDescription>
                Pending amount by days-overdue bucket, from Tally&apos;s bill register. These sum to the bill-wise
                pending figure above, not to the headline — see &quot;How this reconciles&quot;.
              </CardDescription>
        </CardHeader>
        <CardContent>
          {aging.length === 0 ? (
            <p className="text-sm text-muted-foreground">No aging breakdown available in the current data.</p>
          ) : (
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={aging}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => formatCompactInr(Number(v))} />
                <Tooltip formatter={(v) => formatCompactInr(Number(v ?? 0))} />
                <Bar dataKey="value" fill="var(--accent)" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </CardContent>
      </Card>

      <Card id="top-outstanding-clients">
        <CardHeader>
          <CardTitle>Top Outstanding Clients</CardTitle>
          <CardDescription>The 10 clients with the largest pending balance.</CardDescription>
        </CardHeader>
        <CardContent>
          <DataTable rows={topOutstanding} emptyLabel="No outstanding balances found." />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Customer Intelligence</CardTitle>
          <CardDescription>
            Every customer with an outstanding balance — risk and collection priority reuse the existing deterministic
            classification.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {intelligence.isLoading && <CardSkeleton />}
          {intelligence.data && (
            <CustomerIntelligenceTable
              customers={intelligence.data.customers}
              onSelectCustomer={(client, totalOutstanding) => setSelectedCustomer({ client, totalOutstanding })}
            />
          )}
        </CardContent>
      </Card>

      {/* MD-priority reconciliation pass (2026-12-02) — payables
          (Sundry Creditors), the counterpart to the receivables table
          above. Ledger-level, current balance only; no ageing exists
          for payables (see types/outstanding-intelligence.ts's own
          Payables comment for why). */}
      {isMd && (
        <Card>
          <CardHeader>
            <CardTitle>Payables (Sundry Creditors)</CardTitle>
            <CardDescription>What this business owes its vendors, right now — current balance per vendor (no ageing exists for payables).</CardDescription>
          </CardHeader>
          <CardContent>
            {payables.isLoading && <CardSkeleton />}
            {payables.isError && <ErrorState description="Could not load payables." onRetry={() => payables.refetch()} />}
            {payables.data && (
              <>
                <div className="mb-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <MetricCard label="Total Payables" value={payables.data.total_payables != null ? formatCompactInr(payables.data.total_payables) : null} tone="warning" />
                  <MetricCard label="Vendors" value={payables.data.total_vendors} />
                </div>
                {/*
                  The headline is Tally's Balance Sheet Sundry Creditors total; the
                  per-vendor rows below sum to a different figure. Stating the
                  difference explicitly rather than showing two numbers that
                  silently disagree — the same reconciling-line rule the
                  receivables side already follows.
                */}
                {payables.data.total_payables == null && payables.data.total_payables_unavailable_reason && (
                  <p className="mb-3 text-xs text-muted-foreground">
                    Total not available: {payables.data.total_payables_unavailable_reason}
                  </p>
                )}
                {payables.data.total_payables != null
                  && payables.data.ledger_level_sum != null
                  && payables.data.ledger_level_difference != null
                  && Math.abs(payables.data.ledger_level_difference) >= 1 && (
                  <p className="mb-3 text-xs text-muted-foreground">
                    Vendor-wise balances {formatInr(payables.data.ledger_level_sum)} − unadjusted
                    on-account/advances {formatInr(payables.data.ledger_level_difference)} = Tally
                    Sundry Creditors {formatInr(payables.data.total_payables)}. The headline is
                    Tally&apos;s own Balance Sheet group total; the vendor rows are the detail.
                  </p>
                )}
                <DataTable
                  rows={payables.data.top_payables.map((r) => ({ Vendor: r.vendor, Amount: formatInr(r.amount) }))}
                  emptyLabel="No payables found."
                />
              </>
            )}
          </CardContent>
        </Card>
      )}

      {/* Phase 59 — Payment Collection Intelligence & Cash Flow Monitoring */}
      <Card>
        <CardHeader>
          <CardTitle>Near-term Cash Visibility</CardTitle>
          <CardDescription>
            Real outstanding bills bucketed by their recorded due date — the amount contractually due in each window, not a forecast or a
            prediction of collection.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {collectionDashboard.isLoading && <SectionSkeleton rows={3} />}
          {collectionDashboard.isError && (
            <ErrorState description="Could not load cash visibility." onRetry={() => collectionDashboard.refetch()} />
          )}
          {collectionDashboard.data && collectionDashboard.data.cash_visibility.status === "DATA_NOT_AVAILABLE" && (
            <p className="text-sm italic text-muted-foreground">
              {collectionDashboard.data.cash_visibility.reason ?? "No usable due-date data available."}
            </p>
          )}
          {collectionDashboard.data && collectionDashboard.data.cash_visibility.status === "AVAILABLE" && (
            <div className="space-y-2">
              <p className="text-xs text-muted-foreground">
                As of {collectionDashboard.data.cash_visibility.as_of} &middot; total scheduled:{" "}
                {formatInr(collectionDashboard.data.cash_visibility.total_scheduled_amount)}
              </p>
              <ul className="space-y-1">
                {collectionDashboard.data.cash_visibility.buckets.map((b) => (
                  <li key={b.label} className="flex items-center justify-between text-sm">
                    <span className="text-foreground">{b.label}</span>
                    <span className="tabular-nums text-muted-foreground">
                      {formatInr(b.amount)} ({b.bill_count} bill(s))
                    </span>
                  </li>
                ))}
              </ul>
              {collectionDashboard.data.cash_visibility.excluded_unknown_due_date.bill_count > 0 && (
                <p className="text-xs italic text-muted-foreground">
                  {collectionDashboard.data.cash_visibility.excluded_unknown_due_date.bill_count} bill(s) totalling{" "}
                  {formatInr(collectionDashboard.data.cash_visibility.excluded_unknown_due_date.amount)} have no recorded due date and are
                  excluded from the buckets above — never assumed due or not-due.
                </p>
              )}
              <p className="text-xs text-muted-foreground">{collectionDashboard.data.cash_visibility.data_authority_note}</p>
            </div>
          )}
          {collectionDashboard.data && (
            <p className="mt-3 border-t border-border pt-2 text-xs text-muted-foreground">
              Outstanding source freshness: {collectionDashboard.data.outstanding_freshness.status}
              {collectionDashboard.data.outstanding_freshness.last_checked_at &&
                ` (last checked ${formatDateTime(collectionDashboard.data.outstanding_freshness.last_checked_at)})`}
            </p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Collection Follow-up Tasks</CardTitle>
          <CardDescription>Internal tasks only — open a customer above (&ldquo;Receipts &amp; Follow-up&rdquo;) to create one.</CardDescription>
        </CardHeader>
        <CardContent>
          {collectionTasks.isLoading && <SectionSkeleton rows={3} />}
          {collectionTasks.isError && (
            <ErrorState description="Could not load collection follow-up tasks." onRetry={() => collectionTasks.refetch()} />
          )}
          {collectionTasks.data && collectionTasks.data.tasks.length === 0 && (
            <EmptyState icon={ClipboardList} title="No collection follow-up tasks yet" description="Open a customer above to create one." />
          )}
          {collectionTasks.data && collectionTasks.data.tasks.length > 0 && (
            <ul className="space-y-2">
              {collectionTasks.data.tasks.map((t) => (
                <CollectionTaskRow key={t.task_id} task={t} />
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      {/* MASTER TASK v3, Part 8 — Collections Agent, draft mode only.
          Allowed for every role that can reach this page (ACCOUNTS_ROLES
          is exactly md/desk3, the same gate draft-followups enforces
          server-side) — no extra isMd check needed. */}
      <CollectionFollowupDraftsCard />

      {/* MASTER TASK v4, Phase 2 — Payment Chaser. Allowed for every role
          that can reach this page (ACCOUNTS_ROLES, same md/desk3 gate) —
          approve/reject/dispute-flag controls inside are gated to md
          only, matching the real server-side RBAC exactly. */}
      <PaymentChaserCard />

      {isMd && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <RefreshCw className="size-4" /> Collection Sweep
            </CardTitle>
            <CardDescription>
              Runs the same idempotent collection-task sweep the hourly scheduler runs — never sends a customer-facing message.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Button size="sm" variant="outline" onClick={() => sweep.mutate()} disabled={sweep.isPending}>
              {sweep.isPending ? "Running…" : "Run Sweep Now"}
            </Button>
            {sweep.data && (
              <p className="mt-2 text-xs text-muted-foreground">
                {sweep.data.status === "completed"
                  ? `${sweep.data.tasks_created.length} task(s) created, ${sweep.data.notifications_sent.length} internal notification(s) sent.`
                  : `Skipped: ${sweep.data.reason}`}
              </p>
            )}
          </CardContent>
        </Card>
      )}

      {isMd && (
        <Card>
          <CardHeader>
            <CardTitle>Collection Configuration</CardTitle>
            <CardDescription>md-only. Automatic task creation is off by default and only ever creates internal tasks.</CardDescription>
          </CardHeader>
          <CardContent>
            {collectionDashboard.isLoading && <SectionSkeleton rows={2} />}
            {collectionDashboard.data && (
              <CollectionConfigForm
                key={collectionDashboard.data.config.updated_at ?? "initial"}
                autoTaskCreationEnabled={collectionDashboard.data.config.auto_task_creation_enabled}
                autoTaskMinRisk={collectionDashboard.data.config.auto_task_min_risk}
              />
            )}
          </CardContent>
        </Card>
      )}

      {selectedCustomer && (
        <CollectionDetailDialog
          clientName={selectedCustomer.client}
          customerKey={null}
          outstandingAmount={selectedCustomer.totalOutstanding}
          open={Boolean(selectedCustomer)}
          onOpenChange={(o) => !o && setSelectedCustomer(null)}
        />
      )}
    </div>
  );
}

function formatDateTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }).format(d);
}

export default function OutstandingPage() {
  return (
    <RequireRole allow={ACCOUNTS_ROLES}>
      <OutstandingContent />
    </RequireRole>
  );
}
