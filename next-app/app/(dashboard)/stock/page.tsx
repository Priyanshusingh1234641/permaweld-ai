"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { MetricCard } from "@/components/dashboard/metric-card";
import { AttentionList, sortByUrgency, type AttentionItem } from "@/components/dashboard/attention-list";
import { Badge, SourceBadge, StockFreshnessBadge } from "@/components/ui/badge";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { STOCK_ROLES, SALES_ROLES } from "@/lib/domain/roles";
import { useStockSummary } from "@/hooks/use-stock";
import { useStockIntelligence } from "@/hooks/use-stock-intelligence";
import { useAuthStore } from "@/stores/auth-store";
import { formatNumber } from "@/lib/utils/format";
import { categoricalColor } from "@/lib/utils/chart-colors";
import { SalesImportPanel } from "@/components/stock/sales-import-panel";
import { DataFreshnessBadge } from "@/components/shared/data-freshness-badge";
import { DispatchLedgerPanel } from "@/components/stock/dispatch-ledger-panel";
import { StockManagerDispatchPanel } from "@/components/stock/stock-manager-dispatch-panel";
import { HeroStackCard } from "@/components/dashboard/hero-stack-card";
import { Reveal } from "@/components/motion/stagger";

// Port of web/src/pages/StockIntelligence.tsx — same 3 headline cards
// (Total Products, Low Stock, Out of Stock) and per-category balance
// breakdown with sub-categories. `total_value` is deliberately never
// rendered: utils/stock_loader.py::get_stock_summary() hardcodes it to 0
// (confirmed by reading the source this batch) and the legacy page never
// showed it either — showing a "₹0" here would misrepresent stock as
// worthless rather than "not computed by this source."
function StockOverview() {
  const { data, isLoading, isError, refetch } = useStockSummary();
  // Master task Part 2 — same real per-product stock_status data
  // /dashboard's own Low Stock Items tile already fetches (hooks/use-
  // stock-intelligence.ts) — reused here for the hero stack's real
  // low-stock product (e.g. an OMEGA/CTRL/TLV grade), never a fabricated
  // "top product."
  const stockIntel = useStockIntelligence();
  const lowStockProducts = (stockIntel.data?.products ?? []).filter(
    (p) => p.stock_status === "LOW STOCK" || p.stock_status === "CRITICAL STOCK"
  );
  const topLowStock = lowStockProducts[0];
  const attentionItems: AttentionItem[] = data
    ? [
        {
          id: "stock-risk",
          severity: data.out_of_stock > 0 ? "high" : lowStockProducts.length > 0 ? "medium" : "low",
          text:
            data.out_of_stock > 0
              ? `${data.out_of_stock} product(s) are completely out of stock — review the categories below for which ones.`
              : lowStockProducts.length > 0
                ? `${lowStockProducts.length} product(s) are low or critical, led by ${topLowStock?.product}.`
                : "No products are low or out of stock right now.",
          actionLabel: "Review",
          href: "/stock-intelligence",
        },
      ]
    : [];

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
        {data.quantity_freshness ? (
          <StockFreshnessBadge status={data.quantity_freshness.status} label={data.quantity_freshness.label} />
        ) : (
          <p className="text-xs text-muted-foreground">
            Live from the stock workbook (`data/stock/*.xlsx`) — as fresh as the last export.
          </p>
        )}
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <Reveal index={0}>
          <MetricCard label="Total Products" value={data.total_products} numericValue={data.total_products} formatValue={formatNumber} tone="success" highlight />
        </Reveal>
        <Reveal index={1}>
          <MetricCard label="Low Stock" value={data.low_stock} numericValue={data.low_stock} formatValue={formatNumber} hint="products" tone="warning" />
        </Reveal>
        <Reveal index={2}>
          <MetricCard
            label="Out of Stock"
            value={data.out_of_stock}
            numericValue={data.out_of_stock}
            formatValue={formatNumber}
            hint="products"
            tone={data.out_of_stock > 0 ? "danger" : "success"}
          />
        </Reveal>
      </div>

      <Reveal index={3}>
        <Card>
          <CardContent className="p-5">
            <HeroStackCard
              eyebrow="Lowest stock level"
              title={topLowStock?.product ?? null}
              subtitle={topLowStock?.category ?? undefined}
              value={topLowStock ? `${formatNumber(topLowStock.current_stock ?? 0)} ${topLowStock.unit ?? "units"}` : undefined}
              badge={topLowStock ? <Badge variant={topLowStock.stock_status === "CRITICAL STOCK" ? "danger" : "warning"}>{topLowStock.stock_status}</Badge> : undefined}
              moreLabel={lowStockProducts.length > 1 ? `+${lowStockProducts.length - 1} more low/critical` : null}
              href="/stock-intelligence"
              hrefLabel="Open Stock Intelligence"
              emptyTitle="No low or critical stock"
              emptyDescription="Every product is at a healthy stock level right now."
            />
          </CardContent>
        </Card>
      </Reveal>

      {/* MASTER TASK v2, Part C — same real "needs attention" visual
          language as /dashboard, built from this page's own
          already-computed stock-risk insight. */}
      <Reveal index={4}>
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">Needs attention</CardTitle>
            {/* Live-review fix — was "Real, computed from real stock
                levels" (developer-facing wording); a plain, concrete
                number says the same thing honestly. */}
            <CardDescription>
              {data.low_stock} low · {data.out_of_stock} out of stock, of {formatNumber(data.total_products)} products
            </CardDescription>
          </CardHeader>
          <CardContent>
            <AttentionList items={sortByUrgency(attentionItems)} />
          </CardContent>
        </Card>
      </Reveal>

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
  // MASTER TASK v2, Part A.3 — TopBar now renders the real greeting +
  // role + AI search + bell + avatar header row itself (greeting=true);
  // this page no longer renders its own duplicate DeskPageHeader.
  usePageHeader("Stock", "Live product balances, and Sales/Dispatch import", true);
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
      // Visual review pass — dashboard-canvas, not bg-background (a
      // leftover lavender from a different, older scope); no padding/
      // rounding here — <main> already provides it.
      <div className="ai-workspace dashboard-canvas">
        <StockOverview />
      </div>
    );
  }

  return (
    <div className="ai-workspace dashboard-canvas">
      {/* Added 2026-12-04 — freshness badge only, no period selector:
          stock is a current-balance snapshot (Tally's own $ClosingBalance
          has no "as of a past date" concept). */}
      <div className="mb-4">
        <DataFreshnessBadge />
      </div>
      <Tabs defaultValue="overview">
        <TabsList>
          <TabsTrigger value="overview">Overview</TabsTrigger>
          {canImportSales && <TabsTrigger value="sales">Sales</TabsTrigger>}
          {canConfirmDispatch && <TabsTrigger value="dispatch-review">Dispatch Review</TabsTrigger>}
          {canConfirmDispatch && <TabsTrigger value="daily-report">Daily Report</TabsTrigger>}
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
        {canConfirmDispatch && (
          <TabsContent value="daily-report">
            <StockManagerDispatchPanel />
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
