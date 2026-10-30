"use client";
import * as React from "react";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Field } from "@/components/shared/form-field";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { MetricCard } from "@/components/dashboard/metric-card";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { TALLY_ROLES } from "@/lib/domain/roles";
import {
  useRunTallyHistoricalIngestion,
  useTallyAgentQuery,
  useTallyBusinessSummary,
  useTallyConnectMutations,
  useTallyConnectStatus,
  useTallyDataQuality,
  useTallyIngestionStatus,
} from "@/hooks/use-tally-connect";
import type { TallyDataQualityStatus } from "@/types/tally";

// New nav item this batch — real, working page
// (web/src/pages/TallyConnect.tsx, backend: requireRole("md") on
// server/src/routes/tallyConnect.routes.ts) that the originally-approved
// nav tree omitted. Live HTTP connection to TallyPrime's own built-in
// server — distinct from the Excel-export-based Live Tally/Sync pages.
function dataQualityTone(status: TallyDataQualityStatus): "success" | "neutral" | "warning" {
  if (status === "AVAILABLE") return "success";
  if (status === "LIMITED") return "warning";
  return "neutral";
}

const SAMPLE_QUESTIONS = [
  "Which customers purchased the most?",
  "Which customers have declining sales?",
  "Which customers have outstanding balances?",
  "Which customers have not purchased recently?",
  "What are the major sales trends?",
  "Give me a business summary.",
];

// Tally AI Agent — Phase 9 (Tally AI Command Center). Deliberately part of
// the existing Tally Connect page (not a new, unrelated dashboard) —
// shows real ingestion/data-quality status and a grounded AI query box.
// Never shows a fabricated number: every field here traces directly to
// agent_core.tally_history / agent_core.tally_intelligence.
function TallyIntelligenceSection() {
  const ingestionStatus = useTallyIngestionStatus();
  const dataQuality = useTallyDataQuality();
  const businessSummary = useTallyBusinessSummary();
  const runIngestion = useRunTallyHistoricalIngestion();
  const agentQuery = useTallyAgentQuery();

  const [question, setQuestion] = React.useState("");
  const [customerId, setCustomerId] = React.useState("");

  function ask(q: string) {
    setQuestion(q);
    agentQuery.mutate({ question: q, canonicalCustomerId: customerId.trim() || undefined });
  }

  return (
    <div className="mt-8 space-y-6">
      <div className="border-t border-border pt-6">
        <h2 className="font-display text-sm font-semibold tracking-tight text-foreground">Tally AI Agent</h2>
        <p className="mt-1 text-xs text-muted-foreground">
          Native Tally intelligence — real historical data, deterministic analytics, and grounded answers only. Never a
          fabricated figure.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Historical Sync</CardTitle>
          <CardDescription>Append-only ingestion into an isolated store — never touches sales_data.xlsx or any authoritative file.</CardDescription>
        </CardHeader>
        <CardContent>
          {ingestionStatus.isLoading && <SectionSkeleton rows={1} />}
          {ingestionStatus.data && (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-[var(--radius-control)] border border-border p-3">
                <p className="text-xs uppercase tracking-wide text-muted-foreground">Last Sync</p>
                <p className="text-sm text-foreground">{ingestionStatus.data.status.lastRun ?? "Never run yet"}</p>
              </div>
              <div className="rounded-[var(--radius-control)] border border-border p-3">
                <p className="text-xs uppercase tracking-wide text-muted-foreground">Last Result</p>
                <Badge variant={ingestionStatus.data.status.lastResult === "success" ? "success" : "neutral"}>
                  {ingestionStatus.data.status.lastResult ?? "DATA NOT AVAILABLE"}
                </Badge>
              </div>
              <div className="rounded-[var(--radius-control)] border border-border p-3">
                <p className="text-xs uppercase tracking-wide text-muted-foreground">Records Added (last run)</p>
                <p className="text-lg font-semibold text-foreground">{ingestionStatus.data.status.recordsAdded ?? 0}</p>
              </div>
              <div className="rounded-[var(--radius-control)] border border-border p-3">
                <p className="text-xs uppercase tracking-wide text-muted-foreground">Schedule</p>
                <p className="text-sm text-foreground">{ingestionStatus.data.schedule}</p>
              </div>
            </div>
          )}
          <Button size="sm" variant="outline" className="mt-3" onClick={() => runIngestion.mutate({})} disabled={runIngestion.isPending}>
            {runIngestion.isPending ? "Syncing…" : "Run Historical Sync Now"}
          </Button>
          {runIngestion.data && (
            <p className="mt-2 text-xs text-muted-foreground">
              {runIngestion.data.status}: {runIngestion.data.records_fetched} fetched, {runIngestion.data.records_added} added,{" "}
              {runIngestion.data.duplicates_skipped} duplicate(s) skipped.
              {runIngestion.data.errors.length > 0 && ` Errors: ${runIngestion.data.errors.join("; ")}`}
            </p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Data Quality by Category</CardTitle>
          <CardDescription>AVAILABLE / LIMITED / NOT_AVAILABLE — missing data is never shown as zero.</CardDescription>
        </CardHeader>
        <CardContent>
          {dataQuality.isLoading && <SectionSkeleton rows={2} />}
          {dataQuality.isError && <ErrorState description="Could not load Tally data quality." onRetry={() => dataQuality.refetch()} />}
          {dataQuality.data && (
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {Object.entries(dataQuality.data.categories).map(([key, cat]) => (
                <div key={key} className="rounded-[var(--radius-control)] border border-border p-2">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-xs font-medium text-foreground">{cat.label}</p>
                    <Badge variant={dataQualityTone(cat.status)}>{cat.status.replace("_", " ")}</Badge>
                  </div>
                  <p className="mt-1 text-xs text-muted-foreground">{cat.real_record_count} real record(s)</p>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Business Summary</CardTitle>
        </CardHeader>
        <CardContent>
          {businessSummary.isLoading && <SectionSkeleton rows={1} />}
          {businessSummary.data && (
            <>
              <Badge variant={businessSummary.data.status === "OBSERVED" ? "success" : "neutral"}>{businessSummary.data.status}</Badge>
              <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-5">
                {Object.entries(businessSummary.data.record_counts).map(([category, count]) => (
                  <div key={category} className="rounded-[var(--radius-control)] border border-border p-2">
                    <p className="text-xs text-muted-foreground">{category}</p>
                    <p className="text-base font-semibold text-foreground">{count}</p>
                  </div>
                ))}
              </div>
              <p className="mt-2 text-xs text-muted-foreground">
                {businessSummary.data.observed_canonical_customers} customer(s) observed in Tally data.
                {businessSummary.data.earliest_transaction_date && businessSummary.data.latest_transaction_date ? (
                  <>
                    {" "}
                    Historical range: {businessSummary.data.earliest_transaction_date} → {businessSummary.data.latest_transaction_date}
                    {" (latest available transaction date)"}
                  </>
                ) : (
                  " No dated transaction range available yet."
                )}
              </p>
            </>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Ask the Tally AI Agent</CardTitle>
          <CardDescription>
            A deterministic router over real, already-computed data — never a free-form AI guess. An unrecognized question
            is reported honestly, never answered with an invented figure.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="flex flex-wrap gap-2">
            {SAMPLE_QUESTIONS.map((q) => (
              <Button key={q} size="sm" variant="outline" onClick={() => ask(q)} disabled={agentQuery.isPending}>
                {q}
              </Button>
            ))}
          </div>

          <div className="mt-4 flex flex-wrap items-end gap-2">
            <div className="flex-1 space-y-1.5" style={{ minWidth: 220 }}>
              <Field label="Question">
                <Input value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="Show me this customer's sales history." />
              </Field>
            </div>
            <div className="space-y-1.5" style={{ minWidth: 180 }}>
              <Field label="Canonical customer id (optional)">
                <Input value={customerId} onChange={(e) => setCustomerId(e.target.value)} placeholder="cust_..." />
              </Field>
            </div>
            <Button onClick={() => ask(question)} disabled={!question.trim() || agentQuery.isPending}>
              {agentQuery.isPending ? "Asking…" : "Ask"}
            </Button>
          </div>

          {agentQuery.data && (
            <div className="mt-4 rounded-[var(--radius-control)] border border-border p-3">
              <p className="text-sm font-medium text-foreground">{agentQuery.data.answer}</p>
              <p className="mt-2 text-xs text-muted-foreground">
                Intent: <span className="font-mono">{agentQuery.data.intent}</span> · Status:{" "}
                <Badge variant="neutral">{agentQuery.data.result.status}</Badge>
                {agentQuery.data.canonical_customer_id && <> · Customer: {agentQuery.data.canonical_customer_id}</>}
              </p>
              <details className="mt-2">
                <summary className="cursor-pointer text-xs text-muted-foreground">Show full source data</summary>
                <pre className="mt-2 max-h-96 overflow-auto whitespace-pre-wrap text-xs text-muted-foreground">
                  {JSON.stringify(agentQuery.data.result, null, 2)}
                </pre>
              </details>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

function TallyConnectContent() {
  usePageHeader("Tally Connect", "Live connection to TallyPrime's built-in HTTP server");
  const { data: status, refetch } = useTallyConnectStatus();
  const { saveConfig, fetchType } = useTallyConnectMutations();
  // null = not yet edited by the user — defaults to the server's real
  // saved config once it loads, without a setState-in-effect just to
  // seed it once (same pattern used throughout this migration).
  const [hostOverride, setHostOverride] = React.useState<string | null>(null);
  const [portOverride, setPortOverride] = React.useState<number | null>(null);
  const [message, setMessage] = React.useState("");

  const effectiveHost = hostOverride ?? status?.config.host ?? "localhost";
  const effectivePort = portOverride ?? status?.config.port ?? 9000;

  async function handleSaveConfig() {
    setMessage("");
    await saveConfig.mutateAsync({ host: effectiveHost, port: effectivePort });
    refetch();
    setMessage("Config saved");
  }

  async function handleFetch(type: "sales" | "stock" | "outstanding") {
    setMessage("");
    try {
      const result = await fetchType.mutateAsync(type);
      setMessage(`${type}: ${result.rows?.length ?? 0} rows fetched from Tally`);
    } catch {
      setMessage("Fetch failed — is Tally running with the HTTP server enabled?");
    }
  }

  return (
    // UI-match pass (app-wide sweep, batch 12) — same `.ai-workspace`
    // token scope as the other pages. Purely a token-cascade change;
    // the connection config, fetch mutations, and Tally AI Agent
    // section below are untouched.
    <div className="ai-workspace rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <MetricCard label="Connection" value={status?.connected ? "Connected" : "Not Connected"} tone={status?.connected ? "success" : "danger"} />
        <MetricCard label="Company" value={status?.company_name ?? "—"} />
      </div>

      {!status?.connected && (
        <div className="mt-4 rounded-[var(--radius-control)] border border-warning/40 bg-warning-soft px-4 py-3 text-sm text-foreground/80">
          Tally not connected. Open TallyPrime → Gateway of Tally → F1 (Help) → Settings → Connectivity → enable the
          HTTP server (default port 9000), then click Save &amp; Test below.
        </div>
      )}

      <div className="mt-6 grid max-w-md grid-cols-2 gap-4">
        <Field label="Host">
          <Input value={effectiveHost} onChange={(e) => setHostOverride(e.target.value)} />
        </Field>
        <Field label="Port">
          <Input type="number" value={effectivePort} onChange={(e) => setPortOverride(Number(e.target.value))} />
        </Field>
      </div>
      <Button onClick={handleSaveConfig} disabled={saveConfig.isPending} className="mt-3">
        {saveConfig.isPending ? "Saving…" : "Save & Test Connection"}
      </Button>

      {status?.connected && (
        <div className="mt-6 flex flex-wrap gap-2">
          <Button variant="outline" size="sm" onClick={() => handleFetch("sales")} disabled={fetchType.isPending}>
            Fetch Sales
          </Button>
          <Button variant="outline" size="sm" onClick={() => handleFetch("stock")} disabled={fetchType.isPending}>
            Fetch Stock
          </Button>
          <Button variant="outline" size="sm" onClick={() => handleFetch("outstanding")} disabled={fetchType.isPending}>
            Fetch Outstanding
          </Button>
        </div>
      )}
      {message && <p className="mt-3 text-sm text-muted-foreground">{message}</p>}

      <TallyIntelligenceSection />
    </div>
  );
}

export default function TallyConnectPage() {
  return (
    <RequireRole allow={TALLY_ROLES}>
      <TallyConnectContent />
    </RequireRole>
  );
}
