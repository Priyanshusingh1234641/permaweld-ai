"use client";
import * as React from "react";
import { Field, FormStatus, nativeSelectClass, type SaveStatus } from "@/components/shared/form-field";
import { ClientCombobox } from "@/components/shared/client-combobox";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { useDuplicateCheck } from "@/hooks/use-duplicate-check";
import { useTenderEntryMutation } from "@/hooks/use-data-entry";
import type { DataEntryMeta, TenderEntryFormState } from "@/types/data-entry";
import { describeError } from "@/lib/utils/error";

const today = () => new Date().toISOString().slice(0, 10);

function emptyForm(): TenderEntryFormState {
  return {
    date: today(),
    client_name: "",
    entry_type: "Service",
    product: "",
    tender_value: 0,
    ref_no: "",
    quantity: 1,
    po_status: "Enquiry",
    po_number: "",
    po_date: today(),
    employee: "",
    notes: "",
  };
}

// Port of web/src/pages/DataEntry.tsx's TenderEntryForm — desk2's primary
// daily-entry form (separate from the Tender page's own quotation-style
// "New Tender" tracker — this logs quick tender pipeline records into the
// same Excel-backed tender_data.xlsx the Tender Overview/Data tabs read).
export function TenderEntryForm({ meta }: { meta: DataEntryMeta }) {
  const [form, setForm] = React.useState<TenderEntryFormState>(emptyForm);
  const [status, setStatus] = React.useState<SaveStatus>(null);
  const mutation = useTenderEntryMutation();

  const dup = useDuplicateCheck("tender", { client_name: form.client_name, ref_no: form.ref_no }, Boolean(form.client_name || form.ref_no));

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setStatus(null);
    try {
      await mutation.mutateAsync(form);
      setStatus({ type: "success", text: `Tender saved! ${form.client_name} — ₹${form.tender_value.toLocaleString("en-IN")}` });
      setForm((f) => ({ ...f, client_name: "", product: "", tender_value: 0, ref_no: "", notes: "" }));
    } catch (err) {
      setStatus({ type: "error", text: describeError(err).description });
    }
  }

  return (
    <form onSubmit={handleSubmit} className="max-w-2xl">
      {dup && dup.messages.length > 0 && (
        <div className="mb-3 space-y-1">
          {dup.messages.map((m, i) => (
            <p key={i} className="rounded-[var(--radius-control)] bg-warning-soft px-3 py-2 text-xs text-warning">
              ⚠️ Possible duplicate: {m}
            </p>
          ))}
        </div>
      )}
      <div className="grid grid-cols-2 gap-4">
        <Field label="Date">
          <Input type="date" value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} />
        </Field>
        <Field label="Client Name *">
          <ClientCombobox id="te-clients" clients={meta.clients} value={form.client_name} onChange={(v) => setForm({ ...form, client_name: v })} />
        </Field>
        <Field label="Type">
          <select className={nativeSelectClass} value={form.entry_type} onChange={(e) => setForm({ ...form, entry_type: e.target.value })}>
            <option>Product</option>
            <option>Service</option>
          </select>
        </Field>
        <Field label="Product/Service">
          <Input value={form.product} onChange={(e) => setForm({ ...form, product: e.target.value })} />
        </Field>
        <Field label="Tender Value (Rs) *">
          <Input type="number" step={10000} value={form.tender_value} onChange={(e) => setForm({ ...form, tender_value: Number(e.target.value) })} />
        </Field>
        <Field label="Ref No">
          <Input value={form.ref_no} onChange={(e) => setForm({ ...form, ref_no: e.target.value })} />
        </Field>
        <Field label="Quantity">
          <Input type="number" value={form.quantity} onChange={(e) => setForm({ ...form, quantity: Number(e.target.value) })} />
        </Field>
        <Field label="PO Status">
          <select className={nativeSelectClass} value={form.po_status} onChange={(e) => setForm({ ...form, po_status: e.target.value })}>
            {meta.po_status_options.map((o) => (
              <option key={o}>{o}</option>
            ))}
          </select>
        </Field>
        <Field label="PO Number">
          <Input value={form.po_number} onChange={(e) => setForm({ ...form, po_number: e.target.value })} />
        </Field>
        <Field label="PO Date">
          <Input type="date" value={form.po_date} onChange={(e) => setForm({ ...form, po_date: e.target.value })} />
        </Field>
        <Field label="Employee">
          <select className={nativeSelectClass} value={form.employee} onChange={(e) => setForm({ ...form, employee: e.target.value })}>
            <option value="">-- Select --</option>
            {meta.employee_options.map((o) => (
              <option key={o}>{o}</option>
            ))}
          </select>
        </Field>
        <div className="col-span-2">
          <Field label="Notes">
            <Input value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} />
          </Field>
        </div>
      </div>
      <div className="mt-4">
        <Button type="submit" disabled={mutation.isPending} className="w-full">
          {mutation.isPending ? "Saving…" : "Save Tender Entry"}
        </Button>
        <FormStatus status={status} />
      </div>
    </form>
  );
}
