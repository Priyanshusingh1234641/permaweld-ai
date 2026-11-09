"use client";
import * as React from "react";
import { AlertTriangle, ShieldAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import {
  useConfirmDispatchMutation,
  useDispatchLedger,
  useInitializeOpeningSnapshotMutation,
  useOpeningSnapshot,
  useQuarantineList,
} from "@/hooks/use-dispatch-ledger";
import { describeError } from "@/lib/utils/error";
import type { DispatchLedgerEntry, DispatchLedgerStatus } from "@/types/dispatch-ledger";

// Confirmed Dispatch Stock Ledger — Stock Quantity Update directive.
// Separate, additive stock-write surface alongside the Sales tab's import
// (which only ever creates the review-state rows shown here — see
// fastapi_service/services/dispatch_ledger.py for the full design). Every
// confirm action re-validates and re-computes the calculated balance
// server-side; nothing here is trusted client-side.

const STATUS_LABEL: Record<DispatchLedgerStatus, { label: string; variant: "success" | "neutral" | "warning" | "danger" }> = {
  pending_confirmation: { label: "Pending confirmation", variant: "neutral" },
  confirmed: { label: "Confirmed", variant: "success" },
  insufficient_stock_review: { label: "Insufficient stock — review", variant: "danger" },
  unmapped_product_review: { label: "Unmapped product — review", variant: "warning" },
  ambiguous_product_review: { label: "Ambiguous product — review", variant: "warning" },
  reconciliation_required: { label: "Reconciliation required", variant: "warning" },
};

function OpeningSnapshotCard() {
  const { data, isLoading, isError, refetch } = useOpeningSnapshot();
  const initMutation = useInitializeOpeningSnapshotMutation();

  if (isLoading) return <CardSkeleton />;
  if (isError) return <ErrorState description="Could not load the opening stock snapshot." onRetry={() => refetch()} />;

  if (!data?.initialized || !data.snapshot) {
    return (
      <Card className="border-warning/30">
        <CardContent className="space-y-2 p-5">
          <p className="flex items-center gap-1.5 text-sm font-semibold text-warning">
            <ShieldAlert className="size-4" /> No opening stock snapshot yet
          </p>
          <p className="text-xs text-muted-foreground">
            Calculated stock cannot be computed for any product until an opening snapshot is captured — this is a
            one-time, explicit cutoff (today&apos;s date, the Excel Balance at this moment), never inferred
            automatically. Until then, every dispatch candidate below shows &quot;Reconciliation required&quot;
            instead of a number.
          </p>
          <Button size="sm" onClick={() => initMutation.mutate()} disabled={initMutation.isPending}>
            {initMutation.isPending ? "Capturing..." : "Capture opening stock snapshot"}
          </Button>
          {initMutation.isError && <p className="text-xs text-danger">{describeError(initMutation.error).description}</p>}
        </CardContent>
      </Card>
    );
  }

  const snap = data.snapshot;
  return (
    <Card>
      <CardContent className="flex items-center justify-between gap-4 p-5">
        <div>
          <p className="text-xs tracking-wide text-muted-foreground">Opening stock cutoff</p>
          <p className="text-sm font-semibold text-foreground">
            {snap.cutoff_date} · {snap.product_count} products · captured by {snap.captured_by}
          </p>
        </div>
      </CardContent>
    </Card>
  );
}

function LedgerRow({ entry }: { entry: DispatchLedgerEntry }) {
  const confirmMutation = useConfirmDispatchMutation();
  const badge = STATUS_LABEL[entry.status];
  const canConfirm = entry.status === "pending_confirmation" || entry.status === "insufficient_stock_review";

  return (
    <tr className="border-t border-border">
      <td className="p-2">{entry.date}</td>
      <td className="p-2">{entry.client_name}</td>
      <td className="p-2">{entry.product_name_raw}</td>
      <td className="p-2 text-right tabular-nums">{entry.quantity}</td>
      <td className="p-2">{entry.source_reference}</td>
      <td className="p-2">
        <Badge variant={badge.variant}>{badge.label}</Badge>
      </td>
      <td className="p-2">
        {canConfirm && (
          <Button
            size="sm"
            variant="outline"
            onClick={() => confirmMutation.mutate(entry.ledger_id)}
            disabled={confirmMutation.isPending}
          >
            Confirm dispatch
          </Button>
        )}
        {confirmMutation.isError && confirmMutation.variables === entry.ledger_id && (
          <p className="mt-1 max-w-xs text-xs text-danger">{describeError(confirmMutation.error).description}</p>
        )}
      </td>
    </tr>
  );
}

function LedgerTable({ entries }: { entries: DispatchLedgerEntry[] }) {
  if (entries.length === 0) {
    return <p className="p-4 text-sm text-muted-foreground">No dispatch candidates in this status.</p>;
  }
  return (
    <div className="overflow-x-auto rounded-[var(--radius-control)] border border-border">
      <table className="w-full text-left text-xs">
        <thead className="bg-surface-muted text-muted-foreground">
          <tr>
            <th className="p-2">Date</th>
            <th className="p-2">Client</th>
            <th className="p-2">Product</th>
            <th className="p-2 text-right">Qty</th>
            <th className="p-2">Reference</th>
            <th className="p-2">Status</th>
            <th className="p-2">Action</th>
          </tr>
        </thead>
        <tbody>
          {entries.map((e) => (
            <LedgerRow key={e.ledger_id} entry={e} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function QuarantineCard() {
  const { data, isLoading, isError, refetch } = useQuarantineList();
  if (isLoading) return <CardSkeleton />;
  if (isError) return <ErrorState description="Could not load the quarantine list." onRetry={() => refetch()} />;
  const entries = data?.entries ?? [];
  if (entries.length === 0) return null;

  return (
    <Card className="border-border">
      <CardContent className="space-y-3 p-5">
        <p className="flex items-center gap-1.5 text-sm font-semibold text-foreground">
          <AlertTriangle className="size-4 text-warning" /> Quarantined historical dispatch entries ({entries.length})
        </p>
        <p className="text-xs text-muted-foreground">
          These entries in the legacy dispatch log are excluded from calculated-stock reporting pending manual
          verification. The original records are unchanged — this is a read-only review list.
        </p>
        <ul className="space-y-2">
          {entries.map((q) => (
            <li key={q.fingerprint} className="rounded-[var(--radius-control)] border border-border p-2 text-xs">
              <p className="font-medium text-foreground">
                {String(q.original_record.product_name)} — qty {String(q.original_record.quantity)} (
                {String(q.original_record.reference)})
              </p>
              <p className="mt-1 text-muted-foreground">{q.reason}</p>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}

export function DispatchLedgerPanel() {
  const { data, isLoading, isError, refetch } = useDispatchLedger();

  return (
    <div className="space-y-6">
      <OpeningSnapshotCard />

      <div>
        <p className="mb-2 text-sm font-semibold text-foreground">Dispatch candidates</p>
        {isLoading && <CardSkeleton />}
        {isError && <ErrorState description="Could not load the dispatch ledger." onRetry={() => refetch()} />}
        {data && <LedgerTable entries={data.entries} />}
      </div>

      <QuarantineCard />
    </div>
  );
}
