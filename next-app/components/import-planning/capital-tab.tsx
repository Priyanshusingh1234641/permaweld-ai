"use client";
import * as React from "react";
import { Field } from "@/components/shared/form-field";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { DataTable } from "@/components/shared/data-table";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { FreshnessNotice } from "./freshness-notice";
import { useCapitalAllocation, useAiCapitalAdviceMutation } from "@/hooks/use-import-planning";
import { formatInr, formatNumber } from "@/lib/utils/format";

// Port of web/src/pages/ImportPlanning.tsx's CapitalTab — same
// available-capital input, same USD-rate/budget summary line, plus an
// on-demand AI Capital Advice button (GET /api/import-planning/ai-capital-advice,
// real, previously unused by any page).
export function CapitalTab() {
  const [capital, setCapital] = React.useState(1000000);
  const { data, isLoading, isError, refetch } = useCapitalAllocation(capital);
  const advice = useAiCapitalAdviceMutation();

  return (
    <div>
      <Field label="Available Capital (Rs)" className="mb-3 max-w-xs">
        <Input type="number" value={capital} onChange={(e) => setCapital(Number(e.target.value))} />
      </Field>

      {isLoading && <SectionSkeleton rows={5} />}
      {isError && <ErrorState description="Could not load capital allocation." onRetry={() => refetch()} />}
      {data?.error && <p className="text-sm text-muted-foreground">{data.error}</p>}
      {data && !data.error && (
        <>
          <div className="mb-3">
            <FreshnessNotice lastUpdated={data.source_last_updated} />
          </div>
          <p className="mb-3 text-sm text-muted-foreground">
            USD Rate: <b className="text-foreground">{formatInr(data.usd_rate)}</b> — Budget:{" "}
            <b className="text-foreground">${formatNumber(data.budget_usd)}</b>
          </p>
          <DataTable rows={data.product_allocation} emptyLabel="No allocation data available." />
        </>
      )}

      <div className="mt-4">
        <Button variant="outline" onClick={() => advice.mutate(capital)} disabled={advice.isPending}>
          {advice.isPending ? "Asking AI…" : "Get AI Capital Advice"}
        </Button>
        {advice.data && (
          <p className="mt-3 max-w-2xl whitespace-pre-wrap rounded-[var(--radius-control)] border border-border bg-surface-muted p-3 text-sm text-foreground">
            {advice.data.advice}
          </p>
        )}
        {advice.isError && <p className="mt-2 text-sm text-danger">Could not get AI advice — try again.</p>}
      </div>
    </div>
  );
}
