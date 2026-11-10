"use client";
import * as React from "react";
import { Field, FormStatus, type SaveStatus } from "@/components/shared/form-field";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { useSaveWhatsappSettingsMutation, useWhatsappSettings } from "@/hooks/use-settings";
import { WhatsAppCloudSection } from "./whatsapp-cloud-section";

const FIELDS = [
  { key: "WHATSAPP_TO", label: "Recipient Phone (with country code)" },
  { key: "TWILIO_ACCOUNT_SID", label: "Twilio Account SID" },
  { key: "TWILIO_AUTH_TOKEN", label: "Twilio Auth Token" },
  { key: "TWILIO_WHATSAPP_FROM", label: "Twilio WhatsApp From" },
  { key: "GREENAPI_ID", label: "Green API Instance ID" },
  { key: "GREENAPI_TOKEN", label: "Green API Token" },
  { key: "WHATSAPP_PHONE", label: "CallMeBot Phone" },
  { key: "WHATSAPP_APIKEY", label: "CallMeBot API Key" },
];

// Port of web/src/pages/Settings.tsx's WhatsAppTab — secret fields arrive
// pre-masked from the backend; a blank input keeps the current value
// (never overwrites with an empty string).
export function WhatsAppTab() {
  const { data, isLoading, isError, refetch } = useWhatsappSettings();
  const [form, setForm] = React.useState<Record<string, string>>({});
  const mutation = useSaveWhatsappSettingsMutation();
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
  if (isError || !data) return <ErrorState description="Could not load WhatsApp settings." onRetry={() => refetch()} />;

  return (
    <div>
      <p className="mb-4 rounded-[var(--radius-control)] border border-border bg-surface-muted px-4 py-2 text-sm text-foreground">
        Active provider: <b>{data.status.active_provider}</b> {!data.status.any_configured && "— none configured yet"}
      </p>
      <div className="grid max-w-xl grid-cols-2 gap-4">
        {FIELDS.map((f) => (
          <Field key={f.key} label={f.label}>
            <Input placeholder={data.config[f.key] || "Not set"} value={form[f.key] ?? ""} onChange={(e) => setForm({ ...form, [f.key]: e.target.value })} />
          </Field>
        ))}
      </div>
      <p className="mt-2 max-w-xl text-xs text-muted-foreground">Leave a field blank to keep its current value. Priority order: Twilio → Green API → CallMeBot.</p>
      <Button onClick={handleSave} disabled={mutation.isPending} className="mt-3">
        {mutation.isPending ? "Saving…" : "Save"}
      </Button>
      <FormStatus status={status} />

      {/* MASTER TASK v4, Phase 6 — a separate integration (Meta's own
          WhatsApp Cloud API, not the Twilio/Green API/CallMeBot sender
          configured above) — built in full but kept disabled. */}
      <WhatsAppCloudSection />
    </div>
  );
}
