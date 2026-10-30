"use client";
import * as React from "react";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { nativeSelectClass } from "@/components/shared/form-field";
import { SALES_ROLES } from "@/lib/domain/roles";
import { useSalesOverview, useSalesYears } from "@/hooks/use-sales";
import { SalesCharts } from "@/components/sales/sales-charts";

// Port of web/src/pages/Sales.tsx — Desk1's primary domain page. Backend
// gate is requireRole("md","desk1") (server/src/routes/sales.routes.ts).
function SalesContent() {
  usePageHeader("Sales", "Revenue, clients, and product performance");
  const years = useSalesYears();
  // null = user hasn't picked a year yet — defaults to the latest year
  // once it arrives, without a setState-in-effect just to seed it once.
  const [yearOverride, setYearOverride] = React.useState<string | null>(null);
  const year = yearOverride ?? years.data?.years[years.data.years.length - 1] ?? "";

  const overview = useSalesOverview(year);

  return (
    // UI-match pass (app-wide rollout, batch 2) — the SAME `.ai-workspace`
    // color-token scope Command Deck/Dashboard already use (app/globals.css).
    // Every element below already reads shared tokens (CardSkeleton,
    // ErrorState, nativeSelectClass, SalesCharts), so this is purely a
    // token-cascade change — zero layout changes, zero logic changes.
    <div className="ai-workspace rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <div className="mb-4 flex justify-end">
        {years.data && years.data.years.length > 0 && (
          <select className={`${nativeSelectClass} w-fit`} value={year} onChange={(e) => setYearOverride(e.target.value)}>
            {years.data.years.map((y) => (
              <option key={y} value={y}>
                {y}
              </option>
            ))}
          </select>
        )}
      </div>

      {(years.isLoading || overview.isLoading) && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <CardSkeleton key={i} />
          ))}
        </div>
      )}
      {(years.isError || overview.isError) && (
        <ErrorState description="Could not load the sales overview." onRetry={() => (years.isError ? years.refetch() : overview.refetch())} />
      )}
      {overview.data && <SalesCharts data={overview.data} />}
    </div>
  );
}

export default function SalesPage() {
  return (
    <RequireRole allow={SALES_ROLES}>
      <SalesContent />
    </RequireRole>
  );
}
