"use client";
import * as React from "react";
import { Power, PowerOff, AlertTriangle } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
  DialogClose,
} from "@/components/ui/dialog";
import { useKillSwitchMutations } from "@/hooks/use-automation-status";
import type { KillSwitchStatus } from "@/types/automation";
import { formatDateTime } from "@/lib/utils/format";
import { describeError } from "@/lib/utils/error";

// Part 9 "Kill Switch UI" — the most safety-critical control in this app.
// Never a bare toggle: activating or deactivating always requires an
// explicit confirmation dialog with a reason field the backend persists
// and audits (agent_core/operations/kill_switch.py). Backend authorization
// (md-only, re-checked at 3 layers — see KILL_SWITCH_SECURITY.md) remains
// authoritative regardless of what this component renders.
export function KillSwitchPanel({ status }: { status: KillSwitchStatus }) {
  const { activate, deactivate } = useKillSwitchMutations();
  const [dialogOpen, setDialogOpen] = React.useState(false);
  const [reason, setReason] = React.useState("");
  const [error, setError] = React.useState<string | null>(null);

  const pendingMutation = status.active ? deactivate : activate;
  const actionLabel = status.active ? "Deactivate" : "Activate";

  async function handleConfirm() {
    setError(null);
    try {
      await pendingMutation.mutateAsync(reason || undefined);
      setDialogOpen(false);
      setReason("");
    } catch (err) {
      setError(describeError(err).description);
    }
  }

  const lastChange = status.history[status.history.length - 1];

  return (
    <Card className={status.active ? "border-danger/40" : undefined}>
      <CardHeader className="flex flex-row items-center justify-between space-y-0">
        <div>
          <CardTitle>Automation Kill Switch</CardTitle>
          <CardDescription>Immediately stops new automated workflows when active.</CardDescription>
        </div>
        {status.active ? (
          <Badge variant="danger" className="text-sm">
            AUTOMATION DISABLED
          </Badge>
        ) : (
          <Badge variant="success" className="text-sm">
            AUTOMATION ENABLED
          </Badge>
        )}
      </CardHeader>
      <CardContent className="space-y-4">
        {lastChange && (
          <p className="text-xs text-muted-foreground">
            Last changed by <span className="font-medium text-foreground">{lastChange.changed_by}</span> (
            {lastChange.role}) at {formatDateTime(lastChange.timestamp)}
            {lastChange.reason ? ` — "${lastChange.reason}"` : ""}
          </p>
        )}

        <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
          <Button
            variant={status.active ? "default" : "destructive"}
            onClick={() => {
              setError(null);
              setDialogOpen(true);
            }}
          >
            {status.active ? <Power className="size-4" /> : <PowerOff className="size-4" />}
            {actionLabel} automation
          </Button>
          <DialogContent>
            <DialogHeader>
              <DialogTitle className="flex items-center gap-2">
                <AlertTriangle className="size-4 text-warning" />
                {actionLabel} automation?
              </DialogTitle>
              <DialogDescription>
                {status.active
                  ? "New automated workflows, event processing, and execution will be allowed again immediately."
                  : "New automated workflows, event processing, and execution will be blocked immediately for every role, including yours, until reactivated."}
              </DialogDescription>
            </DialogHeader>
            <div className="space-y-1.5">
              <Label htmlFor="kill-switch-reason">Reason (optional, audited)</Label>
              <Input
                id="kill-switch-reason"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="e.g. investigating repeated agent failures"
              />
            </div>
            {error && <p className="mt-2 text-sm text-danger">{error}</p>}
            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline">Cancel</Button>
              </DialogClose>
              <Button
                variant={status.active ? "default" : "destructive"}
                onClick={handleConfirm}
                disabled={pendingMutation.isPending}
              >
                {pendingMutation.isPending ? "Applying…" : `Confirm ${actionLabel.toLowerCase()}`}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </CardContent>
    </Card>
  );
}
