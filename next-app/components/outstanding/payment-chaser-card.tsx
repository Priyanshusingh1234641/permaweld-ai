"use client";
import * as React from "react";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { EmptyState, SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { RiskBadge, Badge } from "@/components/ui/badge";
import { MessageSquareWarning } from "lucide-react";
import { useAuthStore } from "@/stores/auth-store";
import { describeError } from "@/lib/utils/error";
import { formatInr } from "@/lib/utils/format";
import {
  useApproveChaserDraftMutation,
  useChaserDrafts,
  useDisputeFlags,
  useGenerateChaserDraftsMutation,
  useRejectChaserDraftMutation,
  useSetDisputeFlagMutation,
} from "@/hooks/use-payment-chaser";
import type { PaymentChaserDraft } from "@/types/payment-chaser";

const RISK_LEVEL: Record<string, "low" | "medium" | "high" | "critical"> = {
  LOW: "low",
  MEDIUM: "medium",
  HIGH: "high",
  CRITICAL: "critical",
};

const SKIP_REASON_LABEL: Record<string, string> = {
  dispute_flagged: "under dispute",
  recent_receipt: "recently paid",
  in_cooldown: "reminded recently",
  draft_already_pending: "already has a pending draft",
};

// MASTER TASK v4, Phase 2 — Payment Chaser (extends the existing
// Collections Agent). Tiered, bilingual, multi-channel reminder drafts
// — nothing here is ever sent to a real recipient; approving only ever
// queues the chosen variant to the local TEST MODE outbox.
function ChaserDraftCard({ record }: { record: PaymentChaserDraft }) {
  const role = useAuthStore((s) => s.user?.role);
  const isMd = role === "md";
  const approveMutation = useApproveChaserDraftMutation();
  const rejectMutation = useRejectChaserDraftMutation();
  const [channel, setChannel] = React.useState<"email" | "whatsapp">("email");
  const [language, setLanguage] = React.useState<"en" | "hi">("en");

  const { chaser } = record;
  const variant = chaser.variants[`${language}_${channel}` as keyof typeof chaser.variants];

  return (
    <Card>
      <CardContent className="space-y-3 p-5">
        <div className="flex items-center justify-between gap-2">
          <div>
            <p className="text-sm font-semibold text-foreground">{chaser.client_name}</p>
            <p className="text-xs text-muted-foreground">
              {formatInr(chaser.total_outstanding)}
              {chaser.overdue_days ? ` · overdue ${chaser.overdue_days} day(s)` : ""}
            </p>
          </div>
          <div className="flex items-center gap-1.5">
            <RiskBadge level={RISK_LEVEL[chaser.risk] ?? "medium"} />
            <Badge variant={chaser.tier === 3 ? "danger" : chaser.tier === 2 ? "warning" : "neutral"}>Tier {chaser.tier}</Badge>
            {record.status === "approved" && <Badge variant="success">Approved</Badge>}
            {record.status === "rejected" && <Badge variant="danger">Rejected</Badge>}
          </div>
        </div>

        {record.status === "draft" && isMd && (
          <div className="space-y-2 border-t border-border pt-3">
            <div className="flex flex-wrap items-center gap-2">
              <select
                className="rounded-[var(--radius-control)] border border-border bg-surface px-2 py-1.5 text-xs"
                value={channel}
                onChange={(e) => setChannel(e.target.value as "email" | "whatsapp")}
              >
                <option value="email">Email</option>
                <option value="whatsapp">WhatsApp</option>
              </select>
              <select
                className="rounded-[var(--radius-control)] border border-border bg-surface px-2 py-1.5 text-xs"
                value={language}
                onChange={(e) => setLanguage(e.target.value as "en" | "hi")}
              >
                <option value="en">English</option>
                <option value="hi">Hindi</option>
              </select>
            </div>
            <div className="rounded-[var(--radius-control)] border border-border bg-surface-muted p-3">
              {variant.subject && <p className="text-xs font-medium text-foreground">{variant.subject}</p>}
              <p className="mt-1 whitespace-pre-wrap text-xs text-muted-foreground">{variant.body}</p>
            </div>
            <div className="flex items-center gap-2">
              <Button
                size="sm"
                onClick={() => approveMutation.mutate({ draftId: record.draft_id, channel, language })}
                disabled={approveMutation.isPending}
              >
                {approveMutation.isPending ? "Approving..." : "Approve & queue (TEST MODE)"}
              </Button>
              <Button size="sm" variant="outline" onClick={() => rejectMutation.mutate(record.draft_id)} disabled={rejectMutation.isPending}>
                Reject
              </Button>
            </div>
            {approveMutation.isError && <p className="text-xs text-danger">{describeError(approveMutation.error).description}</p>}
          </div>
        )}
        {record.status === "draft" && !isMd && (
          <p className="border-t border-border pt-3 text-xs text-muted-foreground">Waiting for MD to approve or reject.</p>
        )}
        {record.status === "approved" && (
          <p className="border-t border-border pt-3 text-xs text-muted-foreground">
            Queued as {record.sent_language === "hi" ? "Hindi" : "English"} {record.sent_channel} to the TEST MODE outbox — nothing was
            actually sent.
          </p>
        )}
      </CardContent>
    </Card>
  );
}

function DisputeFlagForm() {
  const [clientName, setClientName] = React.useState("");
  const [reason, setReason] = React.useState("");
  const flags = useDisputeFlags();
  const setFlag = useSetDisputeFlagMutation();

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end gap-2">
        <Input value={clientName} onChange={(e) => setClientName(e.target.value)} placeholder="Client name" className="max-w-xs" />
        <Input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reason (optional)" className="max-w-xs" />
        <Button
          size="sm"
          variant="outline"
          onClick={() => setFlag.mutate({ clientName: clientName.trim(), flagged: true, reason: reason.trim() })}
          disabled={!clientName.trim() || setFlag.isPending}
        >
          Flag as disputed
        </Button>
      </div>
      {flags.data && flags.data.flags.filter((f) => f.flagged).length > 0 && (
        <ul className="space-y-1.5">
          {flags.data.flags
            .filter((f) => f.flagged)
            .map((f) => (
              <li key={f.customer_key} className="flex items-center justify-between rounded-[var(--radius-control)] border border-border p-2 text-xs">
                <span className="text-foreground">
                  {f.client_name}
                  {f.reason ? ` — ${f.reason}` : ""}
                </span>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => setFlag.mutate({ clientName: f.client_name, flagged: false })}
                  disabled={setFlag.isPending}
                >
                  Clear
                </Button>
              </li>
            ))}
        </ul>
      )}
    </div>
  );
}

export function PaymentChaserCard() {
  const role = useAuthStore((s) => s.user?.role);
  const isMd = role === "md";
  const drafts = useChaserDrafts("draft");
  const generateMutation = useGenerateChaserDraftsMutation();

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>Payment Chaser (TEST MODE)</CardTitle>
          <CardDescription>
            Tiered, bilingual payment-reminder drafts for high/critical-risk customers — nothing here is ever sent to a real recipient.
            A customer with a recent receipt, an active dispute flag, or still inside its own reminder cooldown is never offered a new
            draft.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <Button size="sm" onClick={() => generateMutation.mutate()} disabled={generateMutation.isPending}>
            {generateMutation.isPending ? "Generating..." : "Generate drafts"}
          </Button>
          {generateMutation.data && (
            <p className="text-xs text-muted-foreground">
              {generateMutation.data.created.length} draft(s) created.
              {generateMutation.data.skipped.length > 0 && (
                <>
                  {" "}
                  Skipped {generateMutation.data.skipped.length}:{" "}
                  {generateMutation.data.skipped.map((s) => `${s.client_name} (${SKIP_REASON_LABEL[s.reason] ?? s.reason})`).join(", ")}
                </>
              )}
            </p>
          )}

          {drafts.isLoading && <SectionSkeleton rows={2} />}
          {drafts.isError && <ErrorState description="Could not load payment chaser drafts." onRetry={() => drafts.refetch()} />}
          {drafts.data && drafts.data.drafts.length === 0 && (
            <EmptyState icon={MessageSquareWarning} title="No pending reminder drafts" description="Generate drafts above to see them here." />
          )}
          {drafts.data?.drafts.map((record) => <ChaserDraftCard key={record.draft_id} record={record} />)}
        </CardContent>
      </Card>

      {isMd && (
        <Card>
          <CardHeader>
            <CardTitle>Dispute Flags</CardTitle>
            <CardDescription>md-only. A flagged customer is never offered a payment-chaser draft.</CardDescription>
          </CardHeader>
          <CardContent>
            <DisputeFlagForm />
          </CardContent>
        </Card>
      )}
    </div>
  );
}
