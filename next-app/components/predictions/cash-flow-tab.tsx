"use client";
import * as React from "react";
import { Field } from "@/components/shared/form-field";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { SourceBadge } from "@/components/ui/badge";
import { AnalysisResult } from "./analysis-result";
import { Reveal } from "@/components/motion/stagger";
import { useCashFlowMutation } from "@/hooks/use-predictions";
import { formatInr, formatNumber } from "@/lib/utils/format";

// Port of web/src/pages/Predictions.tsx's CashFlowTab — same months-ahead
// input, same POST /api/predictions/cash-flow.
//
// DATA AUTHORITY: `total_outstanding` here is computed from the BILLING
// REGISTER's own `outstanding_amount` column (predictions.py's
// _predict_cash_flow()) — a real but DIFFERENT figure from the
// authoritative Accounts > Outstanding total (smart_accounts.py,
// ₹1,75,34,732.53). Both are genuine, but they answer slightly different
// questions and can legitimately differ — this is disclosed explicitly
// here rather than silently shown as if it were "the" outstanding total.
export function CashFlowTab() {
  const [monthsAhead, setMonthsAhead] = React.useState(1);
  const mutation = useCashFlowMutation();

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    await mutation.mutateAsync({ months_ahead: monthsAhead }).catch(() => {});
  }

  return (
    <div>
      <form onSubmit={handleSubmit} className="flex max-w-xl items-end gap-4">
        <Field label="Months Ahead" className="flex-1">
          <Input type="number" min={1} max={12} value={monthsAhead} onChange={(e) => setMonthsAhead(Number(e.target.value))} />
        </Field>
        <Button type="submit" disabled={mutation.isPending}>
          {mutation.isPending ? "Analyzing (≈30s)…" : "Predict Cash Flow"}
        </Button>
      </form>
      {mutation.isError && <p className="mt-3 text-sm text-danger">Could not generate a prediction — try again.</p>}
      {mutation.data && (
        <Reveal>
          <div className="mt-4 flex items-start gap-2 rounded-[var(--radius-control)] border border-warning/40 bg-warning-soft p-3">
            <SourceBadge kind="REAL" />
            <p className="text-xs text-foreground/80">
              &quot;Outstanding&quot; below (billing register: {formatInr(mutation.data.total_outstanding)}, {formatNumber(mutation.data.pending_count)} pending invoices) is real,
              but from a <b>different source</b> than the authoritative Accounts &gt; Outstanding total
              (₹1,75,34,732.53) — the two measure slightly different things and are never merged.
            </p>
          </div>
          <AnalysisResult text={mutation.data.prediction} />
        </Reveal>
      )}
    </div>
  );
}
