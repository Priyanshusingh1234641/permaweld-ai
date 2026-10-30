"use client";
import * as React from "react";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
  DialogClose,
} from "@/components/ui/dialog";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import {
  useDailyReportConfig,
  useDailyReportPdf,
  useDailyReportStatus,
  useDeliveryHistory,
  useOpeningBalances,
  useSendDailyReport,
  useSetOpeningBalances,
  useUpdateDailyReportConfig,
} from "@/hooks/use-daily-report";
import type { DailyReport, DailyReportConfig, OpeningBalanceRecord } from "@/types/daily-report";
import { describeError } from "@/lib/utils/error";
import { ApiError } from "@/lib/api/client";
import { FileText, Send, ShieldAlert, Wallet, Boxes } from "lucide-react";

function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return "Never";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return new Intl.DateTimeFormat("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }).format(d);
}

function fmtValue(v: unknown): string {
  if (v === "NOT_AVAILABLE" || v === null || v === undefined) return "NOT AVAILABLE";
  if (typeof v === "number") return v.toLocaleString("en-IN");
  return String(v);
}

function fmtInr(v: unknown): string {
  if (v === "NOT_AVAILABLE" || v === null || v === undefined) return "NOT AVAILABLE";
  if (typeof v === "number") return `Rs ${v.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
  return String(v);
}

// Section 2 — MD-only opening balance setup. Prevents accidental
// overwrite: if a verified record already exists, a second submit is
// rejected with a real 409 (Phase 57 also fixed the shared Express error
// handler that was silently flattening this to a generic 500 — see
// PHASE57_COMPLETION_REPORT.md) unless the MD explicitly checks the
// confirmation box.
function OpeningBalanceSetupDialog({ existing }: { existing: OpeningBalanceRecord | null }) {
  const [open, setOpen] = React.useState(false);
  const [effectiveDate, setEffectiveDate] = React.useState("");
  const [outstandingTotal, setOutstandingTotal] = React.useState("");
  const [source, setSource] = React.useState("");
  const [verified, setVerified] = React.useState(false);
  const [notes, setNotes] = React.useState("");
  const [confirmOverwrite, setConfirmOverwrite] = React.useState(false);
  const [conflict, setConflict] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const mutation = useSetOpeningBalances();

  function reset() {
    setEffectiveDate("");
    setOutstandingTotal("");
    setSource("");
    setVerified(false);
    setNotes("");
    setConfirmOverwrite(false);
    setConflict(null);
    setError(null);
  }

  async function submit() {
    const total = parseFloat(outstandingTotal);
    if (!effectiveDate || Number.isNaN(total) || !source.trim()) return;
    setError(null);
    try {
      await mutation.mutateAsync({
        effectiveDate,
        outstandingTotal: total,
        source: source.trim(),
        verified,
        notes: notes.trim(),
        confirmOverwrite,
      });
      setOpen(false);
      reset();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setConflict(describeError(err).description);
      } else {
        setError(describeError(err).description);
      }
    }
  }

  const needsConfirmation = existing?.verified || conflict !== null;
  const canSubmit = effectiveDate && outstandingTotal.trim() && source.trim() && !mutation.isPending && (!needsConfirmation || confirmOverwrite);

  return (
    <>
      <Button
        size="sm"
        variant="outline"
        onClick={() => {
          setOpen(true);
        }}
      >
        {existing ? "Correct Opening Balance" : "Set Up Opening Balance"}
      </Button>
      <Dialog
        open={open}
        onOpenChange={(o) => {
          setOpen(o);
          if (!o) reset();
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{existing ? "Correct opening balance" : "Set up opening balance"}</DialogTitle>
            <DialogDescription>
              The verified starting point for the daily rollforward. Never invented — enter only real, verified figures
              (e.g. from a Tally export or a physical count).
            </DialogDescription>
          </DialogHeader>

          {existing && (
            <p className="text-xs text-warning">
              An existing {existing.verified ? "VERIFIED" : "unverified"} record already exists (effective{" "}
              {existing.effective_date}, outstanding {fmtInr(existing.outstanding_total)}). Replacing it is a real,
              audited correction, never silent.
            </p>
          )}
          {conflict && <p className="text-xs text-danger">{conflict}</p>}

          <div className="space-y-1.5">
            <Label htmlFor="ob-date">Effective date</Label>
            <Input id="ob-date" type="date" value={effectiveDate} onChange={(e) => setEffectiveDate(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="ob-total">Total outstanding (Rs)</Label>
            <Input id="ob-total" type="number" value={outstandingTotal} onChange={(e) => setOutstandingTotal(e.target.value)} placeholder="e.g. 17500000" />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="ob-source">Source (required)</Label>
            <Input id="ob-source" value={source} onChange={(e) => setSource(e.target.value)} placeholder='e.g. "Tally export 2026-09-28"' />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="ob-notes">Notes</Label>
            <Input id="ob-notes" value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Optional" />
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={verified} onChange={(e) => setVerified(e.target.checked)} />
            I have personally verified these figures against the source
          </label>
          {needsConfirmation && (
            <label className="flex items-center gap-2 text-xs text-muted-foreground">
              <input type="checkbox" checked={confirmOverwrite} onChange={(e) => setConfirmOverwrite(e.target.checked)} />
              I understand this replaces the existing opening balance record (a correction, kept in the audit history).
            </label>
          )}
          {error && <p className="text-xs text-danger">{error}</p>}
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline">Cancel</Button>
            </DialogClose>
            <Button onClick={submit} disabled={!canSubmit}>
              {mutation.isPending ? "Saving…" : "Save"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

function ExceptionsList({ report }: { report: DailyReport }) {
  if (!report.has_exceptions) {
    return <p className="text-sm text-success">No exceptions — figures are real, current, and reconciled.</p>;
  }
  return (
    <ul className="space-y-1">
      {report.exceptions.map((e, i) => (
        <li key={i} className="text-xs text-warning">
          &bull; {e}
        </li>
      ))}
    </ul>
  );
}

function LatestReportCard({ report }: { report: DailyReport | null }) {
  if (!report) {
    return <p className="text-sm text-muted-foreground">No report generated yet — use Preview below to generate today&rsquo;s report.</p>;
  }
  const out = report.outstanding;
  const stk = report.stock;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant={report.all_sources_fresh ? "success" : "warning"}>{report.all_sources_fresh ? "ALL SOURCES FRESH" : "SOURCE FRESHNESS ISSUE"}</Badge>
        <Badge variant={report.opening_setup_verified ? "success" : "neutral"}>{report.opening_setup_verified ? "OPENING VERIFIED" : "OPENING NOT SET"}</Badge>
        <span className="text-xs text-muted-foreground">Report date: {report.report_date} (Asia/Kolkata)</span>
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-[var(--radius-control)] border border-border p-3">
          <p className="text-xs uppercase tracking-wide text-muted-foreground">Closing Outstanding</p>
          <p className="text-lg font-semibold text-foreground">{fmtInr(out.closing_total)}</p>
        </div>
        <div className="rounded-[var(--radius-control)] border border-border p-3">
          <p className="text-xs uppercase tracking-wide text-muted-foreground">Today&rsquo;s Invoices</p>
          <p className="text-lg font-semibold text-foreground">{fmtInr(out.today_invoices_total)}</p>
        </div>
        <div className="rounded-[var(--radius-control)] border border-border p-3">
          <p className="text-xs uppercase tracking-wide text-muted-foreground">Closing Stock (units)</p>
          <p className="text-lg font-semibold text-foreground">{fmtValue(stk.closing_total_units)}</p>
        </div>
        <div className="rounded-[var(--radius-control)] border border-border p-3">
          <p className="text-xs uppercase tracking-wide text-muted-foreground">Dispatch Today (units)</p>
          <p className="text-lg font-semibold text-foreground">{fmtValue(stk.dispatch_today_total_qty)}</p>
        </div>
        <div className="rounded-[var(--radius-control)] border border-border p-3">
          <p className="text-xs uppercase tracking-wide text-muted-foreground">Low Stock Items</p>
          <p className="text-lg font-semibold text-foreground">{stk.low_stock.length}</p>
        </div>
        <div className="rounded-[var(--radius-control)] border border-border p-3">
          <p className="text-xs uppercase tracking-wide text-muted-foreground">Negative Stock</p>
          <p className="text-lg font-semibold text-foreground">{stk.negative_stock.length}</p>
        </div>
        <div className="rounded-[var(--radius-control)] border border-border p-3">
          <p className="text-xs uppercase tracking-wide text-muted-foreground">Implied Payments/Adj.</p>
          <p className="text-lg font-semibold text-foreground">{fmtInr(out.implied_payments_and_adjustments)}</p>
        </div>
        <div className="rounded-[var(--radius-control)] border border-border p-3">
          <p className="text-xs uppercase tracking-wide text-muted-foreground">Implied Inward (units)</p>
          <p className="text-lg font-semibold text-foreground">{fmtValue(stk.implied_inward_today)}</p>
        </div>
      </div>
      <div>
        <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted-foreground">Exceptions</p>
        <ExceptionsList report={report} />
      </div>
    </div>
  );
}

function ConfigPanel({ config }: { config: DailyReportConfig }) {
  const [enabled, setEnabled] = React.useState(config.enabled);
  const [sendTime, setSendTime] = React.useState(config.send_time);
  const [recipients, setRecipients] = React.useState(config.recipient_emails.join(", "));
  const [whatsappEnabled, setWhatsappEnabled] = React.useState(config.whatsapp_enabled);
  const [whatsappRecipient, setWhatsappRecipient] = React.useState(config.whatsapp_recipient ?? "");
  const [lowStockThreshold, setLowStockThreshold] = React.useState(String(config.low_stock_threshold));
  const [error, setError] = React.useState<string | null>(null);
  const mutation = useUpdateDailyReportConfig();

  async function save() {
    setError(null);
    try {
      await mutation.mutateAsync({
        enabled,
        send_time: sendTime,
        recipient_emails: recipients.split(",").map((s) => s.trim()).filter(Boolean),
        whatsapp_enabled: whatsappEnabled,
        whatsapp_recipient: whatsappRecipient.trim() || null,
        low_stock_threshold: parseFloat(lowStockThreshold) || config.low_stock_threshold,
      });
    } catch (err) {
      setError(describeError(err).description);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between rounded-[var(--radius-control)] border border-border p-3">
        <div>
          <p className="text-sm font-medium text-foreground">Live daily delivery</p>
          <p className="text-xs text-muted-foreground">Disabled by default — enabling this allows the 9:00 AM Asia/Kolkata scheduler to actually send.</p>
        </div>
        <Switch checked={enabled} onCheckedChange={setEnabled} />
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor="cfg-time">Send time (Asia/Kolkata)</Label>
          <Input id="cfg-time" type="time" value={sendTime} onChange={(e) => setSendTime(e.target.value)} />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="cfg-threshold">Low-stock threshold (units)</Label>
          <Input id="cfg-threshold" type="number" value={lowStockThreshold} onChange={(e) => setLowStockThreshold(e.target.value)} />
        </div>
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="cfg-recipients">Recipient email(s), comma-separated</Label>
        <Input id="cfg-recipients" value={recipients} onChange={(e) => setRecipients(e.target.value)} placeholder="sir@example.com" />
        <p className="text-xs text-muted-foreground">Never a hardcoded default — you must explicitly set who receives this.</p>
      </div>
      <div className="flex items-center justify-between rounded-[var(--radius-control)] border border-border p-3">
        <div>
          <p className="text-sm font-medium text-foreground">WhatsApp delivery</p>
          <p className="text-xs text-muted-foreground">Uses the official WhatsApp Business API (Twilio) only — never browser automation.</p>
        </div>
        <Switch checked={whatsappEnabled} onCheckedChange={setWhatsappEnabled} />
      </div>
      {whatsappEnabled && (
        <div className="space-y-1.5">
          <Label htmlFor="cfg-wa">WhatsApp recipient number</Label>
          <Input id="cfg-wa" value={whatsappRecipient} onChange={(e) => setWhatsappRecipient(e.target.value)} placeholder="91XXXXXXXXXX" />
        </div>
      )}
      {error && <p className="text-xs text-danger">{error}</p>}
      <Button size="sm" onClick={save} disabled={mutation.isPending}>
        {mutation.isPending ? "Saving…" : "Save Configuration"}
      </Button>
      {config.updated_at && (
        <p className="text-xs text-muted-foreground">Last updated {formatTimestamp(config.updated_at)} by {config.updated_by}</p>
      )}
    </div>
  );
}

function TestSendPanel() {
  const [recipients, setRecipients] = React.useState("");
  const [result, setResult] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const mutation = useSendDailyReport();

  async function sendTest() {
    setError(null);
    setResult(null);
    const list = recipients.split(",").map((s) => s.trim()).filter(Boolean);
    if (list.length === 0) return;
    try {
      const res = await mutation.mutateAsync({ recipients: list, channels: ["email"], isTest: true });
      setResult(res.status === "completed" ? `Test send completed: ${JSON.stringify(res.channels)}` : `Skipped: ${res.reason}`);
    } catch (err) {
      setError(describeError(err).description);
    }
  }

  return (
    <div className="space-y-3">
      <p className="text-xs text-muted-foreground">
        A safe, explicit test send — always requires its own recipient list (never the configured default), and is
        logged separately from live deliveries.
      </p>
      <div className="space-y-1.5">
        <Label htmlFor="test-recipients">Test recipient email(s)</Label>
        <Input id="test-recipients" value={recipients} onChange={(e) => setRecipients(e.target.value)} placeholder="you@example.com" />
      </div>
      <Button size="sm" variant="outline" onClick={sendTest} disabled={mutation.isPending || !recipients.trim()}>
        <Send className="mr-1.5 size-3.5" />
        {mutation.isPending ? "Sending test…" : "Send Test Email"}
      </Button>
      {result && <p className="text-xs text-foreground">{result}</p>}
      {error && <p className="text-xs text-danger">{error}</p>}
    </div>
  );
}

function PdfPreview() {
  const mutation = useDailyReportPdf();
  const [url, setUrl] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    return () => {
      if (url) URL.revokeObjectURL(url);
    };
  }, [url]);

  async function load() {
    setError(null);
    try {
      const { blob } = await mutation.mutateAsync(undefined);
      if (url) URL.revokeObjectURL(url);
      setUrl(URL.createObjectURL(blob));
    } catch (err) {
      setError(describeError(err).description);
    }
  }

  return (
    <div className="space-y-3">
      <Button size="sm" variant="outline" onClick={load} disabled={mutation.isPending}>
        <FileText className="mr-1.5 size-3.5" />
        {mutation.isPending ? "Generating…" : "Generate & Preview PDF"}
      </Button>
      {error && <p className="text-xs text-danger">{error}</p>}
      {url && (
        <iframe src={url} title="Daily Business Report PDF preview" className="h-[600px] w-full rounded-[var(--radius-control)] border border-border" />
      )}
    </div>
  );
}

function DeliveryHistoryTable() {
  const history = useDeliveryHistory(20);
  if (history.isLoading) return <SectionSkeleton rows={3} />;
  if (history.isError) return <ErrorState description="Could not load delivery history." onRetry={() => history.refetch()} />;
  if (!history.data || history.data.deliveries.length === 0) {
    return <p className="text-sm text-muted-foreground">No delivery attempts recorded yet.</p>;
  }
  return (
    <ul className="space-y-2">
      {history.data.deliveries.map((d) => (
        <li key={d.delivery_id} className="rounded-[var(--radius-control)] border border-border p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-sm text-foreground">
              {d.report_date} &middot; {d.channel} {d.is_test && <Badge variant="neutral">TEST</Badge>}
            </span>
            <Badge variant={d.status === "SENT" ? "success" : d.status === "FAILED" ? "danger" : "neutral"}>{d.status}</Badge>
          </div>
          <p className="mt-1 text-xs text-muted-foreground">
            {formatTimestamp(d.attempted_at)} by {d.attempted_by}
            {d.reason && <> — {d.reason}</>}
          </p>
        </li>
      ))}
    </ul>
  );
}

function DailyReportContent() {
  usePageHeader("Daily Business Report", "Real outstanding, stock, and dispatch figures — automated PDF generation and delivery");

  const status = useDailyReportStatus();
  const opening = useOpeningBalances();
  const config = useDailyReportConfig();

  if (status.isLoading) return <SectionSkeleton rows={4} />;
  if (status.isError) return <ErrorState description="Could not load daily report status." onRetry={() => status.refetch()} />;
  if (!status.data) return null;

  const openingRecord = opening.data && "effective_date" in opening.data ? (opening.data as OpeningBalanceRecord) : null;

  return (
    // UI-match pass (app-wide sweep, batch 16) — same `.ai-workspace`
    // token scope as the other pages. Purely a token-cascade change;
    // the Kill-Switch-gated delivery config, opening-balance dialog's
    // 409-conflict handling, and every mutation below are untouched.
    <div className="ai-workspace space-y-6 rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Wallet className="size-4" /> Status
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={status.data.opening_balance_verified ? "success" : "warning"}>
              {status.data.opening_balance_verified ? "OPENING VERIFIED" : "OPENING NOT VERIFIED"}
            </Badge>
            <Badge variant={status.data.kill_switch_active ? "danger" : "success"}>
              {status.data.kill_switch_active ? "KILL SWITCH ACTIVE" : "KILL SWITCH OFF"}
            </Badge>
            <Badge variant={status.data.config.enabled ? "success" : "neutral"}>
              {status.data.config.enabled ? "LIVE DELIVERY ENABLED" : "LIVE DELIVERY DISABLED"}
            </Badge>
          </div>
          <p className="mt-2 text-xs text-muted-foreground">
            Today (Asia/Kolkata): {status.data.today_ist} &middot; Latest report: {status.data.latest_report_date ?? "None yet"} &middot;
            Send time: {status.data.config.send_time} {status.data.config.timezone}
          </p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Opening Balance Setup</CardTitle>
          <CardDescription>Section 2 — the verified starting point for the daily rollforward. Never invented.</CardDescription>
        </CardHeader>
        <CardContent>
          {opening.isLoading && <SectionSkeleton rows={2} />}
          {openingRecord ? (
            <div className="space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant={openingRecord.verified ? "success" : "warning"}>{openingRecord.verified ? "VERIFIED" : "NOT VERIFIED"}</Badge>
                <span className="text-sm text-foreground">Effective {openingRecord.effective_date}</span>
              </div>
              <p className="text-sm text-muted-foreground">
                Outstanding: {fmtInr(openingRecord.outstanding_total)} &middot; Source: {openingRecord.source}
              </p>
              <p className="text-xs text-muted-foreground">{openingRecord.history.length} audit event(s) recorded.</p>
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">Not set up yet — no rollforward figures are available until this is done.</p>
          )}
          <div className="mt-3">
            <OpeningBalanceSetupDialog existing={openingRecord} />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Boxes className="size-4" /> Latest Report
          </CardTitle>
        </CardHeader>
        <CardContent>
          <LatestReportCard report={status.data.latest_report} />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>PDF Preview</CardTitle>
          <CardDescription>Generates today&rsquo;s report and shows the real PDF — never sends anything.</CardDescription>
        </CardHeader>
        <CardContent>
          <PdfPreview />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <ShieldAlert className="size-4" /> Configuration &amp; Delivery
          </CardTitle>
          <CardDescription>Section 7/10 — live delivery is disabled by default and gated by the global Kill Switch.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-6">
          {config.isLoading && <SectionSkeleton rows={3} />}
          {config.data && <ConfigPanel config={config.data} />}
          <div className="border-t border-border pt-4">
            <TestSendPanel />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Delivery History</CardTitle>
        </CardHeader>
        <CardContent>
          <DeliveryHistoryTable />
        </CardContent>
      </Card>
    </div>
  );
}

export default function DailyReportPage() {
  return (
    <RequireRole allow={["md"]}>
      <DailyReportContent />
    </RequireRole>
  );
}
