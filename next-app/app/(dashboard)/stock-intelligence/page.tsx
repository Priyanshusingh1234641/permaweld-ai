"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { MetricComparisonTile } from "@/components/dashboard/metric-comparison-tile";
import { StockHealthSummaryCard } from "@/components/stock/stock-health-summary-card";
import { StockAlertsList } from "@/components/stock/stock-alerts-list";
import { ProductStockTable } from "@/components/stock/product-stock-table";
import { StockReconciliationTable } from "@/components/stock/stock-reconciliation-table";
import { StockReorderRecommendationsCard } from "@/components/stock/stock-reorder-recommendations-card";
import { DispatchTrendsCard } from "@/components/stock/dispatch-trends-card";
import { SmartStockCalculatorCard } from "@/components/stock/smart-stock-calculator-card";
import { STOCK_ROLES } from "@/lib/domain/roles";
import { useDispatchConsumptionTrends, useStockComparison, useStockIntelligence } from "@/hooks/use-stock-intelligence";
import { useSmartStockReport } from "@/hooks/use-smart-stock";
import { formatLongDate, formatNumber } from "@/lib/utils/format";

// Smart Features Phase 4 — Smart Stock Intelligence. Composes InventoryAgent
// (unmodified) with the new agent_core/stock_intelligence/ package. Every
// figure is REAL, HEURISTIC, STALE, or DATA NOT AVAILABLE, labeled as such
// — see SMART_STOCK_INTELLIGENCE_ARCHITECTURE.md and
// STOCK_DATA_AUTHORITY_REPORT.md for the full source audit.
export function StockIntelligenceContent() {
  usePageHeader("Stock Intelligence", "Management-level stock health, movement, and reconciliation — real data only");
  const intelligence = useStockIntelligence();
  const comparison = useStockComparison();
  const dispatchTrends = useDispatchConsumptionTrends();
  const smartStock = useSmartStockReport();

  if (intelligence.isLoading) return <CardSkeleton />;
  if (intelligence.isError || !intelligence.data) {
    return <ErrorState description="Could not load Smart Stock Intelligence." onRetry={() => intelligence.refetch()} />;
  }

  const data = intelligence.data;

  return (
    // UI-match pass (app-wide rollout, batch 6) — same `.ai-workspace`
    // token scope as the other named pages. Purely a token-cascade
    // change; every tab's real/heuristic/stale data labeling and logic
    // below is untouched.
    <div className="ai-workspace">
    <Tabs defaultValue="overview">
      <TabsList>
        <TabsTrigger value="overview">Overview</TabsTrigger>
        <TabsTrigger value="products">Products</TabsTrigger>
        <TabsTrigger value="reconciliation">Reconciliation</TabsTrigger>
        <TabsTrigger value="dispatch-trends">Consumption Trends</TabsTrigger>
        <TabsTrigger value="history">Historical Comparison</TabsTrigger>
        <TabsTrigger value="smart-stock-calculator">Smart Stock Calculator</TabsTrigger>
      </TabsList>

      <TabsContent value="overview">
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Stock Health Summary</CardTitle>
              <CardDescription>Every count below is a direct aggregation of the real, per-product stock table — no fabricated statistics.</CardDescription>
            </CardHeader>
            <CardContent>
              <StockHealthSummaryCard summary={data.health_summary} />
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Alerts</CardTitle>
              <CardDescription>Read-only — reused from existing findings and this page&rsquo;s own reconciliation check.</CardDescription>
            </CardHeader>
            <CardContent>
              <StockAlertsList alerts={data.alerts} />
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Reorder Candidates</CardTitle>
              <CardDescription>
                Read-only candidate list, never a purchase order — nothing here creates a purchase, a Tally entry, or a
                supplier order.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <StockReorderRecommendationsCard data={data.reorder_recommendations} />
            </CardContent>
          </Card>
        </div>
      </TabsContent>

      <TabsContent value="products">
        <Card>
          <CardHeader>
            <CardTitle>Product-wise Stock</CardTitle>
            <CardDescription>{data.data_authority_note}</CardDescription>
          </CardHeader>
          <CardContent>
            <ProductStockTable products={data.products} />
          </CardContent>
        </Card>
      </TabsContent>

      <TabsContent value="reconciliation">
        <Card>
          <CardHeader>
            <CardTitle>Stock Reconciliation</CardTitle>
            <CardDescription>Expected Stock (Opening − Verified Dispatched) vs. Actual Current Stock — a check only, never a correction.</CardDescription>
          </CardHeader>
          <CardContent>
            <StockReconciliationTable reconciliation={data.reconciliation} />
          </CardContent>
        </Card>
      </TabsContent>

      <TabsContent value="dispatch-trends">
        <Card>
          <CardHeader>
            <CardTitle>Dispatch Consumption Trends</CardTitle>
            <CardDescription>Read-only. A fixed historical window from the real Dispatch Log — not a live/current trend.</CardDescription>
          </CardHeader>
          <CardContent>
            {dispatchTrends.isLoading && <CardSkeleton />}
            {dispatchTrends.isError && (
              <ErrorState description="Could not load Dispatch Consumption Trends." onRetry={() => dispatchTrends.refetch()} />
            )}
            {dispatchTrends.data && <DispatchTrendsCard data={dispatchTrends.data} />}
          </CardContent>
        </Card>
      </TabsContent>

      <TabsContent value="history">
        {/* Dashboard 3D/motion redesign — hoverLift="shadow": contains a
            real data table further down; shadow-only hover avoids a 6px
            lift visibly jumping table rows. */}
        <Card hoverLift="shadow">
          <CardHeader>
            <CardTitle>Stock Change Since Previous Snapshot</CardTitle>
            <CardDescription>
              {comparison.data?.per_product.status === "AVAILABLE" || comparison.data?.aggregate.low_stock.status === "AVAILABLE"
                ? `Compared with: ${formatLongDate(comparison.data.previous_snapshot_date)}`
                : "Historical stock comparison — real captured snapshots only."}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            {comparison.isLoading && <CardSkeleton />}

            {comparison.data && (
              <>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <MetricComparisonTile
                    label="Low Stock Change"
                    comparison={comparison.data.aggregate.low_stock}
                    formatValue={(v) => formatNumber(v)}
                    higherIsBetter={false}
                  />
                  <MetricComparisonTile
                    label="Out of Stock Change"
                    comparison={comparison.data.aggregate.out_of_stock}
                    formatValue={(v) => formatNumber(v)}
                    higherIsBetter={false}
                  />
                </div>

                <div>
                  <p className="mb-2 text-sm font-semibold text-foreground">Per-Product Change</p>
                  {comparison.data.per_product.status === "DATA_NOT_AVAILABLE" ? (
                    <p className="text-sm italic text-muted-foreground">
                      {comparison.data.per_product.reason ?? "Historical trend will become available as more daily snapshots are collected."}
                    </p>
                  ) : (
                    <div className="space-y-3">
                      <div className="grid grid-cols-2 gap-3">
                        <p className="text-sm text-foreground">
                          <span className="font-semibold text-success">{comparison.data.per_product.products_increased_count}</span> product(s) increased
                        </p>
                        <p className="text-sm text-foreground">
                          <span className="font-semibold text-danger">{comparison.data.per_product.products_decreased_count}</span> product(s) decreased
                        </p>
                      </div>
                      {comparison.data.per_product.major_changes.length > 0 && (
                        <div className="overflow-x-auto">
                          <table className="w-full text-sm">
                            <thead>
                              <tr className="border-b border-border text-left text-xs tracking-wide text-muted-foreground">
                                <th className="py-2 pr-3">Product</th>
                                <th className="py-2 pr-3">Previous</th>
                                <th className="py-2 pr-3">Current</th>
                                <th className="py-2 pr-3">Change</th>
                              </tr>
                            </thead>
                            <tbody>
                              {comparison.data.per_product.major_changes.map((c) => (
                                <tr key={c.product} className="border-b border-border/60 last:border-0">
                                  <td className="py-2 pr-3 font-medium text-foreground">{c.product}</td>
                                  <td className="py-2 pr-3 tabular-nums text-muted-foreground">{formatNumber(c.previous_stock)}</td>
                                  <td className="py-2 pr-3 tabular-nums text-foreground">{formatNumber(c.current_stock)}</td>
                                  <td className={`py-2 pr-3 tabular-nums ${c.change > 0 ? "text-success" : "text-danger"}`}>
                                    {c.change > 0 ? "+" : ""}
                                    {formatNumber(c.change)}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </>
            )}
          </CardContent>
        </Card>
      </TabsContent>

      <TabsContent value="smart-stock-calculator">
        <Card>
          <CardHeader>
            <CardTitle>Smart Stock Calculator</CardTitle>
            <CardDescription>
              Days of cover, reorder point/quantity, and seasonality — Tally-based, physical items only (service
              items excluded). Lead time and pending-order data limitations are stated below, never hidden.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {smartStock.isLoading && <CardSkeleton />}
            {smartStock.isError && (
              <ErrorState description="Could not load the Smart Stock Calculator." onRetry={() => smartStock.refetch()} />
            )}
            {smartStock.data && <SmartStockCalculatorCard plan={smartStock.data} />}
          </CardContent>
        </Card>
      </TabsContent>
    </Tabs>
    </div>
  );
}

export default function StockIntelligencePage() {
  return (
    <RequireRole allow={STOCK_ROLES}>
      <StockIntelligenceContent />
    </RequireRole>
  );
}
