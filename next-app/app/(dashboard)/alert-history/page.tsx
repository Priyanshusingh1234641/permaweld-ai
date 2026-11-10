"use client";
import * as React from "react";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { useAlertHistory } from "@/hooks/use-alert-history";
import { SectionSkeleton, ErrorState, EmptyState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { LifecycleRecordCard } from "@/components/alerts/lifecycle-record-card";
import { nativeSelectClass } from "@/components/shared/form-field";
import { recentlyReactivated } from "@/lib/domain/alert-lifecycle";
import { formatDateTime } from "@/lib/utils/format";
import { History } from "lucide-react";
import type { AlertLifecycleRecord, LifecycleCategory } from "@/types/alert-lifecycle";

const ALL_CATEGORIES: LifecycleCategory[] = ["outstanding", "stock", "smart_stock", "quotation", "sales", "automation", "data_accuracy"];
const ALL_SEVERITIES = ["CRITICAL", "HIGH", "MEDIUM", "LOW"] as const;
const CATEGORY_LABEL: Record<LifecycleCategory, string> = {
  outstanding: "Outstanding",
  stock: "Stock",
  smart_stock: "Smart Stock",
  quotation: "Quotation",
  sales: "Sales",
  automation: "Automation",
  data_accuracy: "Data Accuracy",
};

function LifecycleSection({ title, items }: { title: string; items: AlertLifecycleRecord[] }) {
  if (items.length === 0) return null;
  return (
    <section className="space-y-3">
      <h2 className="font-display text-sm font-semibold text-foreground">
        {title} ({items.length})
      </h2>
      <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
        {items.map((r) => (
          <LifecycleRecordCard key={r.alert_id} record={r} />
        ))}
      </div>
    </section>
  );
}

// Smart Features Phase 9 Part E — Alert History. Every section, filter,
// and field here is read directly from agent_core/alerts/
// alert_lifecycle_service.py's real, persisted response — nothing is
// fabricated, and no filter is offered for a field that isn't genuinely
// stored (severity/category/status/date-range only). See
// ALERT_HISTORY_DATA_MODEL.md.
export function AlertHistoryContent() {
  usePageHeader("Alert History", "Real, persisted alert lifecycle records — observed on a schedule, never fabricated or backfilled");
  const { data, isLoading, isError, refetch } = useAlertHistory();

  const [categoryFilter, setCategoryFilter] = React.useState<Set<LifecycleCategory>>(new Set(ALL_CATEGORIES));
  const [severityFilter, setSeverityFilter] = React.useState<Set<(typeof ALL_SEVERITIES)[number]>>(new Set(ALL_SEVERITIES));
  const [statusFilter, setStatusFilter] = React.useState<"all" | "active" | "resolved">("all");
  const [ackFilter, setAckFilter] = React.useState<"all" | "acknowledged" | "unacknowledged">("all");
  const [sinceDate, setSinceDate] = React.useState("");
  const [untilDate, setUntilDate] = React.useState("");

  if (isLoading) return <SectionSkeleton rows={6} />;
  if (isError || !data) return <ErrorState description="Could not load alert history from the backend." onRetry={() => refetch()} />;

  const { records, meta, observation_gaps } = data;

  // Day-one / fresh-activation state — never presented as broken or empty
  // by mistake, and never backfilled with invented prior history.
  if (meta.activation_date === null) {
    return (
      <EmptyState
        icon={History}
        title="History is currently being collected"
        description="The Alert Observation scheduler has not completed a first run yet. Once it does, this page will show real, persisted alert history starting from that exact moment — never fabricated or backfilled."
      />
    );
  }

  const visibleCategories = ALL_CATEGORIES.filter((c) => records.some((r) => r.category === c));

  const filtered = records.filter(
    (r) =>
      categoryFilter.has(r.category) &&
      severityFilter.has(r.severity) &&
      (statusFilter === "all" || (statusFilter === "active" ? r.status === "ACTIVE" : r.status === "RESOLVED")) &&
      (ackFilter === "all" || (ackFilter === "acknowledged" ? r.acknowledgement_status === "ACKNOWLEDGED" : r.acknowledgement_status === "ACTIVE")) &&
      (!sinceDate || new Date(r.first_seen_at) >= new Date(sinceDate)) &&
      (!untilDate || new Date(r.first_seen_at) <= new Date(`${untilDate}T23:59:59`))
  );

  const active = filtered.filter((r) => r.status === "ACTIVE" && r.acknowledgement_status !== "ACKNOWLEDGED");
  const acknowledged = filtered.filter((r) => r.acknowledgement_status === "ACKNOWLEDGED");
  const resolved = filtered.filter((r) => r.status === "RESOLVED");
  const reactivated = recentlyReactivated(filtered);

  function toggle<T>(set: Set<T>, value: T, setter: (s: Set<T>) => void) {
    const next = new Set(set);
    if (next.has(value)) next.delete(value);
    else next.add(value);
    setter(next);
  }

  return (
    // UI-match pass (app-wide sweep, batch 14) — same `.ai-workspace`
    // token scope as the other pages. Purely a token-cascade change;
    // the filter/lifecycle-grouping logic above is untouched.
    <div className="ai-workspace space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>History Started On {formatDateTime(meta.activation_date)}</CardTitle>
          <CardDescription>
            {meta.run_count} real observation{meta.run_count === 1 ? "" : "s"} recorded so far
            {meta.last_run_at ? ` · last run ${formatDateTime(meta.last_run_at)}` : ""}. Nothing before this date is shown — no prior
            history was fabricated or reconstructed.
          </CardDescription>
        </CardHeader>
      </Card>

      {observation_gaps.length > 0 && (
        <Card className="border-warning/40">
          <CardContent className="p-4">
            <p className="text-sm font-semibold text-foreground">Observation data incomplete</p>
            <p className="mt-1 text-xs text-muted-foreground">
              The scheduler missed {observation_gaps.length} expected observation window{observation_gaps.length === 1 ? "" : "s"}. Duration
              calculations spanning a gap may not reflect continuous activity — only what was genuinely observed before and after it.
            </p>
            <ul className="mt-2 space-y-1 text-xs text-muted-foreground">
              {observation_gaps.slice(-3).map((g, i) => (
                <li key={i}>
                  {formatDateTime(g.gap_start)} → {formatDateTime(g.gap_end)} ({Math.round(g.missed_minutes)} min gap)
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}

      {records.length === 0 ? (
        <EmptyState
          icon={History}
          title="No alerts observed for your role's categories yet"
          description="History collection is active, but no observation has yet found an alert in a category your role can see."
        />
      ) : (
        <>
          <div className="flex flex-wrap items-end gap-4 rounded-[var(--radius-card)] border border-border bg-surface p-4">
            <fieldset>
              <legend className="mb-1.5 text-xs font-medium text-muted-foreground">Category</legend>
              <div className="flex flex-wrap gap-3">
                {visibleCategories.map((c) => (
                  <label key={c} className="flex items-center gap-1.5 text-xs text-foreground">
                    <input type="checkbox" checked={categoryFilter.has(c)} onChange={() => toggle(categoryFilter, c, setCategoryFilter)} />
                    {CATEGORY_LABEL[c]}
                  </label>
                ))}
              </div>
            </fieldset>
            <fieldset>
              <legend className="mb-1.5 text-xs font-medium text-muted-foreground">Severity</legend>
              <div className="flex flex-wrap gap-3">
                {ALL_SEVERITIES.map((s) => (
                  <label key={s} className="flex items-center gap-1.5 text-xs text-foreground">
                    <input type="checkbox" checked={severityFilter.has(s)} onChange={() => toggle(severityFilter, s, setSeverityFilter)} />
                    {s}
                  </label>
                ))}
              </div>
            </fieldset>
            <label className="flex flex-col gap-1.5 text-xs font-medium text-muted-foreground">
              Status
              <select className={nativeSelectClass} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value as typeof statusFilter)}>
                <option value="all">All</option>
                <option value="active">Active only</option>
                <option value="resolved">Resolved only</option>
              </select>
            </label>
            <label className="flex flex-col gap-1.5 text-xs font-medium text-muted-foreground">
              Acknowledgement
              <select className={nativeSelectClass} value={ackFilter} onChange={(e) => setAckFilter(e.target.value as typeof ackFilter)}>
                <option value="all">All</option>
                <option value="acknowledged">Acknowledged only</option>
                <option value="unacknowledged">Unacknowledged only</option>
              </select>
            </label>
            <label className="flex flex-col gap-1.5 text-xs font-medium text-muted-foreground">
              First seen since
              <input type="date" className={nativeSelectClass} value={sinceDate} onChange={(e) => setSinceDate(e.target.value)} />
            </label>
            <label className="flex flex-col gap-1.5 text-xs font-medium text-muted-foreground">
              First seen until
              <input type="date" className={nativeSelectClass} value={untilDate} onChange={(e) => setUntilDate(e.target.value)} />
            </label>
          </div>

          <p className="text-xs text-muted-foreground">
            Showing {filtered.length} of {records.length} record(s).
          </p>

          {filtered.length === 0 ? (
            <EmptyState icon={History} title="No records match these filters" description="Adjust the filters above to see more records." />
          ) : (
            <>
              <LifecycleSection title="Active" items={active} />
              <LifecycleSection title="Acknowledged" items={acknowledged} />
              <LifecycleSection title="Recently Reactivated" items={reactivated} />
              <LifecycleSection title="Resolved" items={resolved} />
            </>
          )}
        </>
      )}
    </div>
  );
}

export default function AlertHistoryPage() {
  return (
    <RequireRole allow={["md", "desk1", "desk2", "desk3", "desk4"]}>
      <AlertHistoryContent />
    </RequireRole>
  );
}
