"use client";
import * as React from "react";
import { Mail } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useSendDailyBriefing } from "@/hooks/use-notifications";

// Phase 12, Part 8 — MD Daily Briefing, MANUAL TRIGGER ONLY. Requires an
// explicit recipient typed in by hand and an explicit confirmation click
// every time — there is no default recipient and no way to trigger this
// without both. Never scheduled, never automatic. Kill-Switch gated
// server-side (fastapi_service/routers/notifications.py::send_daily_briefing).
export function SendDailyBriefingButton() {
  const [open, setOpen] = React.useState(false);
  const [email, setEmail] = React.useState("");
  const send = useSendDailyBriefing();

  if (!open) {
    return (
      <Button variant="outline" size="sm" onClick={() => setOpen(true)}>
        <Mail className="mr-1.5 h-3.5 w-3.5" />
        Send Daily Briefing
      </Button>
    );
  }

  return (
    <div className="flex flex-wrap items-center gap-2 rounded-[var(--radius-control)] border border-border bg-surface-muted/40 p-3">
      <Input
        type="email"
        placeholder="recipient@example.com"
        value={email}
        onChange={(e) => setEmail(e.target.value)}
        className="w-64"
        disabled={send.isPending}
      />
      <Button
        size="sm"
        disabled={!email || send.isPending}
        onClick={() => send.mutate([email])}
      >
        {send.isPending ? "Sending…" : "Confirm & Send"}
      </Button>
      <Button variant="ghost" size="sm" onClick={() => setOpen(false)} disabled={send.isPending}>
        Cancel
      </Button>
      {send.isSuccess && send.data.status === "sent" && (
        <span className="text-xs text-success">Sent to {send.data.recipients?.join(", ")}.</span>
      )}
      {send.isSuccess && send.data.status === "skipped" && (
        <span className="text-xs text-warning">Not sent — {send.data.reason}</span>
      )}
      {send.isError && <span className="text-xs text-danger">Could not send. Try again.</span>}
    </div>
  );
}
