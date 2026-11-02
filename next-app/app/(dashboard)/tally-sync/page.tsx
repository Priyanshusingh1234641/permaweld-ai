"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Button } from "@/components/ui/button";
import { CardSkeleton } from "@/components/shared/state-views";
import { MetricCard } from "@/components/dashboard/metric-card";
import { Reveal } from "@/components/motion/stagger";
import { TALLY_ROLES } from "@/lib/domain/roles";
import { useLiveSyncStatus, useLiveSyncTodaySummary, useRunLiveSyncMutation } from "@/hooks/use-live-sync";
import { formatCompactInr, formatInr, formatNumber } from "@/lib/utils/format";

// Port of web/src/pages/LiveSync.tsx ("Sync" in the approved nav) —
// md-only (server/src/routes/liveSync.routes.ts). Loads Tally Excel
// exports into the local SQLite database and generates freshness alerts
// — the sync ACTION itself is real and unchanged; this page only adds UI.
function TallySyncContent() {
  usePageHeader("Sync", "Loads Tally Excel exports into the local database and generates alerts");
  const status = useLiveSyncStatus();
  const summary = useLiveSyncTodaySummary();
  const sync = useRunLiveSyncMutation();

  return (
    // UI-match pass (app-wide sweep, batch 12) — same `.ai-workspace`
    // token scope as the other pages. Purely a token-cascade change;
    // the sync mutation and alert/freshness logic below are untouched.
    <div className="ai-workspace rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <Button onClick={() => sync.mutate()} disabled={sync.isPending} className="mb-4">
        {sync.isPending ? "Syncing…" : "Run Sync Now"}
      </Button>
      {sync.data && (
        <p className="mb-4 text-sm text-muted-foreground">
          {sync.data.status === "success" ? "Sync complete!" : `Sync error: ${sync.data.error}`}
        </p>
      )}
      {sync.isError && <p className="mb-4 text-sm text-danger">Sync failed — try again.</p>}

      {summary.isLoading && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <CardSkeleton key={i} variant="shimmer" />
          ))}
        </div>
      )}
      {summary.data && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
          <Reveal index={0}>
            <MetricCard label="Today's Revenue" value={formatCompactInr(summary.data.today_revenue)} numericValue={summary.data.today_revenue} formatValue={formatCompactInr} tone="success" />
          </Reveal>
          <Reveal index={1}>
            <MetricCard label="Today's Transactions" value={formatNumber(summary.data.today_txns ?? 0)} numericValue={summary.data.today_txns ?? 0} formatValue={formatNumber} />
          </Reveal>
          <Reveal index={2}>
            <MetricCard label="Total Outstanding" value={formatCompactInr(summary.data.total_outstanding)} numericValue={summary.data.total_outstanding} formatValue={formatCompactInr} tone="warning" />
          </Reveal>
          <Reveal index={3}>
            <MetricCard label="USD/INR" value={formatInr(summary.data.usd_inr)} numericValue={summary.data.usd_inr} formatValue={formatInr} />
          </Reveal>
        </div>
      )}

      {status.data && status.data.alerts.length > 0 && (
        <div className="mt-6">
          <h3 className="font-display mb-2 text-sm font-semibold text-foreground">
            Live Alerts ({status.data.critical_count} critical, {status.data.high_count} high)
          </h3>
          <div className="space-y-2">
            {status.data.alerts.map((a, i) => (
              <Reveal key={i} index={i}>
                <div className="rounded-[var(--radius-control)] border border-warning/40 bg-warning-soft px-4 py-2 text-sm text-foreground/80">
                  <span className="mr-2 rounded-full bg-surface px-2 py-0.5 text-xs font-semibold text-foreground">{a.priority}</span>
                  {a.message}
                </div>
              </Reveal>
            ))}
          </div>
        </div>
      )}

      {status.data?.sync_status?.files && (
        <div className="mt-6 grid grid-cols-1 gap-2 text-sm sm:grid-cols-3">
          {Object.entries(status.data.sync_status.files).map(([name, info]) => (
            <div key={name} className="rounded-[var(--radius-control)] border border-border p-3">
              {name}: <b className={info.exists ? (info.fresh ? "text-success" : "text-warning") : "text-danger"}>{info.exists ? `${info.age_hrs}h old` : "Missing"}</b>
            </div>
          ))}
        </div>
      )}
      <p className="mt-4 text-xs text-muted-foreground">Last sync: {status.data?.last_sync === "Never" ? "Never" : status.data?.last_sync}</p>
    </div>
  );
}

export default function TallySyncPage() {
  return (
    <RequireRole allow={TALLY_ROLES}>
      <TallySyncContent />
    </RequireRole>
  );
}
