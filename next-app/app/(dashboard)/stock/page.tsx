"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { Card, CardContent } from "@/components/ui/card";
import { MetricCard } from "@/components/dashboard/metric-card";
import { SourceBadge } from "@/components/ui/badge";
import { STOCK_ROLES } from "@/lib/domain/roles";
import { useStockSummary } from "@/hooks/use-stock";
import { formatNumber } from "@/lib/utils/format";
import { categoricalColor } from "@/lib/utils/chart-colors";

// Port of web/src/pages/StockIntelligence.tsx — same 3 headline cards
// (Total Products, Low Stock, Out of Stock) and per-category balance
// breakdown with sub-categories. `total_value` is deliberately never
// rendered: utils/stock_loader.py::get_stock_summary() hardcodes it to 0
// (confirmed by reading the source this batch) and the legacy page never
// showed it either — showing a "₹0" here would misrepresent stock as
// worthless rather than "not computed by this source."
function StockOverviewContent() {
  usePageHeader("Stock Overview", "Live product balances across all categories");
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

export default function StockPage() {
  return (
    <RequireRole allow={STOCK_ROLES}>
      <StockOverviewContent />
    </RequireRole>
  );
}
