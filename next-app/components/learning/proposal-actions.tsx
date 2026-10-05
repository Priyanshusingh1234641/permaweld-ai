"use client";
import * as React from "react";
import { Check, X, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter, DialogClose } from "@/components/ui/dialog";
import { useExampleProposalActions } from "@/hooks/use-learning-review";
import type { ProposalStatus } from "@/lib/api/learning-review";
import { describeError } from "@/lib/utils/error";

type ActionKind = "approve" | "reject" | "delete";

const ACTION_META: Record<ActionKind, { label: string; icon: React.ComponentType<{ className?: string }>; variant: "default" | "destructive" }> = {
  approve: { label: "Approve", icon: Check, variant: "default" },
  reject: { label: "Reject", icon: X, variant: "destructive" },
  delete: { label: "Delete", icon: Trash2, variant: "destructive" },
};

// Phase 67 — mirrors components/approvals/approval-actions.tsx's own
// confirm-dialog-before-anything-happens pattern exactly (same Dialog
// primitives, same never-optimistic-update discipline via
// useExampleProposalActions' onSuccess-only invalidation). The state
// machine here is simpler than Approval Center's (no under_review/
// execute) — PENDING may be approved, rejected, or deleted; APPROVED/
// REJECTED may still be deleted (matches the backend, which places no
// status restriction on delete).
export function ProposalActions({ proposalId, status }: { proposalId: string; status: ProposalStatus }) {
  const { approve, reject, remove } = useExampleProposalActions();
  const [openAction, setOpenAction] = React.useState<ActionKind | null>(null);
  const [note, setNote] = React.useState("");
  const [error, setError] = React.useState<string | null>(null);

  const available: ActionKind[] = status === "PENDING" ? ["approve", "reject", "delete"] : ["delete"];

  async function handleConfirm() {
    setError(null);
    try {
      if (openAction === "approve") await approve.mutateAsync({ proposalId, note: note || undefined });
      if (openAction === "reject") await reject.mutateAsync({ proposalId, note: note || undefined });
      if (openAction === "delete") await remove.mutateAsync(proposalId);
      setOpenAction(null);
      setNote("");
    } catch (err) {
      setError(describeError(err).description);
    }
  }

  const isPending = approve.isPending || reject.isPending || remove.isPending;

  return (
    <div className="flex flex-wrap gap-2">
      {available.map((kind) => {
        const meta = ACTION_META[kind];
        return (
          <Button
            key={kind}
            size="sm"
            variant={meta.variant}
            onClick={() => {
              setError(null);
              setOpenAction(kind);
            }}
          >
            <meta.icon className="size-3.5" />
            {meta.label}
          </Button>
        );
      })}

      <Dialog open={openAction !== null} onOpenChange={(open) => !open && setOpenAction(null)}>
        <DialogContent>
          {openAction && (
            <>
              <DialogHeader>
                <DialogTitle>{ACTION_META[openAction].label} this proposal?</DialogTitle>
                <DialogDescription>
                  {openAction === "approve" &&
                    "Marks this one example as approved for inclusion in a future training dataset snapshot. It does not change the AI's behaviour by itself — nothing is trained or learned until a snapshot is created and real training infrastructure exists to use it."}
                  {openAction === "reject" && "Marks this proposal as reviewed and rejected. It will never be included in a dataset snapshot."}
                  {openAction === "delete" && "Permanently removes this proposal record. This cannot be undone."}
                </DialogDescription>
              </DialogHeader>

              {openAction !== "delete" && (
                <div className="space-y-1.5">
                  <Label htmlFor="proposal-review-note">Note (optional)</Label>
                  <Input id="proposal-review-note" value={note} onChange={(e) => setNote(e.target.value)} />
                </div>
              )}

              {error && <p className="mt-2 text-sm text-danger">{error}</p>}

              <DialogFooter>
                <DialogClose asChild>
                  <Button variant="outline">Cancel</Button>
                </DialogClose>
                <Button variant={ACTION_META[openAction].variant} onClick={handleConfirm} disabled={isPending}>
                  {isPending ? "Working…" : `Confirm ${ACTION_META[openAction].label.toLowerCase()}`}
                </Button>
              </DialogFooter>
            </>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
