"use client";
import * as React from "react";
import { Check, X, PlayCircle, Eye } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
  DialogClose,
} from "@/components/ui/dialog";
import { useApprovalActions } from "@/hooks/use-approvals";
import { SAFE_ACTION_TYPES, VALID_TRANSITIONS, type ApprovalState } from "@/types/approvals";
import { describeError } from "@/lib/utils/error";

type ActionKind = "review" | "approve" | "reject" | "execute";

const ACTION_META: Record<ActionKind, { label: string; icon: React.ComponentType<{ className?: string }>; variant: "default" | "destructive" | "outline" }> = {
  review: { label: "Begin review", icon: Eye, variant: "outline" },
  approve: { label: "Approve", icon: Check, variant: "default" },
  reject: { label: "Reject", icon: X, variant: "destructive" },
  execute: { label: "Execute safe action", icon: PlayCircle, variant: "default" },
};

// Part 10 "Approval Actions" — only offered when the state machine (mirrored
// from agent_core/approval/approval_rules.py::VALID_TRANSITIONS) actually
// allows it; every action requires an explicit confirmation dialog before
// firing, and never optimistically updates — see useApprovalActions, which
// only invalidates and refetches on success.
export function ApprovalActions({ approvalId, state }: { approvalId: string; state: ApprovalState }) {
  const { review, approve, reject, execute } = useApprovalActions(approvalId);
  const [openAction, setOpenAction] = React.useState<ActionKind | null>(null);
  const [note, setNote] = React.useState("");
  const [actionType, setActionType] = React.useState(SAFE_ACTION_TYPES[0].value);
  const [error, setError] = React.useState<string | null>(null);

  const canReview = VALID_TRANSITIONS[state].includes("under_review");
  const canApprove = VALID_TRANSITIONS[state].includes("approved");
  const canReject = VALID_TRANSITIONS[state].includes("rejected");
  const canExecute = state === "approved";

  const available: ActionKind[] = [
    ...(canReview ? (["review"] as const) : []),
    ...(canApprove ? (["approve"] as const) : []),
    ...(canReject ? (["reject"] as const) : []),
    ...(canExecute ? (["execute"] as const) : []),
  ];

  if (available.length === 0) return null;

  async function handleConfirm() {
    setError(null);
    try {
      if (openAction === "review") await review.mutateAsync(note || undefined);
      if (openAction === "approve") await approve.mutateAsync(note || undefined);
      if (openAction === "reject") await reject.mutateAsync(note || undefined);
      if (openAction === "execute") await execute.mutateAsync(actionType);
      setOpenAction(null);
      setNote("");
    } catch (err) {
      setError(describeError(err).description);
    }
  }

  const isPending = review.isPending || approve.isPending || reject.isPending || execute.isPending;

  return (
    <div className="flex flex-wrap gap-2">
      {available.map((kind) => {
        const meta = ACTION_META[kind];
        return (
          <Button
            key={kind}
            variant={meta.variant}
            onClick={() => {
              setError(null);
              setOpenAction(kind);
            }}
          >
            <meta.icon className="size-4" />
            {meta.label}
          </Button>
        );
      })}

      <Dialog open={openAction !== null} onOpenChange={(open) => !open && setOpenAction(null)}>
        <DialogContent>
          {openAction && (
            <>
              <DialogHeader>
                <DialogTitle>{ACTION_META[openAction].label}?</DialogTitle>
                <DialogDescription>
                  {openAction === "execute"
                    ? "This will attempt to create a durable, record-only safe action. It never modifies business data, Tally, invoices, or sends any message."
                    : "This decision is recorded in the approval's audit trail and cannot be undone."}
                </DialogDescription>
              </DialogHeader>

              {openAction === "execute" ? (
                <div className="space-y-1.5">
                  <Label>Safe action type</Label>
                  <Select value={actionType} onValueChange={(v) => setActionType(v as typeof actionType)}>
                    <SelectTrigger>
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {SAFE_ACTION_TYPES.map((a) => (
                        <SelectItem key={a.value} value={a.value}>
                          {a.label}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
              ) : (
                <div className="space-y-1.5">
                  <Label htmlFor="approval-note">Note (optional)</Label>
                  <Input id="approval-note" value={note} onChange={(e) => setNote(e.target.value)} />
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
