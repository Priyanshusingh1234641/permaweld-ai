"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { DataTable } from "@/components/shared/data-table";
import { MetricCard } from "@/components/dashboard/metric-card";
import { SourceBadge } from "@/components/ui/badge";
import { Reveal } from "@/components/motion/stagger";
import { STOCK_ROLES } from "@/lib/domain/roles";
import { useDispatchLog } from "@/hooks/use-stock";

// New page — the migration audit found a real API
// (GET /api/stock/dispatch-log) with no dedicated web/ page and, until
// this batch, no Express pass-through to reach it at all (see
// BATCH4_COMPLETION_REPORT.md's "Stock Movement verification" section for
// the full before-building checklist: verified the API, verified real
// data — 115 genuine dispatch/delivery events — verified permissions,
// verified what the data represents).
//
// This is REAL, per-event dispatch data parsed from the stock workbook's
// own "Billing & Dispatch" sheet (utils/stock_loader.py) — every row is
// an actual shipment (invoice, customer, courier, docket, delivery
// status). It is NOT the same thing as Import Planning's `velocity_score`
// (a stock-VALUE heuristic, not real movement) — this page is the
// genuine movement ledger that field should never be confused with.
function StockMovementContent() {
  usePageHeader("Stock Movement", "Real dispatch and delivery events from the stock workbook");
  const { data, isLoading, isError, refetch } = useDispatchLog();

  if (isLoading) return <SectionSkeleton rows={6} variant="shimmer" />;
  if (isError || !data) return <ErrorState description="Could not load stock movement data." onRetry={() => refetch()} />;

  const rows = data.rows;
  const delivered = rows.filter((r) => (r.remarks ?? "").toLowerCase().includes("deliverd") || (r.remarks ?? "").toLowerCase().includes("delivered")).length;
  const inTransit = rows.length - delivered;

  const displayRows = rows.map((r) => ({
    "Inv No": r.inv_no,
    Date: r.inv_date ? r.inv_date.slice(0, 10) : "—",
    Customer: r.customer,
    Product: r.product,
    Qty: r.qty_display || r.qty,
    "Delivery Place": r.delivery_place,
    Courier: r.courier,
    "Docket No": r.dkt_no,
    "Delivery Date": r.delivery_date ?? "In transit",
    Status: r.remarks || "Pending",
  }));

  return (
    // UI-match pass (app-wide rollout, batch 6) — same `.ai-workspace`
    // token scope as the other named pages. Purely a token-cascade
    // change; dispatch-log data below is untouched.
    <div className="ai-workspace space-y-6 rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <div className="flex items-center gap-2">
        <SourceBadge kind="REAL" />
        <p className="text-xs text-muted-foreground">
          Real per-event data from the stock workbook&apos;s &quot;Billing &amp; Dispatch&quot; sheet — as fresh as the last export, not a live feed.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Reveal index={0}>
          <MetricCard label="Total Dispatches" value={rows.length} numericValue={rows.length} />
        </Reveal>
        <Reveal index={1}>
          <MetricCard label="Delivered" value={delivered} numericValue={delivered} tone="success" />
        </Reveal>
        <Reveal index={2}>
          <MetricCard label="In Transit / Pending" value={inTransit} numericValue={inTransit} tone={inTransit > 0 ? "warning" : "success"} />
        </Reveal>
      </div>

      <Reveal index={3}>
        <DataTable rows={displayRows} searchable emptyLabel="No dispatch records found." />
      </Reveal>
    </div>
  );
}

export default function StockMovementPage() {
  return (
    <RequireRole allow={STOCK_ROLES}>
      <StockMovementContent />
    </RequireRole>
  );
}
