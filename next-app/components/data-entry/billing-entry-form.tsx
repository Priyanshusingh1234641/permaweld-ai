"use client";
import * as React from "react";
import { Field, FormStatus, nativeSelectClass, type SaveStatus } from "@/components/shared/form-field";
import { ClientCombobox } from "@/components/shared/client-combobox";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { useDuplicateCheck } from "@/hooks/use-duplicate-check";
import { useBillingEntryMutation } from "@/hooks/use-data-entry";
import type { BillingEntryFormState, DataEntryMeta } from "@/types/data-entry";
import { describeError } from "@/lib/utils/error";

const today = () => new Date().toISOString().slice(0, 10);

function emptyForm(): BillingEntryFormState {
  const t = today();
  return {
    date: t,
    job_from: t,
    job_to: t,
    client_name: "",
    po_no: "",
    centre: "",
    invoice_no: "",
    amount: 0,
    service_type: "",
    executed_by: "",
    days: 1,
    payment_status: "Pending",
    payment_received_date: t,
  };
}

// Port of web/src/pages/DataEntry.tsx's BillingEntryForm — desk3's primary
// entry form, same fields and POST /api/data-entry/billing payload.
export function BillingEntryForm({ meta }: { meta: DataEntryMeta }) {
  const [form, setForm] = React.useState<BillingEntryFormState>(emptyForm);
  const [status, setStatus] = React.useState<SaveStatus>(null);
  const mutation = useBillingEntryMutation();

  const dup = useDuplicateCheck(
    "billing",
    { invoice_no: form.invoice_no, client_name: form.client_name },
    Boolean(form.invoice_no || form.client_name)
  );

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setStatus(null);
    try {
      await mutation.mutateAsync(form);
      setStatus({ type: "success", text: `Billing saved! ${form.client_name} — ₹${form.amount.toLocaleString("en-IN")}` });
      setForm((f) => ({ ...f, client_name: "", po_no: "", invoice_no: "", amount: 0 }));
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
        <Field label="Company Name *">
          <ClientCombobox id="be-clients" clients={meta.clients} value={form.client_name} onChange={(v) => setForm({ ...form, client_name: v })} />
        </Field>
        <Field label="PO No">
          <Input value={form.po_no} onChange={(e) => setForm({ ...form, po_no: e.target.value })} />
        </Field>
        <Field label="Centre">
          <Input value={form.centre} onChange={(e) => setForm({ ...form, centre: e.target.value })} />
        </Field>
        <Field label="Invoice No *">
          <Input value={form.invoice_no} onChange={(e) => setForm({ ...form, invoice_no: e.target.value })} />
        </Field>
        <Field label="Amount (without tax)">
          <Input type="number" step={1000} value={form.amount} onChange={(e) => setForm({ ...form, amount: Number(e.target.value) })} />
        </Field>
        <Field label="Job From">
          <Input type="date" value={form.job_from} onChange={(e) => setForm({ ...form, job_from: e.target.value })} />
        </Field>
        <Field label="Job To">
          <Input type="date" value={form.job_to} onChange={(e) => setForm({ ...form, job_to: e.target.value })} />
        </Field>
        <Field label="Type of Service">
          <Input value={form.service_type} onChange={(e) => setForm({ ...form, service_type: e.target.value })} />
        </Field>
        <Field label="Job Executed By">
          <Input value={form.executed_by} onChange={(e) => setForm({ ...form, executed_by: e.target.value })} />
        </Field>
        <Field label="No. of Days">
          <Input type="number" value={form.days} onChange={(e) => setForm({ ...form, days: Number(e.target.value) })} />
        </Field>
        <Field label="Payment Status">
          <select className={nativeSelectClass} value={form.payment_status} onChange={(e) => setForm({ ...form, payment_status: e.target.value })}>
            {meta.payment_status_options.map((o) => (
              <option key={o}>{o}</option>
            ))}
          </select>
        </Field>
        {form.payment_status === "Received" && (
          <Field label="Payment Received Date">
            <Input type="date" value={form.payment_received_date} onChange={(e) => setForm({ ...form, payment_received_date: e.target.value })} />
          </Field>
        )}
      </div>
      <div className="mt-4">
        <Button type="submit" disabled={mutation.isPending} className="w-full">
          {mutation.isPending ? "Saving…" : "Save Billing Entry"}
        </Button>
        <FormStatus status={status} />
      </div>
    </form>
  );
}
