"use client";
import * as React from "react";
import type { StockProductRow } from "@/types/stock-intelligence";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { EmptyState } from "@/components/shared/state-views";
import { nativeSelectClass } from "@/components/shared/form-field";
import { formatNumber } from "@/lib/utils/format";
import { Package } from "lucide-react";
import { cn } from "@/lib/utils/cn";

type SortKey = "stock_asc" | "stock_desc" | "category" | "product";

const STATUS_VARIANT: Record<string, "success" | "warning" | "danger" | "neutral"> = {
  HEALTHY: "success",
  "LOW STOCK": "warning",
  "CRITICAL STOCK": "danger",
  "DATA UNAVAILABLE": "neutral",
};

const MOVEMENT_VARIANT: Record<string, "success" | "warning" | "info" | "neutral"> = {
  "FAST MOVING": "success",
  NORMAL: "info",
  "NO RECENT MOVEMENT": "warning",
  "DATA NOT AVAILABLE": "neutral",
};

// Smart Features Phase 4. Every row here is a StockProductRow the backend
// already computed (agent_core/stock_intelligence/product_intelligence.py)
// — this component only filters/re-sorts the same real array client-side;
// it never recalculates stock, opening, dispatched, status, or movement.
export function ProductStockTable({ products }: { products: StockProductRow[] }) {
  const [sortKey, setSortKey] = React.useState<SortKey>("stock_asc");
  const [search, setSearch] = React.useState("");

  if (products.length === 0) {
    return <EmptyState icon={Package} title="No products found" />;
  }

  const filtered = search
    ? products.filter((p) => p.product.toLowerCase().includes(search.toLowerCase()) || (p.category ?? "").toLowerCase().includes(search.toLowerCase()))
    : products;

  const sorted = [...filtered].sort((a, b) => {
    switch (sortKey) {
      case "stock_desc":
        return (b.current_stock ?? -Infinity) - (a.current_stock ?? -Infinity);
      case "category":
        return (a.category ?? "").localeCompare(b.category ?? "") || a.product.localeCompare(b.product);
      case "product":
        return a.product.localeCompare(b.product);
      case "stock_asc":
      default:
        return (a.current_stock ?? Infinity) - (b.current_stock ?? Infinity);
    }
  });

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <Input placeholder="Search product or category…" value={search} onChange={(e) => setSearch(e.target.value)} className="max-w-xs" />
        <label className="flex items-center gap-2 text-xs text-muted-foreground">
          Sort by
          <select className={nativeSelectClass} value={sortKey} onChange={(e) => setSortKey(e.target.value as SortKey)}>
            <option value="stock_asc">Lowest Stock First</option>
            <option value="stock_desc">Highest Stock First</option>
            <option value="category">Category</option>
            <option value="product">Product Name</option>
          </select>
        </label>
      </div>
      <p className="mb-2 text-xs text-muted-foreground">
        Showing {sorted.length} of {products.length} product(s).
      </p>

      <div className="max-h-[480px] overflow-auto">
        <table className="w-full text-sm">
          <thead className="sticky top-0 bg-surface">
            <tr className="border-b border-border text-left text-xs uppercase tracking-wide text-muted-foreground">
              <th className="py-2 pr-3">Product</th>
              <th className="py-2 pr-3">Pack</th>
              <th className="py-2 pr-3">Category</th>
              <th className="py-2 pr-3">Current Stock</th>
              <th className="py-2 pr-3">Opening</th>
              <th className="py-2 pr-3">Dispatched</th>
              <th className="py-2 pr-3">Status</th>
              <th className="py-2 pr-3">Movement</th>
            </tr>
          </thead>
          <tbody>
            {/* Live-review fix — the same product name can legitimately
                appear more than once here (distinct pack-size SKUs, e.g.
                "Magna 405" at 4 KGS vs 2 KGS — confirmed real, not a data
                bug: see the Dev Overlay fix report). Keying by product
                name alone collided and triggered React's duplicate-key
                warning on every such pack-size pair; this key is now the
                full identity Tally itself uses to distinguish them
                (product + category + pack), with the row's own position
                as a last-resort tiebreaker only a true identical-row
                duplicate would ever need. The new Pack column makes the
                same distinction visible to the user, not just React. */}
            {sorted.map((p, i) => (
              <tr key={`${p.product}-${p.category ?? ""}-${p.unit ?? ""}-${i}`} className="border-b border-border/60 last:border-0">
                <td className="py-2 pr-3 font-medium text-foreground">{p.product}</td>
                <td className="py-2 pr-3 text-muted-foreground">{p.unit ?? "—"}</td>
                <td className="py-2 pr-3 text-muted-foreground">{p.category ?? "—"}</td>
                <td className={cn("py-2 pr-3 tabular-nums", p.current_stock === null && "italic text-muted-foreground")}>
                  {p.current_stock === null ? "Data Not Available" : formatNumber(p.current_stock)}
                </td>
                <td className="py-2 pr-3 tabular-nums text-muted-foreground">{p.opening_stock === null ? "—" : formatNumber(p.opening_stock)}</td>
                <td className="py-2 pr-3 tabular-nums text-muted-foreground">{p.verified_dispatched_qty === null ? "—" : formatNumber(p.verified_dispatched_qty)}</td>
                <td className="py-2 pr-3">
                  <Badge variant={STATUS_VARIANT[p.stock_status]}>{p.stock_status}</Badge>
                </td>
                <td className="py-2 pr-3">
                  <Badge variant={MOVEMENT_VARIANT[p.movement_classification]}>{p.movement_classification}</Badge>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
