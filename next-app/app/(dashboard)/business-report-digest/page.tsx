"use client";
import * as React from "react";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { CardSkeleton, ErrorState, EmptyState } from "@/components/shared/state-views";
import { Mail } from "lucide-react";
import { useBusinessReportDigestPreview, useQueueBusinessReportTestSendMutation, useTestOutbox } from "@/hooks/use-business-report-digest";
import { formatDateTime } from "@/lib/utils/format";

const SECTION_TITLES: Record<string, string> = {
  sales: "Sales",
  outstanding: "Outstanding",
  collections: "Collections",
  stock: "Stock",
  dispatch_where: "Dispatch (by location — proxy)",
  tenders: "Tenders",
  approvals: "Approvals",
  risks: "Top Risks",
  actions: "Recommended Actions",
  kal_ke_3_kaam: "Kal Ke 3 Kaam (Tomorrow's Top 3 Tasks)",
};

// MASTER TASK v3, Part 6 — MD Briefing + Daily Business Report. This page
// is the GATE 4 deliverable: a live preview of today's digest (every
// section computed from real, already-authoritative sources — nothing
// fabricated), plus the TEST MODE outbox so the owner can see exactly
// what would have been sent. "Queue test send" below NEVER sends a real
// email/WhatsApp/SMS to anyone — it only appends to the local outbox
// (agent_core/notifications/test_mode_outbox.py has no code path to a
// real sender at all). Live sending stays OFF until the owner explicitly
// builds and wires that separately.
export function BusinessReportDigestContent() {
  usePageHeader("Business Report Digest", "TEST MODE only — nothing on this page is ever sent to a real recipient");
  const preview = useBusinessReportDigestPreview();
  const queueMutation = useQueueBusinessReportTestSendMutation();
  const outbox = useTestOutbox({ limit: 20 });

  if (preview.isLoading) return <CardSkeleton />;
  if (preview.isError || !preview.data) {
    return <ErrorState description="Could not load today's business report digest." onRetry={() => preview.refetch()} />;
  }

  const { report, subject, body_text: bodyText, generated_at: generatedAt } = preview.data;
  const sectionKeys = Object.keys(report.sections).filter((k) => (report.sections[k] ?? []).length > 0);

  return (
    <div className="ai-workspace space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Today&rsquo;s Digest Preview</CardTitle>
          <CardDescription>
            Generated {formatDateTime(generatedAt)}. Scheduled automatically at 7 PM Monday-Saturday (TEST MODE) — this preview
            recomputes live, any time, for review before that.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap gap-2">
            {sectionKeys.map((key) => (
              <span key={key} className="rounded-full border border-border bg-surface-muted px-2.5 py-0.5 text-xs text-muted-foreground">
                {SECTION_TITLES[key] ?? key}
              </span>
            ))}
          </div>

          <div className="space-y-4">
            {sectionKeys.map((key) => (
              <div key={key}>
                <p className="text-sm font-semibold text-foreground">{SECTION_TITLES[key] ?? key}</p>
                <ul className="mt-1 space-y-0.5">
                  {report.sections[key].map((line, i) => (
                    <li key={i} className="text-sm text-muted-foreground">
                      {line}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>

          <Button onClick={() => queueMutation.mutate()} disabled={queueMutation.isPending}>
            {queueMutation.isPending ? "Queueing..." : "Queue test send (TEST MODE)"}
          </Button>
          {queueMutation.data && (
            <p className="text-xs text-muted-foreground">
              Queued to the local TEST MODE outbox (id {queueMutation.data.outbox_id}) — nothing was actually sent.
            </p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Rendered Email (sample)</CardTitle>
          <CardDescription>Subject: {subject}</CardDescription>
        </CardHeader>
        <CardContent>
          <pre className="max-h-96 overflow-auto whitespace-pre-wrap rounded-[var(--radius-control)] border border-border bg-surface-muted p-3 text-xs text-foreground">
            {bodyText}
          </pre>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>TEST MODE Outbox</CardTitle>
          <CardDescription>
            Every notification queued by Parts 4/6/8 of this task (stock alerts, this daily report, collections/tender drafts) —
            all marked TEST_MODE, never actually delivered.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {outbox.isLoading && <CardSkeleton />}
          {outbox.isError && <ErrorState description="Could not load the TEST MODE outbox." onRetry={() => outbox.refetch()} />}
          {outbox.data && outbox.data.records.length === 0 && (
            <EmptyState icon={Mail} title="Outbox is empty" description="Nothing has been queued yet." />
          )}
          {outbox.data && outbox.data.records.length > 0 && (
            <ul className="space-y-2">
              {outbox.data.records.map((r) => (
                <li key={r.id} className="rounded-[var(--radius-control)] border border-border p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-medium text-foreground">{r.subject ?? "(no subject)"}</span>
                    <span className="whitespace-nowrap text-xs text-muted-foreground">{formatDateTime(r.queued_at)}</span>
                  </div>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {r.channel} to {r.to.join(", ")} — source: {r.source}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export default function BusinessReportDigestPage() {
  return (
    <RequireRole allow={["md"]}>
      <BusinessReportDigestContent />
    </RequireRole>
  );
}
