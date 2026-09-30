"use client";
import * as React from "react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
  DialogClose,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useCreatePerformanceTask } from "@/hooks/use-business-performance";
import { describeError } from "@/lib/utils/error";

// Phase 60 Section 7 — converts a supported driver-analysis row into a
// real internal follow-up task, reusing the Phase 58/59 task store
// (agent_core.quotation_followup.followup_task_store, task_type
// "performance"). Preserves the source reference (the insight's real
// evidence) via related_reference/related_amount.
export function PerformanceTaskDialog({
  subject, relatedReference, relatedAmount, reasonHint, open, onOpenChange,
}: {
  subject: string; relatedReference: string; relatedAmount: number | null; reasonHint: string;
  open: boolean; onOpenChange: (o: boolean) => void;
}) {
  const createTask = useCreatePerformanceTask();
  const [assignedTo, setAssignedTo] = React.useState("");
  const [dueDate, setDueDate] = React.useState("");
  const [reason, setReason] = React.useState(reasonHint);
  const [error, setError] = React.useState<string | null>(null);
  const [created, setCreated] = React.useState(false);

  async function submit() {
    setError(null);
    if (!assignedTo.trim() || !dueDate) return;
    try {
      await createTask.mutateAsync({
        subject, relatedReference, relatedAmount, assignedTo: assignedTo.trim(), dueDate, reason: reason.trim(),
      });
      setCreated(true);
    } catch (err) {
      setError(describeError(err).description);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Create Follow-up Task</DialogTitle>
          <DialogDescription>{subject} — internal task only, never a customer message</DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          {created && <p className="text-xs text-success">Task created.</p>}
          <Input placeholder="Assign to (username)" value={assignedTo} onChange={(e) => setAssignedTo(e.target.value)} />
          <Input type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} />
          <Input placeholder="Reason" value={reason} onChange={(e) => setReason(e.target.value)} />
          {error && <p className="text-xs text-danger">{error}</p>}
        </div>
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="outline">Close</Button>
          </DialogClose>
          <Button onClick={submit} disabled={!assignedTo.trim() || !dueDate || createTask.isPending}>
            {createTask.isPending ? "Creating…" : "Create Task"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
