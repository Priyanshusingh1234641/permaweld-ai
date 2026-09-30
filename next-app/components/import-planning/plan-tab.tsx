"use client";
import * as React from "react";
import { Field } from "@/components/shared/form-field";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { DataTable } from "@/components/shared/data-table";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { FreshnessNotice } from "./freshness-notice";
import { useImportPlan, useAiImportAdviceMutation } from "@/hooks/use-import-planning";

// Port of web/src/pages/ImportPlanning.tsx's PlanTab — same budget input
// driving GET /api/import-planning/plan. Adds an on-demand "AI Advice"
// button surfacing the real (previously unused-by-any-page)
// GET /api/import-planning/ai-import-advice endpoint — a genuine Claude
// call, never auto-fired.
export function PlanTab() {
  const [budget, setBudget] = React.useState(2000000);
  const { data, isLoading, isError, refetch } = useImportPlan(budget);
  const advice = useAiImportAdviceMutation();

  return (
    <div>
      <Field label="Budget (Rs)" className="mb-3 max-w-xs">
        <Input type="number" value={budget} onChange={(e) => setBudget(Number(e.target.value))} />
      </Field>

      {isLoading && <SectionSkeleton rows={5} />}
      {isError && <ErrorState description="Could not load the import plan." onRetry={() => refetch()} />}
      {data && (
        <>
          <div className="mb-3">
            <FreshnessNotice lastUpdated={data.source_last_updated} />
          </div>
          <DataTable rows={data.rows} emptyLabel="No reorder candidates found for this data." />
        </>
      )}

      <div className="mt-4">
        <Button variant="outline" onClick={() => advice.mutate(budget)} disabled={advice.isPending}>
          {advice.isPending ? "Asking AI…" : "Get AI Import Advice"}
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
