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
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SectionSkeleton } from "@/components/shared/state-views";
import { useCreateCollectionTask, useRecordedReceipts } from "@/hooks/use-collection-intelligence";
import { formatInr } from "@/lib/utils/format";
import { describeError } from "@/lib/utils/error";

function formatDate(iso: string | null): string {
  if (!iso) return "Unknown date";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat("en-IN", { day: "2-digit", month: "short", year: "numeric" }).format(d);
}

export function CollectionDetailDialog({
  clientName, customerKey, outstandingAmount, open, onOpenChange,
}: {
  clientName: string; customerKey: string | null; outstandingAmount: number;
  open: boolean; onOpenChange: (o: boolean) => void;
}) {
  const receipts = useRecordedReceipts(open ? clientName : null);
  const createTask = useCreateCollectionTask();
  const [taskAssignee, setTaskAssignee] = React.useState("");
  const [taskDue, setTaskDue] = React.useState("");
  const [taskReason, setTaskReason] = React.useState("");
  const [error, setError] = React.useState<string | null>(null);
  const [created, setCreated] = React.useState(false);

  async function addTask() {
    setError(null);
    if (!taskAssignee.trim() || !taskDue) return;
    try {
      await createTask.mutateAsync({
        customerName: clientName, customerKey, assignedTo: taskAssignee.trim(), dueDate: taskDue,
        reason: taskReason.trim(), relatedAmount: outstandingAmount,
      });
      setTaskAssignee("");
      setTaskDue("");
      setTaskReason("");
      setCreated(true);
    } catch (err) {
      setError(describeError(err).description);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{clientName}</DialogTitle>
          <DialogDescription>Recorded receipts and collection follow-up</DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <p className="text-sm text-foreground">
            Outstanding: <span className="font-medium">{formatInr(outstandingAmount)}</span>
          </p>

          {receipts.isLoading && <SectionSkeleton rows={2} />}
          {receipts.isError && <p className="text-xs text-danger">Could not load recorded receipts.</p>}
          {receipts.data && (
            <>
              <div>
                <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                  Tally Receipts/Payments ({receipts.data.tally_vouchers.length})
                </p>
                <p className="mb-1 text-xs text-muted-foreground">{receipts.data.tally_vouchers_note}</p>
                {receipts.data.tally_vouchers.length === 0 ? (
                  <p className="text-xs text-muted-foreground">No Tally receipt/payment vouchers found for this customer.</p>
                ) : (
                  <ul className="space-y-1">
                    {receipts.data.tally_vouchers.map((v, i) => (
                      <li key={i} className="text-xs text-foreground">
                        <Badge variant="neutral">{v.event_type}</Badge> {formatDate(v.date)} — {formatInr(v.amount ?? 0)}
                        {v.voucher_no ? ` — ${v.voucher_no}` : ""}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="border-t border-border pt-3">
                <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                  Manual desk3 Entries ({receipts.data.manual_entries.length})
                </p>
                <p className="mb-1 text-xs text-muted-foreground">{receipts.data.manual_entries_note}</p>
                {receipts.data.manual_entries.length === 0 ? (
                  <p className="text-xs text-muted-foreground">No manually recorded payment entries for this customer.</p>
                ) : (
                  <ul className="space-y-1">
                    {receipts.data.manual_entries.map((e, i) => (
                      <li key={i} className="text-xs text-foreground">
                        {formatDate(e.date)} — {formatInr(e.amount_received ?? 0)}
                        {e.invoice_no ? ` — Invoice ${e.invoice_no}` : ""}
                        {e.payment_mode ? ` — ${e.payment_mode}` : ""}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <p className="border-t border-border pt-3 text-xs italic text-muted-foreground">{receipts.data.bill_level_settlement_note}</p>
            </>
          )}

          <div className="border-t border-border pt-3">
            <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted-foreground">Create Collection Follow-up Task</p>
            {created && <p className="mb-2 text-xs text-success">Task created.</p>}
            <div className="grid grid-cols-2 gap-2">
              <Input placeholder="Assign to (username)" value={taskAssignee} onChange={(e) => setTaskAssignee(e.target.value)} />
              <Input type="date" value={taskDue} onChange={(e) => setTaskDue(e.target.value)} />
            </div>
            <Input className="mt-2" placeholder="Reason" value={taskReason} onChange={(e) => setTaskReason(e.target.value)} />
            <Button
              size="sm" variant="outline" className="mt-2" onClick={addTask}
              disabled={!taskAssignee.trim() || !taskDue || createTask.isPending}
            >
              {createTask.isPending ? "Creating…" : "Create Follow-up Task"}
            </Button>
            {error && <p className="mt-2 text-xs text-danger">{error}</p>}
          </div>
        </div>

        <DialogFooter>
          <DialogClose asChild>
            <Button variant="outline">Close</Button>
          </DialogClose>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
