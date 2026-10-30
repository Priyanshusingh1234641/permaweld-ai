"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { Card, CardContent } from "@/components/ui/card";
import { MetricCard } from "@/components/dashboard/metric-card";
import { SourceBadge } from "@/components/ui/badge";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { STOCK_ROLES, SALES_ROLES } from "@/lib/domain/roles";
import { useStockSummary } from "@/hooks/use-stock";
import { useAuthStore } from "@/stores/auth-store";
import { formatNumber } from "@/lib/utils/format";
import { categoricalColor } from "@/lib/utils/chart-colors";
import { SalesImportPanel } from "@/components/stock/sales-import-panel";
import { DispatchLedgerPanel } from "@/components/stock/dispatch-ledger-panel";

// Port of web/src/pages/StockIntelligence.tsx — same 3 headline cards
// (Total Products, Low Stock, Out of Stock) and per-category balance
// breakdown with sub-categories. `total_value` is deliberately never
// rendered: utils/stock_loader.py::get_stock_summary() hardcodes it to 0
// (confirmed by reading the source this batch) and the legacy page never
// showed it either — showing a "₹0" here would misrepresent stock as
// worthless rather than "not computed by this source."
function StockOverview() {
  const { data, isLoading, isError, refetch } = useStockSummary();

  if (isLoading) {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        {Array.from({ length: 3 }).map((_, i) => (
          <CardSkeleton key={i} />
        ))}
      </div>
    );
  }
  if (isError || !data) return <ErrorState description="Could not load stock data." onRetry={() => refetch()} />;

  const categories = Object.entries(data.categories);

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-2">
        <SourceBadge kind="REAL" />
        <p className="text-xs text-muted-foreground">
          Live from the stock workbook (`data/stock/*.xlsx`) — as fresh as the last export.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <MetricCard label="Total Products" value={formatNumber(data.total_products)} tone="success" />
        <MetricCard label="Low Stock" value={`${data.low_stock} products`} tone="warning" />
        <MetricCard label="Out of Stock" value={`${data.out_of_stock} products`} tone={data.out_of_stock > 0 ? "danger" : "success"} />
      </div>

      {categories.length === 0 ? (
        <p className="text-sm text-muted-foreground">No category data available.</p>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {categories.map(([cat, info], i) => (
            <Card key={cat} style={{ borderLeftColor: categoricalColor(i), borderLeftWidth: 4 }}>
              <CardContent className="p-5">
                <div className="flex items-center justify-between">
                  <h3 className="font-display text-base font-semibold text-foreground">{cat}</h3>
                  <span className="text-xs text-muted-foreground">{info.count} products</span>
                </div>
                <p className="tabular-nums mt-2 text-2xl font-semibold text-foreground">{formatNumber(info.total_bal)} units</p>
                {info.out_of_stock > 0 && <p className="mt-1 text-xs font-medium text-danger">{info.out_of_stock} out of stock</p>}
                {Object.keys(info.sub_categories).length > 0 && (
                  <div className="mt-3 space-y-1">
                    {Object.entries(info.sub_categories).map(([sc, sub]) => (
                      <div key={sc} className="flex justify-between text-xs text-muted-foreground">
                        <span>{sc}</span>
                        <span className="tabular-nums">
                          {sub.count} items · {formatNumber(sub.balance)} units
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

// Phase 98 — "Sales" tab added alongside the existing Stock Overview for
// the new "Import Sales/Dispatch Excel" workflow. Gated separately from
// the page's own STOCK_ROLES: this tab's import writes the same kind of
// record POST /data-entry/sales already does, so it needs that SAME
// authority (SALES_ROLES = md, desk1) — a desk4 (Stock Manager) can still
// see Stock Overview as before, but does not get sales-writing authority
// just because this tab's entry point lives on the Stock page. Enforced
// again, independently, on the backend (server/src/routes/
// dataEntry.routes.ts's requireRole("md","desk1") on the import routes
// themselves) — this frontend gate is a UX convenience, never the real
// permission boundary.
function StockContent() {
  usePageHeader("Stock", "Live product balances, and Sales/Dispatch import");
  const role = useAuthStore((s) => s.user?.role);
  const canImportSales = role !== undefined && (SALES_ROLES as readonly string[]).includes(role);
  // Confirming a dispatch is a stock-write action — gated to STOCK_ROLES
  // (md/desk4), the same authority the pre-existing manual POST
  // /stock/dispatch already requires, NOT the Sales tab's SALES_ROLES
  // (md/desk1). A desk1 user can import sales rows but cannot confirm
  // the resulting dispatch candidates — enforced again, independently,
  // on the backend (server/src/routes/stock.routes.ts).
  const canConfirmDispatch = role !== undefined && (STOCK_ROLES as readonly string[]).includes(role);

  // UI-match pass (app-wide rollout, batch 6) — same `.ai-workspace`
  // token scope as the other named pages, applied once here so it
  // covers both the plain-overview branch and the Phase 98 tabbed
  // branch below. Purely a token-cascade change; the Phase 98
  // role-gating logic above is untouched.
  if (!canImportSales && !canConfirmDispatch) {
    return (
      <div className="ai-workspace rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
        <StockOverview />
      </div>
    );
  }

  return (
    <div className="ai-workspace rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <Tabs defaultValue="overview">
        <TabsList>
          <TabsTrigger value="overview">Overview</TabsTrigger>
          {canImportSales && <TabsTrigger value="sales">Sales</TabsTrigger>}
          {canConfirmDispatch && <TabsTrigger value="dispatch-review">Dispatch Review</TabsTrigger>}
        </TabsList>
        <TabsContent value="overview">
          <StockOverview />
        </TabsContent>
        {canImportSales && (
          <TabsContent value="sales">
            <SalesImportPanel />
          </TabsContent>
        )}
        {canConfirmDispatch && (
          <TabsContent value="dispatch-review">
            <DispatchLedgerPanel />
          </TabsContent>
        )}
      </Tabs>
    </div>
  );
}

// Phase 98 — real, confirmed gating issue found while testing: STOCK_ROLES
// alone (md, desk4) does not include desk1, so a Sales Team user could
// never even reach this page, making the new Sales tab (explicitly their
// feature — SALES_ROLES gates the import action itself) completely
// unreachable for its intended primary user. The page-level gate is
// widened to admit desk1 too — Stock Overview itself is read-only
// category/count data, so this only grants desk1 the ability to VIEW
// those same numbers md/desk4 already see, never any new write
// authority (the import action keeps its own, separate, stricter
// SALES_ROLES check both here and on the backend).
const STOCK_PAGE_ROLES = Array.from(new Set([...STOCK_ROLES, ...SALES_ROLES]));

export default function StockPage() {
  return (
    <RequireRole allow={STOCK_PAGE_ROLES}>
      <StockContent />
    </RequireRole>
  );
}
