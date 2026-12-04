"use client";
import * as React from "react";
import { useSearchParams } from "next/navigation";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { CardSkeleton, ErrorState, EmptyState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { MetricCard } from "@/components/dashboard/metric-card";
import { DataTable } from "@/components/shared/data-table";
import { TALLY_ROLES } from "@/lib/domain/roles";
import { usePurchaseHistory } from "@/hooks/use-purchase-history";
import { formatInr, formatNumber } from "@/lib/utils/format";
import { Clock, HelpCircle, Inbox } from "lucide-react";
import { DataFreshnessBadge } from "@/components/shared/data-freshness-badge";

// Phase 77 — read-only Purchase History page, the missing UI destination
// Phase 76's own report flagged. Backend gate: requireRole("md") on
// server/src/routes/purchaseHistory.routes.ts, matching
// get_purchase_history's own md-only tool role gate and this page's own
// RequireRole below (TALLY_ROLES = ["md"]) — no new permission invented.
//
// "Purchase History" here means purchases MADE BY PERMAWELD FROM the
// selected supplier/party — real Tally Purchase vouchers, never
// relabeled as "what this party bought from Permaweld" (that is the
// sales side — Customer Lookup / Sales Intelligence instead). Only the
// fields the source actually has are shown: Voucher No, Date, Amount —
// deliberately no Product/Item/Quantity/Description column, because
// none exists in agent_core/tally_history/normalize.py's own real
// output (see get_purchase_history_for_party's own docstring).
export function PurchaseHistoryContent() {
  usePageHeader("Purchase History", "Purchases made by Permaweld from the selected supplier/party — real Tally Purchase vouchers only");

  // Phase 77 — OPEN_PURCHASE_HISTORY ui_action support: a "?party=<display_name>"
  // query param (built by lib/actions/action-registry.ts from a VERIFIED
  // identity's own display_name) pre-fills the party on arrival, same
  // pattern Phase 72's OPEN_CUSTOMER already established for
  // /customer-lookup's own ?customer= param. Read once on mount only —
  // never fights a later manual edit of the input below.
  const searchParams = useSearchParams();
  const [party, setParty] = React.useState(() => searchParams.get("party") ?? "");
  const [submitted, setSubmitted] = React.useState(() => searchParams.get("party") ?? "");

  const purchase = usePurchaseHistory(submitted || undefined);
  const data = purchase.data;

  return (
    // UI-match pass (app-wide sweep, batch 12) — same `.ai-workspace`
    // token scope as the other pages. Purely a token-cascade change;
    // the Phase 77 OPEN_PURCHASE_HISTORY pre-fill wiring above is
    // untouched.
    <div className="ai-workspace space-y-6 rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      {/* Added 2026-12-04 — freshness badge only: this page is a
          party-filtered lookup, not a period report (the real
          period-selector-driven purchases view is Live Tally's own
          Purchases tab). */}
      <DataFreshnessBadge />
      <Card>
        <CardHeader>
          <CardTitle>Find a party&apos;s purchase history</CardTitle>
        </CardHeader>
        <CardContent>
          <form
            className="flex max-w-md items-center gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              setSubmitted(party.trim());
            }}
          >
            <Input
              value={party}
              onChange={(e) => setParty(e.target.value)}
              placeholder="Party name, e.g. ABC Engineers"
            />
            <Button type="submit" disabled={!party.trim()}>
              View
            </Button>
          </form>
        </CardContent>
      </Card>

      {purchase.isLoading && <CardSkeleton />}
      {purchase.isError && <ErrorState description="Could not load purchase history." onRetry={() => purchase.refetch()} />}

      {data && data.status !== "OBSERVED" && (
        <EmptyState
          icon={data.status === "NOT_AVAILABLE" ? Inbox : HelpCircle}
          title={data.status === "NOT_AVAILABLE" ? "No purchase data available" : "Could not identify this party"}
          description={
            data.reason ??
            (data.status === "NOT_AVAILABLE"
              ? "No real Purchase vouchers are available yet for this party."
              : "Please enter the exact party name, or try a different spelling.")
          }
        />
      )}

      {data && data.status === "OBSERVED" && (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <MetricCard label="Party" value={data.display_name} />
            <MetricCard label="Total Purchase Amount" value={formatInr(data.total_purchase_amount ?? 0)} />
            <MetricCard label="Voucher Count" value={formatNumber(data.voucher_count ?? 0)} />
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Purchase Vouchers</CardTitle>
            </CardHeader>
            <CardContent>
              <DataTable
                rows={(data.vouchers ?? []).map((v) => ({
                  "Voucher No": v.voucher_no ?? "",
                  Date: v.date ?? "",
                  Amount: formatInr(v.amount ?? 0),
                }))}
                emptyLabel="No purchase vouchers to show."
              />
            </CardContent>
          </Card>

          <p className="text-xs text-muted-foreground">
            {data.last_tally_sync_at ? `Last synced from Tally: ${data.last_tally_sync_at}` : "Tally sync status unknown."}
          </p>
        </>
      )}
    </div>
  );
}

// Fix 4 (mislabeled "F4" in the task that requested this — the
// description was unambiguously F5 in reference/SYSTEM_TEST_REPORT.md;
// F4 there is an unrelated utils/stock_loader.py Excel-fallback crash),
// 2026-11-12 — `PurchaseHistoryContent` above calls GET
// /api/purchase-history/by-party, but BOTH backend routes it needs are
// unmounted: server/src/routes/purchaseHistory.routes.ts is written but
// never imported/`app.use()`'d in server/src/app.ts, and FastAPI's own
// fastapi_service/routers/purchase_history.py is likewise never
// registered in fastapi_service/main.py — confirmed dead at both
// layers, pre-existing (not introduced by this fix). Per this fix's own
// instruction: do NOT finish wiring it up now — show an honest "coming
// soon" placeholder instead of a page that silently 404s, and leave
// every file (this one included — PurchaseHistoryContent is kept,
// unused, for whoever finishes this) in place. See this fix's note in
// reference/SYSTEM_TEST_PROGRESS.md for exactly what two lines would
// wire it up.
function PurchaseHistoryComingSoon() {
  usePageHeader("Purchase History", "Purchases made by Permaweld from the selected supplier/party — real Tally Purchase vouchers only");
  return (
    <div className="ai-workspace space-y-6 rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <EmptyState
        icon={Clock}
        title="Coming soon"
        description="This page is still being wired up to real Tally purchase data and isn't available yet. Check back soon."
      />
    </div>
  );
}

export default function PurchaseHistoryPage() {
  return (
    <RequireRole allow={TALLY_ROLES}>
      <PurchaseHistoryComingSoon />
    </RequireRole>
  );
}
