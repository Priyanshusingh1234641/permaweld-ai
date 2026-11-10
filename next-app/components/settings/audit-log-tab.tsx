"use client";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState, SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { ShieldAlert } from "lucide-react";
import { useAuditLogEntries, useAuditLogVerify } from "@/hooks/use-audit-log";

// MASTER TASK v4, Phase 7 — the hash-chained, append-only audit log.
// Every approve/reject decision across Phases 1-6 (plus the pre-
// existing ApprovalEngine) is recorded here. "Verify chain" recomputes
// every entry's hash live — a tampered or deleted entry shows up as a
// real, named break, never a silent pass.
export function AuditLogTab() {
  const entries = useAuditLogEntries(100, 0);
  const verify = useAuditLogVerify();

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>Chain Integrity</CardTitle>
          <CardDescription>Recomputes every entry&rsquo;s hash from its own stored content — a tamper or deletion is detected, not assumed absent.</CardDescription>
        </CardHeader>
        <CardContent className="flex items-center gap-3">
          {verify.isLoading && <SectionSkeleton rows={1} />}
          {verify.data && (
            <>
              <Badge variant={verify.data.valid ? "success" : "danger"}>{verify.data.valid ? "Chain intact" : "Chain broken"}</Badge>
              <span className="text-xs text-muted-foreground">
                {verify.data.total_entries} entr{verify.data.total_entries === 1 ? "y" : "ies"}
                {!verify.data.valid && verify.data.broken_at_seq !== null && ` — break at seq ${verify.data.broken_at_seq}: ${verify.data.reason}`}
              </span>
            </>
          )}
          <Button size="sm" variant="outline" onClick={() => verify.refetch()} disabled={verify.isFetching}>
            Re-verify
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Audit Log</CardTitle>
          <CardDescription>Every approve/reject decision across the app, newest first.</CardDescription>
        </CardHeader>
        <CardContent className="p-0">
          {entries.isLoading && <SectionSkeleton rows={4} />}
          {entries.isError && <ErrorState description="Could not load the audit log." onRetry={() => entries.refetch()} />}
          {entries.data && entries.data.entries.length === 0 && (
            <EmptyState icon={ShieldAlert} title="No audit entries yet" description="Decisions appear here as they happen." />
          )}
          {entries.data && entries.data.entries.length > 0 && (
            <ul className="divide-y divide-border">
              {entries.data.entries.map((e) => (
                <li key={e.seq} className="p-4 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-foreground">{e.action}</span>
                    <span className="text-muted-foreground">{new Date(e.timestamp).toLocaleString("en-IN")}</span>
                  </div>
                  <p className="mt-1 text-muted-foreground">
                    by {e.actor}
                    {typeof e.details.reason === "string" && e.details.reason ? ` — ${e.details.reason}` : ""}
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
