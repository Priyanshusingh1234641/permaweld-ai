"use client";
import * as React from "react";
import { Field, FormStatus, type SaveStatus } from "@/components/shared/form-field";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { useLogVisitMutation } from "@/hooks/use-visit-tracker";
import type { VisitLogFormState } from "@/types/visit-tracker";
import { describeError } from "@/lib/utils/error";

function emptyForm(): VisitLogFormState {
  return {
    visit_date: new Date().toISOString().slice(0, 10),
    client_name: "",
    location: "",
    purpose: "",
    contact_person: "",
    discussion: "",
    outcome: "",
    next_followup_date: "",
    next_action: "",
    salesperson: "",
  };
}

// Port of web/src/pages/VisitTracker.tsx's LogVisitTab — same fields,
// same POST /api/visit-tracker payload.
export function LogVisitTab() {
  const [form, setForm] = React.useState<VisitLogFormState>(emptyForm);
  const [status, setStatus] = React.useState<SaveStatus>(null);
  const mutation = useLogVisitMutation();

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setStatus(null);
    try {
      await mutation.mutateAsync(form);
      setStatus({ type: "success", text: "Visit logged!" });
      setForm((f) => ({ ...f, client_name: "", location: "", purpose: "", discussion: "", outcome: "", next_action: "" }));
    } catch (err) {
      setStatus({ type: "error", text: describeError(err).description });
    }
  }

  return (
    <form onSubmit={handleSubmit} className="grid max-w-2xl grid-cols-2 gap-4">
      <Field label="Visit Date">
        <Input type="date" value={form.visit_date} onChange={(e) => setForm({ ...form, visit_date: e.target.value })} />
      </Field>
      <Field label="Client Name *">
        <Input value={form.client_name} onChange={(e) => setForm({ ...form, client_name: e.target.value })} />
      </Field>
      <Field label="Location">
        <Input value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} />
      </Field>
      <Field label="Contact Person">
        <Input value={form.contact_person} onChange={(e) => setForm({ ...form, contact_person: e.target.value })} />
      </Field>
      <div className="col-span-2">
        <Field label="Purpose">
          <Input value={form.purpose} onChange={(e) => setForm({ ...form, purpose: e.target.value })} />
        </Field>
      </div>
      <div className="col-span-2">
        <Field label="Discussion">
          <textarea
            className="flex w-full rounded-[var(--radius-control)] border border-border bg-surface px-3 py-2 text-sm text-foreground shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/40"
            rows={3}
            value={form.discussion}
            onChange={(e) => setForm({ ...form, discussion: e.target.value })}
          />
        </Field>
      </div>
      <div className="col-span-2">
        <Field label="Outcome">
          <Input value={form.outcome} onChange={(e) => setForm({ ...form, outcome: e.target.value })} />
        </Field>
      </div>
      <Field label="Next Follow-up Date">
        <Input type="date" value={form.next_followup_date} onChange={(e) => setForm({ ...form, next_followup_date: e.target.value })} />
      </Field>
      <Field label="Next Action">
        <Input value={form.next_action} onChange={(e) => setForm({ ...form, next_action: e.target.value })} />
      </Field>
      <div className="col-span-2">
        <Field label="Salesperson">
          <Input value={form.salesperson} onChange={(e) => setForm({ ...form, salesperson: e.target.value })} />
        </Field>
      </div>
      <div className="col-span-2">
        <Button type="submit" disabled={mutation.isPending} className="w-full">
          {mutation.isPending ? "Saving…" : "Log Visit"}
        </Button>
        <FormStatus status={status} />
      </div>
    </form>
  );
}
