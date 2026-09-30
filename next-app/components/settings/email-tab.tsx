"use client";
import * as React from "react";
import { Field, FormStatus, type SaveStatus } from "@/components/shared/form-field";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { useEmailSettings, useSaveEmailSettingsMutation } from "@/hooks/use-settings";

const FIELDS = [
  { key: "GMAIL_USER", label: "Gmail SMTP Sender Address" },
  { key: "GMAIL_APP_PASSWORD", label: "Gmail App Password" },
  { key: "ALERT_TO_EMAIL", label: "Alert Recipient Email" },
  { key: "REPORT_EMAIL_TO", label: "Report Recipients (comma-separated)" },
];

// Port of web/src/pages/Settings.tsx's EmailTab.
export function EmailTab() {
  const { data, isLoading, isError, refetch } = useEmailSettings();
  const [form, setForm] = React.useState<Record<string, string>>({});
  const mutation = useSaveEmailSettingsMutation();
  const [status, setStatus] = React.useState<SaveStatus>(null);

  async function handleSave() {
    setStatus(null);
    try {
      await mutation.mutateAsync(form);
      setStatus({ type: "success", text: "Saved!" });
      setForm({});
    } catch {
      setStatus({ type: "error", text: "Save failed." });
    }
  }

  if (isLoading) return <SectionSkeleton rows={4} />;
  if (isError || !data) return <ErrorState description="Could not load email settings." onRetry={() => refetch()} />;

  return (
    <div>
      <div className="grid max-w-xl grid-cols-1 gap-4">
        {FIELDS.map((f) => (
          <Field key={f.key} label={f.label}>
            <Input placeholder={data.config[f.key] || "Not set"} value={form[f.key] ?? ""} onChange={(e) => setForm({ ...form, [f.key]: e.target.value })} />
          </Field>
        ))}
      </div>
      <p className="mt-2 max-w-xl text-xs text-muted-foreground">Leave a field blank to keep its current value.</p>
      <Button onClick={handleSave} disabled={mutation.isPending} className="mt-3">
        {mutation.isPending ? "Saving…" : "Save"}
      </Button>
      <FormStatus status={status} />
    </div>
  );
}
