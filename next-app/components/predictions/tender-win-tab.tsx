"use client";
import * as React from "react";
import { Field, nativeSelectClass } from "@/components/shared/form-field";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { SourceBadge } from "@/components/ui/badge";
import { AnalysisResult } from "./analysis-result";
import { Reveal } from "@/components/motion/stagger";
import { useTenderWinMutation } from "@/hooks/use-predictions";
import type { TenderWinRequest } from "@/types/predictions";

// Port of web/src/pages/Predictions.tsx's TenderWinTab — same form, same
// POST /api/predictions/tender-win. The result is a real AI analysis
// (~30s), not a statistical model — labeled HEURISTIC, never presented
// as a measured win probability.
export function TenderWinTab() {
  const [form, setForm] = React.useState<TenderWinRequest>({ client_name: "", tender_value: 0, product_type: "", competition: "medium" });
  const mutation = useTenderWinMutation();

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    await mutation.mutateAsync(form).catch(() => {});
  }

  return (
    <div>
      <form onSubmit={handleSubmit} className="grid max-w-xl grid-cols-2 gap-4">
        <div className="col-span-2">
          <Field label="Client Name">
            <Input value={form.client_name} onChange={(e) => setForm({ ...form, client_name: e.target.value })} />
          </Field>
        </div>
        <Field label="Tender Value (Rs)">
          <Input type="number" value={form.tender_value} onChange={(e) => setForm({ ...form, tender_value: Number(e.target.value) })} />
        </Field>
        <Field label="Product/Service">
          <Input value={form.product_type} onChange={(e) => setForm({ ...form, product_type: e.target.value })} />
        </Field>
        <div className="col-span-2">
          <Field label="Competition">
            <select className={nativeSelectClass} value={form.competition} onChange={(e) => setForm({ ...form, competition: e.target.value as TenderWinRequest["competition"] })}>
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
            </select>
          </Field>
        </div>
        <Button type="submit" disabled={mutation.isPending || !form.client_name} className="col-span-2">
          {mutation.isPending ? "Analyzing (≈30s)…" : "Predict Win Probability"}
        </Button>
      </form>
      {mutation.isError && <p className="mt-3 text-sm text-danger">Could not generate an analysis — try again.</p>}
      {mutation.data && (
        <Reveal>
          <div className="mt-4 flex items-center gap-2">
            <SourceBadge kind="HEURISTIC" />
            <p className="text-xs text-muted-foreground">
              AI-generated analysis, not a statistical win-probability model. Client history: {mutation.data.client_history}
            </p>
          </div>
          <AnalysisResult text={mutation.data.analysis} />
        </Reveal>
      )}
    </div>
  );
}
