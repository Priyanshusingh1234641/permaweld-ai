"use client";
import * as React from "react";
import { Field, FormStatus, nativeSelectClass, type SaveStatus } from "@/components/shared/form-field";
import { ClientCombobox } from "@/components/shared/client-combobox";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { useStockDispatchMutation } from "@/hooks/use-data-entry";
import type { DataEntryMeta, StockDispatchFormState } from "@/types/data-entry";
import { describeError } from "@/lib/utils/error";

function emptyForm(): StockDispatchFormState {
  return {
    date: new Date().toISOString().slice(0, 10),
    category: "",
    product: "",
    client_name: "",
    place: "",
    qty_dispatched: 1,
    invoice_no: "",
    courier: "",
    docket_no: "",
    remarks: "",
  };
}

// Port of web/src/pages/DataEntry.tsx's StockDispatchForm — desk4's
// dispatch entry, same POST /api/data-entry/stock-dispatch payload.
export function StockDispatchForm({ meta }: { meta: DataEntryMeta }) {
  const [form, setForm] = React.useState<StockDispatchFormState>(emptyForm);
  const [status, setStatus] = React.useState<SaveStatus>(null);
  const mutation = useStockDispatchMutation();

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setStatus(null);
    try {
      await mutation.mutateAsync(form);
      setStatus({ type: "success", text: `Dispatch saved! ${form.product} — ${form.qty_dispatched} units to ${form.client_name}` });
      setForm((f) => ({ ...f, product: "", client_name: "", place: "", qty_dispatched: 1, invoice_no: "", courier: "", docket_no: "", remarks: "" }));
    } catch (err) {
      setStatus({ type: "error", text: describeError(err).description });
    }
  }

  return (
    <form onSubmit={handleSubmit} className="grid max-w-2xl grid-cols-2 gap-4">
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
      <Field label="Client *">
        <ClientCombobox id="sd-clients" clients={meta.clients} value={form.client_name} onChange={(v) => setForm({ ...form, client_name: v })} />
      </Field>
      <Field label="Place">
        <Input value={form.place} onChange={(e) => setForm({ ...form, place: e.target.value })} />
      </Field>
      <Field label="Qty Dispatched *">
        <Input type="number" step={0.5} value={form.qty_dispatched} onChange={(e) => setForm({ ...form, qty_dispatched: Number(e.target.value) })} />
      </Field>
      <Field label="Invoice No">
        <Input value={form.invoice_no} onChange={(e) => setForm({ ...form, invoice_no: e.target.value })} />
      </Field>
      <Field label="Courier">
        <Input value={form.courier} onChange={(e) => setForm({ ...form, courier: e.target.value })} />
      </Field>
      <Field label="Docket No">
        <Input value={form.docket_no} onChange={(e) => setForm({ ...form, docket_no: e.target.value })} />
      </Field>
      <div className="col-span-2">
        <Button type="submit" disabled={mutation.isPending} className="w-full">
          {mutation.isPending ? "Saving…" : "Save Dispatch"}
        </Button>
        <FormStatus status={status} />
      </div>
    </form>
  );
}
