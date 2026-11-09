"use client";
import * as React from "react";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { useAuthStore } from "@/stores/auth-store";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
  DialogClose,
} from "@/components/ui/dialog";
import { SectionSkeleton, ErrorState, EmptyState } from "@/components/shared/state-views";
import {
  useConvertQuotation,
  useCreateTask,
  useFollowUpConfig,
  useFollowUpDashboard,
  useFollowUpTasks,
  useQuotationDetail,
  useRunSweepNow,
  useSetQuotationStatus,
  useUpdateFollowUpConfig,
  useUpdateTask,
} from "@/hooks/use-quotation-followup";
import type { FollowUpTask, QuotationFollowUpStatus, QuotationSummary, TaskStatus } from "@/types/quotation-followup";
import { describeError } from "@/lib/utils/error";
import { ClipboardList, RefreshCw } from "lucide-react";
import { QuotationFollowupDraftsCard } from "@/components/quotation/quotation-followup-drafts-card";

function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat("en-IN", { day: "2-digit", month: "short", year: "numeric" }).format(d);
}

function fmtInr(v: number | null): string {
  if (v === null || v === undefined) return "—";
  return `Rs ${v.toLocaleString("en-IN")}`;
}

const STATUS_TONE: Record<QuotationFollowUpStatus, "success" | "warning" | "danger" | "neutral"> = {
  PENDING: "neutral",
  ACCEPTED: "success",
  REJECTED: "danger",
  EXPIRED: "warning",
  CONVERTED: "success",
};

function QuotationDetailDialog({ quoteNo, open, onOpenChange }: { quoteNo: string; open: boolean; onOpenChange: (o: boolean) => void }) {
  const detail = useQuotationDetail(open ? quoteNo : null);
  const setStatus = useSetQuotationStatus();
  const convert = useConvertQuotation();
  const createTask = useCreateTask();
  const [notes, setNotes] = React.useState("");
  const [orderRef, setOrderRef] = React.useState("");
  const [convertNotes, setConvertNotes] = React.useState("");
  const [taskDue, setTaskDue] = React.useState("");
  const [taskAssignee, setTaskAssignee] = React.useState("");
  const [taskReason, setTaskReason] = React.useState("");
  const [error, setError] = React.useState<string | null>(null);

  async function changeStatus(status: QuotationFollowUpStatus) {
    setError(null);
    try {
      await setStatus.mutateAsync({ quoteNo, status, notes });
      setNotes("");
    } catch (err) {
      setError(describeError(err).description);
    }
  }

  async function doConvert() {
    setError(null);
    try {
      await convert.mutateAsync({ quoteNo, orderReference: orderRef, notes: convertNotes });
      setOrderRef("");
      setConvertNotes("");
    } catch (err) {
      setError(describeError(err).description);
    }
  }

  async function addTask() {
    setError(null);
    if (!taskAssignee.trim() || !taskDue) return;
    try {
      await createTask.mutateAsync({
        quoteNo, customerName: detail.data?.quotation.client_name as string ?? "",
        assignedTo: taskAssignee.trim(), dueDate: taskDue, reason: taskReason.trim(),
      });
      setTaskAssignee("");
      setTaskDue("");
      setTaskReason("");
    } catch (err) {
      setError(describeError(err).description);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{quoteNo}</DialogTitle>
          <DialogDescription>Quotation follow-up detail</DialogDescription>
        </DialogHeader>
        {detail.isLoading && <SectionSkeleton rows={3} />}
        {detail.data && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant={STATUS_TONE[detail.data.status.status as QuotationFollowUpStatus]}>{detail.data.status.status}</Badge>
              <span className="text-sm text-foreground">{String(detail.data.quotation.client_name ?? "")}</span>
              <span className="text-xs text-muted-foreground">{fmtInr(detail.data.quotation.grand_total as number)}</span>
            </div>
            <p className="text-xs text-muted-foreground">
              Validity: {detail.data.validity_date ?? "NOT AVAILABLE"}
              {detail.data.days_to_expiry !== null && <> ({detail.data.days_to_expiry} day(s) to expiry)</>}
            </p>

            {detail.data.customer_context && (
              <div className="rounded-[var(--radius-control)] border border-border p-3 text-xs text-muted-foreground">
                <p className="font-semibold tracking-wide">Customer Context (factual, not a prediction)</p>
                <p className="mt-1">Last interaction: {formatTimestamp(detail.data.customer_context.last_interaction)}</p>
                <p>{detail.data.customer_context.data_completeness_note}</p>
              </div>
            )}

            <div>
              <p className="mb-1 text-xs font-semibold tracking-wide text-muted-foreground">Change Status</p>
              <div className="flex flex-wrap gap-2">
                {(["PENDING", "ACCEPTED", "REJECTED"] as const).map((s) => (
                  <Button key={s} size="sm" variant="outline" onClick={() => changeStatus(s)} disabled={setStatus.isPending}>
                    {s}
                  </Button>
                ))}
              </div>
              <Input className="mt-2" placeholder="Notes (optional)" value={notes} onChange={(e) => setNotes(e.target.value)} />
            </div>

            {(detail.data.status.status === "ACCEPTED" || detail.data.status.status === "PENDING") && (
              <div className="border-t border-border pt-3">
                <p className="mb-1 text-xs font-semibold tracking-wide text-muted-foreground">Convert to Order</p>
                <p className="text-xs text-muted-foreground">Records a real conversion — never creates a fabricated order. Requires a real reference.</p>
                <Input className="mt-2" placeholder="Order / invoice reference" value={orderRef} onChange={(e) => setOrderRef(e.target.value)} />
                {detail.data.status.status === "PENDING" && (
                  <Input className="mt-2" placeholder="Reason (required for a still-pending quotation)" value={convertNotes} onChange={(e) => setConvertNotes(e.target.value)} />
                )}
                <Button size="sm" className="mt-2" onClick={doConvert} disabled={!orderRef.trim() || convert.isPending}>
                  {convert.isPending ? "Converting…" : "Convert"}
                </Button>
              </div>
            )}

            <div className="border-t border-border pt-3">
              <p className="mb-1 text-xs font-semibold tracking-wide text-muted-foreground">
                Follow-up Tasks ({detail.data.tasks.length})
              </p>
              {detail.data.tasks.length === 0 && <p className="text-xs text-muted-foreground">No follow-up recorded yet.</p>}
              <ul className="space-y-1">
                {detail.data.tasks.map((t) => (
                  <li key={t.task_id} className="text-xs text-foreground">
                    <Badge variant="neutral">{t.status}</Badge> {t.assigned_to} — due {t.due_date} — {t.reason || "no reason given"}
                  </li>
                ))}
              </ul>
              <div className="mt-2 grid grid-cols-2 gap-2">
                <Input placeholder="Assign to (username)" value={taskAssignee} onChange={(e) => setTaskAssignee(e.target.value)} />
                <Input type="date" value={taskDue} onChange={(e) => setTaskDue(e.target.value)} />
              </div>
              <Input className="mt-2" placeholder="Reason" value={taskReason} onChange={(e) => setTaskReason(e.target.value)} />
              <Button size="sm" variant="outline" className="mt-2" onClick={addTask} disabled={!taskAssignee.trim() || !taskDue || createTask.isPending}>
                {createTask.isPending ? "Creating…" : "Create Follow-up Task"}
              </Button>
            </div>

            {error && <p className="text-xs text-danger">{error}</p>}
          </div>
        )}
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="outline">Close</Button>
          </DialogClose>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function QuotationRow({ q, onOpen }: { q: QuotationSummary; onOpen: (quoteNo: string) => void }) {
  return (
    <li className="rounded-[var(--radius-control)] border border-border p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="text-sm font-medium text-foreground">{q.client_name}</p>
          <p className="text-xs text-muted-foreground">
            {q.quote_no} &middot; {q.date} &middot; {fmtInr(q.grand_total)}
            {q.days_to_expiry !== null && <> &middot; {q.days_to_expiry} day(s) to expiry</>}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant={STATUS_TONE[q.status]}>{q.status}</Badge>
          <Button size="sm" variant="outline" onClick={() => onOpen(q.quote_no)}>
            Open
          </Button>
        </div>
      </div>
    </li>
  );
}

function QuotationBucket({ title, items, onOpen, empty }: { title: string; items: QuotationSummary[]; onOpen: (q: string) => void; empty: string }) {
  return (
    <div>
      <p className="text-xs font-semibold tracking-wide text-muted-foreground">{title} ({items.length})</p>
      {items.length === 0 ? (
        <p className="mt-1 text-xs text-muted-foreground">{empty}</p>
      ) : (
        <ul className="mt-2 space-y-2">
          {items.map((q) => (
            <QuotationRow key={q.quote_no} q={q} onOpen={onOpen} />
          ))}
        </ul>
      )}
    </div>
  );
}

function TaskRow({ task }: { task: FollowUpTask }) {
  const update = useUpdateTask();
  async function setStatus(status: TaskStatus) {
    await update.mutateAsync({ taskId: task.task_id, input: { status } });
  }
  return (
    <li className="rounded-[var(--radius-control)] border border-border p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="text-sm font-medium text-foreground">{task.customer_name}</p>
          <p className="text-xs text-muted-foreground">
            {task.quote_no ?? "General"} &middot; assigned to {task.assigned_to} &middot; due {task.due_date} &middot; {task.priority}
          </p>
          {task.reason && <p className="text-xs text-muted-foreground">{task.reason}</p>}
        </div>
        <div className="flex items-center gap-2">
          <Badge variant={task.status === "COMPLETED" ? "success" : task.status === "CANCELLED" ? "danger" : "neutral"}>{task.status}</Badge>
          {task.status === "PENDING" && (
            <>
              <Button size="sm" variant="outline" onClick={() => setStatus("COMPLETED")} disabled={update.isPending}>
                Complete
              </Button>
              <Button size="sm" variant="outline" onClick={() => setStatus("POSTPONED")} disabled={update.isPending}>
                Postpone
              </Button>
            </>
          )}
        </div>
      </div>
    </li>
  );
}

function ConfigForm({ expiryWarningDays, autoTaskCreationEnabled }: { expiryWarningDays: number; autoTaskCreationEnabled: boolean }) {
  const mutation = useUpdateFollowUpConfig();
  const [expiryWarning, setExpiryWarning] = React.useState(expiryWarningDays);
  const [autoTasks, setAutoTasks] = React.useState(autoTaskCreationEnabled);

  return (
    <div className="space-y-3">
      <div className="space-y-1.5">
        <Label htmlFor="expiry-warning">Nearing-expiry warning window (days)</Label>
        <Input id="expiry-warning" type="number" value={expiryWarning} onChange={(e) => setExpiryWarning(Number(e.target.value))} />
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={autoTasks} onChange={(e) => setAutoTasks(e.target.checked)} />
        Automatically create follow-up tasks (internal only — never sends a customer message)
      </label>
      <Button
        size="sm"
        onClick={() => mutation.mutate({ expiry_warning_days: expiryWarning, auto_task_creation_enabled: autoTasks })}
        disabled={mutation.isPending}
      >
        {mutation.isPending ? "Saving…" : "Save Configuration"}
      </Button>
    </div>
  );
}

function ConfigPanel() {
  const config = useFollowUpConfig();
  if (config.isLoading) return <SectionSkeleton rows={2} />;
  if (config.isError) return <ErrorState description="Could not load follow-up configuration." onRetry={() => config.refetch()} />;
  if (!config.data) return null;
  // key= forces a fresh ConfigForm (and its local form state) whenever
  // the server's own config actually changes underneath it — avoids the
  // effect-driven state sync this component previously used.
  return (
    <ConfigForm
      key={config.data.updated_at ?? "initial"}
      expiryWarningDays={config.data.expiry_warning_days}
      autoTaskCreationEnabled={config.data.auto_task_creation_enabled}
    />
  );
}

function QuotationFollowUpContent() {
  usePageHeader("Customer Follow-up & Quotations", "Pending quotations, follow-up tasks, and quotation-to-order tracking");
  const role = useAuthStore((s) => s.user?.role);
  const isMd = role === "md";

  const dashboard = useFollowUpDashboard();
  const tasks = useFollowUpTasks();
  const sweep = useRunSweepNow();
  const [openQuote, setOpenQuote] = React.useState<string | null>(null);

  return (
    // UI-match pass (app-wide sweep, batch 16) — same `.ai-workspace`
    // token scope as the other pages. Purely a token-cascade change;
    // the md-only sweep/config gates and every mutation below are
    // untouched.
    <div className="ai-workspace space-y-6">
      {isMd && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <RefreshCw className="size-4" /> Sweep
            </CardTitle>
            <CardDescription>Runs the same idempotent expiry/task sweep the hourly scheduler runs — never sends a customer-facing message.</CardDescription>
          </CardHeader>
          <CardContent>
            <Button size="sm" variant="outline" onClick={() => sweep.mutate()} disabled={sweep.isPending}>
              {sweep.isPending ? "Running…" : "Run Sweep Now"}
            </Button>
            {sweep.data && (
              <p className="mt-2 text-xs text-muted-foreground">
                {sweep.data.status === "completed"
                  ? `${sweep.data.expired.length} expired, ${sweep.data.tasks_created.length} task(s) created, ${sweep.data.notifications_sent.length} internal notification(s) sent.`
                  : `Skipped: ${sweep.data.reason}`}
              </p>
            )}
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <ClipboardList className="size-4" /> Quotation Follow-up Dashboard
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-6">
          {dashboard.isLoading && <SectionSkeleton rows={4} />}
          {dashboard.isError && <ErrorState description="Could not load the follow-up dashboard." onRetry={() => dashboard.refetch()} />}
          {dashboard.data && (
            <>
              <p className="text-xs text-muted-foreground">
                {dashboard.data.total_active_quotations} active quotation(s) as of {dashboard.data.generated_for_date}
                {dashboard.data.excluded_duplicate_count > 0 && <> ({dashboard.data.excluded_duplicate_count} duplicate(s) excluded)</>}
              </p>
              <QuotationBucket title="Nearing Expiry" items={dashboard.data.nearing_expiry} onOpen={setOpenQuote} empty="None nearing expiry." />
              <QuotationBucket title="Expired, Unresolved" items={dashboard.data.expired_unresolved} onOpen={setOpenQuote} empty="None expired unresolved." />
              <QuotationBucket title="No Follow-up Recorded" items={dashboard.data.no_followup_recorded} onOpen={setOpenQuote} empty="Every pending quotation has a recorded follow-up." />
              <QuotationBucket title="Accepted — Awaiting Conversion" items={dashboard.data.accepted_awaiting_conversion} onOpen={setOpenQuote} empty="None awaiting conversion." />
              <QuotationBucket title="All Pending" items={dashboard.data.pending} onOpen={setOpenQuote} empty="No pending quotations." />
            </>
          )}
        </CardContent>
      </Card>

      {/* MASTER TASK v3, Part 8 — Tender & Quotation Agent, draft mode
          only. Allowed for every role that can reach this page
          (md/desk1/desk2, the same gate draft-followups enforces
          server-side) — no extra isMd check needed. */}
      <QuotationFollowupDraftsCard />

      <Card>
        <CardHeader>
          <CardTitle>Follow-up Tasks</CardTitle>
        </CardHeader>
        <CardContent>
          {tasks.isLoading && <SectionSkeleton rows={3} />}
          {tasks.isError && <ErrorState description="Could not load follow-up tasks." onRetry={() => tasks.refetch()} />}
          {tasks.data && tasks.data.tasks.length === 0 && (
            <EmptyState icon={ClipboardList} title="No follow-up tasks yet" description="Open a quotation above to create one." />
          )}
          {tasks.data && tasks.data.tasks.length > 0 && (
            <ul className="space-y-2">
              {tasks.data.tasks.map((t) => (
                <TaskRow key={t.task_id} task={t} />
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      {isMd && (
        <Card>
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
            <CardDescription>md-only. Automatic task creation is off by default and only ever creates internal tasks.</CardDescription>
          </CardHeader>
          <CardContent>
            <ConfigPanel />
          </CardContent>
        </Card>
      )}

      {openQuote && <QuotationDetailDialog quoteNo={openQuote} open={Boolean(openQuote)} onOpenChange={(o) => !o && setOpenQuote(null)} />}
    </div>
  );
}

export default function QuotationFollowUpPage() {
  return (
    <RequireRole allow={["md", "desk1", "desk2"]}>
      <QuotationFollowUpContent />
    </RequireRole>
  );
}
