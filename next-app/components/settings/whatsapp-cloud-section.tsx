"use client";
import * as React from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SectionSkeleton, ErrorState, EmptyState } from "@/components/shared/state-views";
import { MessageCircle } from "lucide-react";
import {
  useApproveWhatsAppOutboundDraftMutation,
  useQueueWhatsAppOutboundDraftMutation,
  useRejectWhatsAppOutboundDraftMutation,
  useWhatsAppCloudStatus,
  useWhatsAppOutboundDrafts,
} from "@/hooks/use-whatsapp-cloud";

// MASTER TASK v4, Phase 6 — WhatsApp Cloud API. Built in full but kept
// structurally disabled — this section only ever shows status and
// lets an MD exercise the approval flow; approving still can never
// send a real message while whatsapp_enabled is false below (it
// records a TEST MODE outbox entry instead, same as every other
// outbound path in this app).
export function WhatsAppCloudSection() {
  const status = useWhatsAppCloudStatus();
  const draftsQuery = useWhatsAppOutboundDrafts("draft");
  const queueMutation = useQueueWhatsAppOutboundDraftMutation();
  const approveMutation = useApproveWhatsAppOutboundDraftMutation();
  const rejectMutation = useRejectWhatsAppOutboundDraftMutation();

  const [template, setTemplate] = React.useState("");
  const [toNumber, setToNumber] = React.useState("");
  // Derived, not effect-driven: defaults to the first approved template
  // once status loads, without a setState-in-effect render cascade.
  const effectiveTemplate = template || status.data?.approved_templates[0] || "";

  async function handleQueue() {
    if (!effectiveTemplate || !toNumber.trim()) return;
    await queueMutation.mutateAsync({ templateName: effectiveTemplate, toNumber: toNumber.trim(), params: {} });
    setToNumber("");
  }

  if (status.isLoading) return <SectionSkeleton rows={3} />;
  if (status.isError || !status.data) return <ErrorState description="Could not load WhatsApp Cloud API status." onRetry={() => status.refetch()} />;

  return (
    <div className="mt-8 border-t border-border pt-6">
      <div className="mb-3 flex items-center gap-2">
        <MessageCircle className="size-4 text-muted-foreground" />
        <h3 className="text-sm font-semibold text-foreground">WhatsApp Cloud API (built, disabled)</h3>
      </div>
      <div className="mb-3 flex flex-wrap items-center gap-2 text-xs">
        <Badge variant={status.data.whatsapp_enabled ? "success" : "neutral"}>
          {status.data.whatsapp_enabled ? "enabled" : "disabled"}
        </Badge>
        <Badge variant={status.data.kill_switch_active ? "danger" : "neutral"}>
          kill switch {status.data.kill_switch_active ? "active" : "off"}
        </Badge>
        {!status.data.configured.app_secret && <Badge variant="warning">app secret not configured</Badge>}
        {!status.data.configured.verify_token && <Badge variant="warning">verify token not configured</Badge>}
      </div>

      <div className="flex max-w-xl flex-wrap items-end gap-2">
        <select
          className="rounded-[var(--radius-control)] border border-border bg-surface px-2 py-1.5 text-xs"
          value={effectiveTemplate}
          onChange={(e) => setTemplate(e.target.value)}
        >
          {status.data.approved_templates.map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </select>
        <Input value={toNumber} onChange={(e) => setToNumber(e.target.value)} placeholder="Recipient number" className="max-w-[160px]" />
        <Button size="sm" onClick={handleQueue} disabled={!effectiveTemplate || !toNumber.trim() || queueMutation.isPending}>
          Queue draft
        </Button>
      </div>

      {draftsQuery.isLoading && <SectionSkeleton rows={1} />}
      {draftsQuery.data && draftsQuery.data.drafts.length === 0 && (
        <EmptyState icon={MessageCircle} title="No pending outbound drafts" description="Queue one above to exercise the approval flow." />
      )}
      {draftsQuery.data && draftsQuery.data.drafts.length > 0 && (
        <ul className="mt-3 space-y-2">
          {draftsQuery.data.drafts.map((d) => (
            <li key={d.draft_id} className="flex items-center justify-between rounded-[var(--radius-control)] border border-border p-2 text-xs">
              <span className="text-foreground">
                {d.template_name} → {d.to_number}
              </span>
              <div className="flex items-center gap-2">
                <Button size="sm" onClick={() => approveMutation.mutate(d.draft_id)} disabled={approveMutation.isPending}>
                  Approve
                </Button>
                <Button size="sm" variant="outline" onClick={() => rejectMutation.mutate(d.draft_id)} disabled={rejectMutation.isPending}>
                  Reject
                </Button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
