"use client";
import * as React from "react";
import { Field, FormStatus, nativeSelectClass, type SaveStatus } from "@/components/shared/form-field";
import { ClientCombobox } from "@/components/shared/client-combobox";
import { DataTable } from "@/components/shared/data-table";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { MetricCard } from "@/components/dashboard/metric-card";
import { useTenderSubmissionMutation, useTenderSubmissionsView } from "@/hooks/use-data-entry";
import type { DataEntryMeta, TenderSubmissionFormState } from "@/types/data-entry";
import { describeError } from "@/lib/utils/error";
import { CardSkeleton } from "@/components/shared/state-views";

const today = () => new Date().toISOString().slice(0, 10);

function emptyForm(): TenderSubmissionFormState {
  return {
    submission_date: today(),
    client_name: "",
    tender_ref: "",
    tender_title: "",
    tender_value: 0,
    deadline: today(),
    submission_status: "Submitted",
    submission_mode: "Online Portal",
    submitted_by: "",
    remarks: "",
  };
}

// Port of web/src/pages/DataEntry.tsx's TenderSubmissionForm — desk2's
// submission tracker: logs each tender submission and shows upcoming
// deadlines (next 7 days) plus a running submissions table, all backed by
// the same GET/POST /api/data-entry/tender-submission(s) endpoints.
export function TenderSubmissionForm({ meta }: { meta: DataEntryMeta }) {
  const [form, setForm] = React.useState<TenderSubmissionFormState>(emptyForm);
  const [status, setStatus] = React.useState<SaveStatus>(null);
  const view = useTenderSubmissionsView();
  const mutation = useTenderSubmissionMutation();

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setStatus(null);
    try {
      await mutation.mutateAsync(form);
      setStatus({ type: "success", text: `Submission logged for ${form.client_name}` });
      setForm((f) => ({ ...f, client_name: "", tender_ref: "", tender_title: "", tender_value: 0, remarks: "" }));
    } catch (err) {
      setStatus({ type: "error", text: describeError(err).description });
    }
  }

  return (
    <div className="max-w-4xl">
      {view.data && view.data.upcoming.length > 0 && (
        <div className="mb-4 space-y-1">
          <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">⏰ Upcoming Deadlines (Next 7 Days)</p>
          {view.data.upcoming.map((u, i) => (
            <p
              key={i}
              className={`rounded-[var(--radius-control)] px-3 py-2 text-xs ${u.days_left <= 2 ? "bg-danger-soft text-danger" : "bg-warning-soft text-warning"}`}
            >
              ⏰ <b>{u.client_name}</b> — {u.tender_ref} — Deadline: {u.deadline} ({u.days_left} day{u.days_left !== 1 ? "s" : ""} left)
            </p>
          ))}
        </div>
      )}

      <form onSubmit={handleSubmit} className="grid max-w-2xl grid-cols-2 gap-4">
        <Field label="Submission Date">
          <Input type="date" value={form.submission_date} onChange={(e) => setForm({ ...form, submission_date: e.target.value })} />
        </Field>
        <Field label="Client Name *">
          <ClientCombobox id="ts-clients" clients={meta.clients} value={form.client_name} onChange={(v) => setForm({ ...form, client_name: v })} />
        </Field>
        <Field label="Tender Ref">
          <Input value={form.tender_ref} onChange={(e) => setForm({ ...form, tender_ref: e.target.value })} />
        </Field>
        <Field label="Tender Title">
          <Input value={form.tender_title} onChange={(e) => setForm({ ...form, tender_title: e.target.value })} />
        </Field>
        <Field label="Tender Value (Rs)">
          <Input type="number" value={form.tender_value} onChange={(e) => setForm({ ...form, tender_value: Number(e.target.value) })} />
        </Field>
        <Field label="Deadline">
          <Input type="date" value={form.deadline} onChange={(e) => setForm({ ...form, deadline: e.target.value })} />
        </Field>
        <Field label="Submission Status">
          <select className={nativeSelectClass} value={form.submission_status} onChange={(e) => setForm({ ...form, submission_status: e.target.value })}>
            {meta.submission_status_options.map((o) => (
              <option key={o}>{o}</option>
            ))}
          </select>
        </Field>
        <Field label="Submission Mode">
          <select className={nativeSelectClass} value={form.submission_mode} onChange={(e) => setForm({ ...form, submission_mode: e.target.value })}>
            {meta.submission_mode_options.map((o) => (
              <option key={o}>{o}</option>
            ))}
          </select>
        </Field>
        <Field label="Submitted By">
          <Input value={form.submitted_by} onChange={(e) => setForm({ ...form, submitted_by: e.target.value })} />
        </Field>
        <Field label="Remarks">
          <Input value={form.remarks} onChange={(e) => setForm({ ...form, remarks: e.target.value })} />
        </Field>
        <div className="col-span-2">
          <Button type="submit" disabled={mutation.isPending} className="w-full">
            {mutation.isPending ? "Saving…" : "Log Submission"}
          </Button>
          <FormStatus status={status} />
        </div>
      </form>

      {view.isLoading && <CardSkeleton className="mt-8" />}
      {view.data && (
        <div className="mt-8">
          <h4 className="mb-3 text-sm font-semibold text-foreground">All Submissions</h4>
          <div className="mb-4 grid grid-cols-4 gap-2">
            <MetricCard label="Total" value={view.data.stats.total} />
            <MetricCard label="Submitted" value={view.data.stats.submitted} tone="success" />
            <MetricCard label="Pending" value={view.data.stats.pending} tone="warning" />
            <MetricCard label="On Time" value={view.data.stats.on_time} />
          </div>
          <DataTable rows={view.data.rows} emptyLabel="No submissions logged yet." />
        </div>
      )}
    </div>
  );
}
