"use client";
import * as React from "react";
import { Field, FormStatus, nativeSelectClass, type SaveStatus } from "@/components/shared/form-field";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { useClientListForOutstanding, useOutstandingSummary, useOutstandingUpdateMutation } from "@/hooks/use-data-entry";
import { useDuplicateCheck } from "@/hooks/use-duplicate-check";
import type { DataEntryMeta, OutstandingUpdateFormState } from "@/types/data-entry";
import { describeError } from "@/lib/utils/error";

function emptyForm(): OutstandingUpdateFormState {
  return {
    payment_date: new Date().toISOString().slice(0, 10),
    client_name: "",
    invoice_no: "",
    amount_received: 0,
    payment_mode: "",
    transaction_no: "",
    remarks: "",
  };
}

// Port of web/src/pages/DataEntry.tsx's OutstandingUpdateForm — desk3's
// payment-recording form, showing currently pending clients before the
// form and refreshing both lists on save.
export function OutstandingUpdateForm({ meta }: { meta: DataEntryMeta }) {
  const [form, setForm] = React.useState<OutstandingUpdateFormState>(emptyForm);
  const [status, setStatus] = React.useState<SaveStatus>(null);
  const clientList = useClientListForOutstanding();
  const pending = useOutstandingSummary();
  const mutation = useOutstandingUpdateMutation();

  // MASTER TASK v3, Part 7 — the backend check already existed
  // (check_duplicate_outstanding, Phase 73B) but no form used it yet.
  // Same advisory-only shape as every other entry form's duplicate check
  // — never blocks saving.
  const dup = useDuplicateCheck(
    "outstanding",
    { client_name: form.client_name, payment_date: form.payment_date, amount_received: String(form.amount_received) },
    Boolean(form.client_name && form.amount_received > 0)
  );

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!form.client_name) {
      setStatus({ type: "error", text: "Client is required!" });
      return;
    }
    setStatus(null);
    try {
      await mutation.mutateAsync(form);
      setStatus({ type: "success", text: `Payment recorded! ${form.client_name} — ₹${form.amount_received.toLocaleString("en-IN")}` });
      setForm((f) => ({ ...f, client_name: "", invoice_no: "", amount_received: 0, transaction_no: "", remarks: "" }));
    } catch (err) {
      setStatus({ type: "error", text: describeError(err).description });
    }
  }

  return (
    <div className="max-w-2xl">
      {pending.data && pending.data.pending.length > 0 && (
        <div className="mb-4">
          <p className="mb-2 text-xs font-semibold tracking-wide text-muted-foreground">Current Pending Clients</p>
          <div className="space-y-1">
            {pending.data.pending.map((p) => (
              <p key={p.client} className="rounded-[var(--radius-control)] bg-warning-soft px-3 py-1.5 text-xs text-warning">
                ⚠️ <b>{p.client}</b> — ₹{p.amount.toLocaleString("en-IN")}
              </p>
            ))}
          </div>
        </div>
      )}
      {dup && dup.messages.length > 0 && (
        <div className="mb-3 space-y-1">
          {dup.messages.map((m, i) => (
            <p key={i} className="rounded-[var(--radius-control)] bg-warning-soft px-3 py-2 text-xs text-warning">
              ⚠️ Possible duplicate: {m}
            </p>
          ))}
        </div>
      )}
      <form onSubmit={handleSubmit} className="grid grid-cols-2 gap-4">
        <Field label="Payment Date">
          <Input type="date" value={form.payment_date} onChange={(e) => setForm({ ...form, payment_date: e.target.value })} />
        </Field>
        <Field label="Client *">
          <select className={nativeSelectClass} value={form.client_name} onChange={(e) => setForm({ ...form, client_name: e.target.value })}>
            <option value="">-- Select Client --</option>
            {(clientList.data?.clients ?? []).map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </Field>
        <Field label="Invoice No">
          <Input value={form.invoice_no} onChange={(e) => setForm({ ...form, invoice_no: e.target.value })} />
        </Field>
        <Field label="Amount Received *">
          <Input type="number" step={1000} value={form.amount_received} onChange={(e) => setForm({ ...form, amount_received: Number(e.target.value) })} />
        </Field>
        <Field label="Payment Mode">
          <select className={nativeSelectClass} value={form.payment_mode} onChange={(e) => setForm({ ...form, payment_mode: e.target.value })}>
            <option value="">-- Select --</option>
            {meta.payment_mode_options.map((o) => (
              <option key={o}>{o}</option>
            ))}
          </select>
        </Field>
        <Field label="Transaction No">
          <Input value={form.transaction_no} onChange={(e) => setForm({ ...form, transaction_no: e.target.value })} />
        </Field>
        <div className="col-span-2">
          <Field label="Remarks">
            <Input value={form.remarks} onChange={(e) => setForm({ ...form, remarks: e.target.value })} />
          </Field>
        </div>
        <div className="col-span-2">
          <Button type="submit" disabled={mutation.isPending} className="w-full">
            {mutation.isPending ? "Saving…" : "Record Payment"}
          </Button>
          <FormStatus status={status} />
        </div>
      </form>
    </div>
  );
}
