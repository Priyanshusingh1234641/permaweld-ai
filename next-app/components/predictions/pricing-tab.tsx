"use client";
import * as React from "react";
import { Field } from "@/components/shared/form-field";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { SourceBadge } from "@/components/ui/badge";
import { AnalysisResult } from "./analysis-result";
import { Reveal } from "@/components/motion/stagger";
import { usePricingMutation } from "@/hooks/use-predictions";
import type { PricingRequest } from "@/types/predictions";

// Port of web/src/pages/Predictions.tsx's PricingTab — same form, same
// POST /api/predictions/pricing. AI-generated suggestion — HEURISTIC,
// never a guaranteed price.
export function PricingTab() {
  const [form, setForm] = React.useState<PricingRequest>({ client_name: "", service_type: "", scope_details: "", target_margin: 30 });
  const mutation = usePricingMutation();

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
        <Field label="Service Type">
          <Input value={form.service_type} onChange={(e) => setForm({ ...form, service_type: e.target.value })} />
        </Field>
        <Field label="Target Margin %">
          <Input type="number" value={form.target_margin} onChange={(e) => setForm({ ...form, target_margin: Number(e.target.value) })} />
        </Field>
        <div className="col-span-2">
          <Field label="Scope Details">
            <textarea
              className="flex w-full rounded-[var(--radius-control)] border border-border bg-surface px-3 py-2 text-sm text-foreground shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/40"
              rows={3}
              value={form.scope_details}
              onChange={(e) => setForm({ ...form, scope_details: e.target.value })}
            />
          </Field>
        </div>
        <Button type="submit" disabled={mutation.isPending || !form.client_name} className="col-span-2">
          {mutation.isPending ? "Analyzing (≈30s)…" : "Suggest Pricing"}
        </Button>
      </form>
      {mutation.isError && <p className="mt-3 text-sm text-danger">Could not generate a suggestion — try again.</p>}
      {mutation.data && (
        <Reveal>
          <div className="mt-4 flex items-center gap-2">
            <SourceBadge kind="HEURISTIC" />
            <p className="text-xs text-muted-foreground">AI-generated pricing suggestion, not a guaranteed or approved price.</p>
          </div>
          <AnalysisResult text={mutation.data.suggestion} />
        </Reveal>
      )}
    </div>
  );
}
