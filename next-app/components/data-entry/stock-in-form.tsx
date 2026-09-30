"use client";
import * as React from "react";
import { Field, FormStatus, nativeSelectClass, type SaveStatus } from "@/components/shared/form-field";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { useStockInMutation } from "@/hooks/use-data-entry";
import { useStockSummary } from "@/hooks/use-stock";
import type { DataEntryMeta, StockInFormState } from "@/types/data-entry";
import { describeError } from "@/lib/utils/error";

function emptyForm(): StockInFormState {
  return { date: new Date().toISOString().slice(0, 10), category: "", product: "", pack: "", qty_received: 1, supplier: "", invoice_no: "", remarks: "" };
}

// Port of web/src/pages/DataEntry.tsx's StockInForm — desk4's primary
// entry form, same POST /api/data-entry/stock-in payload and the same
// collapsible current-stock-by-category summary.
export function StockInForm({ meta }: { meta: DataEntryMeta }) {
  const [form, setForm] = React.useState<StockInFormState>(emptyForm);
  const [status, setStatus] = React.useState<SaveStatus>(null);
  const [showSummary, setShowSummary] = React.useState(false);
  const mutation = useStockInMutation();
  const summary = useStockSummary(showSummary);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setStatus(null);
    try {
      await mutation.mutateAsync(form);
      setStatus({ type: "success", text: `Stock in saved! ${form.product} — ${form.qty_received} units` });
      setForm((f) => ({ ...f, product: "", pack: "", qty_received: 1, supplier: "", invoice_no: "", remarks: "" }));
    } catch (err) {
      setStatus({ type: "error", text: describeError(err).description });
    }
  }

  return (
    <div className="max-w-2xl">
      <button type="button" onClick={() => setShowSummary((s) => !s)} className="mb-4 text-xs font-medium text-accent">
        {showSummary ? "▾" : "▸"} Current Stock Summary
      </button>
      {showSummary && summary.data && (
        <div className="mb-4 grid grid-cols-4 gap-2">
          {Object.entries(summary.data.categories ?? {}).map(([cat, info]) => (
            <div key={cat} className="rounded-[var(--radius-control)] border border-border bg-surface p-2 text-center text-xs shadow-sm">
              <div className="font-semibold text-foreground">{cat}</div>
              <div className="tabular-nums text-muted-foreground">Bal: {info.total_bal.toFixed(0)}</div>
            </div>
          ))}
        </div>
      )}
      <form onSubmit={handleSubmit} className="grid grid-cols-2 gap-4">
        <Field label="Date">
          <Input type="date" value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} />
        </Field>
        <Field label="Category">
          <select className={nativeSelectClass} value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
            <option value="">-- Select --</option>
            {meta.category_options.map((o) => (
              <option key={o}>{o}</option>
            ))}
          </select>
        </Field>
        <Field label="Product *">
          <Input value={form.product} onChange={(e) => setForm({ ...form, product: e.target.value })} />
        </Field>
        <Field label="Pack">
          <Input value={form.pack} onChange={(e) => setForm({ ...form, pack: e.target.value })} />
        </Field>
        <Field label="Qty Received *">
          <Input type="number" step={0.5} value={form.qty_received} onChange={(e) => setForm({ ...form, qty_received: Number(e.target.value) })} />
        </Field>
        <Field label="Supplier">
          <Input value={form.supplier} onChange={(e) => setForm({ ...form, supplier: e.target.value })} />
        </Field>
        <Field label="Invoice No">
          <Input value={form.invoice_no} onChange={(e) => setForm({ ...form, invoice_no: e.target.value })} />
        </Field>
        <Field label="Remarks">
          <Input value={form.remarks} onChange={(e) => setForm({ ...form, remarks: e.target.value })} />
        </Field>
        <div className="col-span-2">
          <Button type="submit" disabled={mutation.isPending} className="w-full">
            {mutation.isPending ? "Saving…" : "Save Stock In"}
          </Button>
          <FormStatus status={status} />
        </div>
      </form>
    </div>
  );
}
