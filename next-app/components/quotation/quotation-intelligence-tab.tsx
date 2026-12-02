"use client";
import { AlertTriangle, FileWarning } from "lucide-react";
import { SectionSkeleton, ErrorState, EmptyState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { MetricCard } from "@/components/dashboard/metric-card";
import { DataTable } from "@/components/shared/data-table";
import { useQuotationIntelligenceSummary } from "@/hooks/use-quotation";
import { formatInr } from "@/lib/utils/format";

// Smart Features Phase 5 — Feature 7 (Quotation Intelligence Summary).
// Every figure is a direct reflection of quote_log.json (the same data the
// Past Quotations tab already shows) — no invented statuses. "Draft
// Quotations" is a real count since the 2026-12-02 save/edit rework added
// a genuine draft-save step (POST /save, PUT /{quote_no}/save).
export function QuotationIntelligenceTab() {
  const { data, isLoading, isError, refetch } = useQuotationIntelligenceSummary();

  if (isLoading) return <SectionSkeleton rows={4} />;
  if (isError || !data) return <ErrorState description="Could not load quotation intelligence." onRetry={() => refetch()} />;

  const recentRows = data.recent_quotations.map((q) => ({ "Quote No": q.quote_no, Client: q.client, Date: q.date, "Grand Total": formatInr(q.grand_total) }));

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <MetricCard label="Total Quotations" value={data.total_quotations} />
        <MetricCard label="Draft Quotations" value={data.draft_quotations.count} />
        <MetricCard
          label="Possible Duplicates"
          value={data.possible_duplicates.count}
          tone={data.possible_duplicates.count > 0 ? "warning" : "success"}
        />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Recent Quotations</CardTitle>
          <CardDescription>The 5 most recently generated quotations.</CardDescription>
        </CardHeader>
        <CardContent>
          <DataTable rows={recentRows} emptyLabel="No quotations recorded yet." />
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center gap-2 space-y-0">
          <FileWarning className="size-4 text-muted-foreground" />
          <div>
            <CardTitle>Possible Duplicate Quotations</CardTitle>
            <CardDescription>Same customer, same date, more than one quotation — advisory only, nothing is modified.</CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          {data.possible_duplicates.groups.length === 0 ? (
            <EmptyState icon={AlertTriangle} title="No possible duplicates found" />
          ) : (
            <ul className="space-y-2">
              {data.possible_duplicates.groups.map((g, i) => (
                <li key={i} className="rounded-[var(--radius-control)] border border-warning/30 bg-warning-soft p-3 text-sm text-warning">
                  <b>{g.client}</b> — {g.date} — {g.count} quotations: {g.quote_nos.join(", ")}
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
