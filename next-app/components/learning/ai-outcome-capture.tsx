"use client";
import * as React from "react";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter, DialogClose } from "@/components/ui/dialog";
import { SectionSkeleton, ErrorState, EmptyState } from "@/components/shared/state-views";
import { useAiDatasetExport, useAiDatasetReadiness, useAiInteractionOutcome, useAiQualitySummary, useRecordAiInteractionOutcome } from "@/hooks/use-ai-learning";
import type { AiLearningExample, ManualOutcomeStatus } from "@/types/ai-learning";
import { describeError } from "@/lib/utils/error";
import { ClipboardList } from "lucide-react";

const MANUAL_OUTCOME_STATUSES: readonly ManualOutcomeStatus[] = ["SUCCESS", "FAILURE", "INCONCLUSIVE"];

// lib/utils/format.ts's formatLongDate assumes a DATE-ONLY string (it
// appends "T00:00:00" itself); every timestamp in this section is a full
// ISO datetime (created_at/updated_at/history timestamps all come from
// Python's datetime.now(timezone.utc).isoformat()), which formatLongDate
// silently mis-renders as "—" (confirmed directly — appending a second
// "T00:00:00" to an already-full ISO string produces an unparseable
// value). Rather than touch that shared, widely-used utility for this one
// phase, this local formatter handles a full ISO datetime correctly.
function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return new Intl.DateTimeFormat("en-IN", { day: "2-digit", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit" }).format(d);
}

function evaluationTone(evaluation: AiLearningExample["evaluation"]): "success" | "danger" | "neutral" {
  if (evaluation === "CORRECT") return "success";
  if (evaluation === "INCORRECT") return "danger";
  return "neutral";
}

function outcomeTone(status: ManualOutcomeStatus | null): "success" | "danger" | "neutral" {
  if (status === "SUCCESS") return "success";
  if (status === "FAILURE") return "danger";
  return "neutral";
}

// Section 2/10 — every row states plainly whether it is real evidence or
// a synthetic/test fixture; a synthetic record is never presented as real.
function RealSyntheticBadge({ isSynthetic }: { isSynthetic: boolean }) {
  return <Badge variant={isSynthetic ? "warning" : "success"}>{isSynthetic ? "SYNTHETIC" : "REAL"}</Badge>;
}

function ExampleMeta({ example }: { example: AiLearningExample }) {
  return (
    <p className="mt-1 text-xs text-muted-foreground">
      {example.question_category ?? "uncategorized"} · tools: {example.tools_used.length > 0 ? example.tools_used.join(", ") : "none"} ·{" "}
      {formatTimestamp(example.created_at)}
      {example.customer_scope_status === "CUSTOMER_SCOPED" && example.canonical_customer_id && (
        <> · Customer: {example.canonical_customer_id}</>
      )}
      {example.customer_scope_status === "UNRESOLVED" && <> · Customer identity pending review — not attributed</>}
    </p>
  );
}

// Section 3/4/11 — the outcome-recording form. SUCCESS/FAILURE/
// INCONCLUSIVE only (never OBSERVED — Section 3's explicit instruction;
// OBSERVED is structurally impossible here anyway, since
// record_manual_outcome() rejects it server-side). A non-empty
// explanation is mandatory. Recording a status that differs from an
// existing recorded outcome is a correction and requires explicit
// confirmation before it can be submitted — the backend itself always
// accepts it (Phase 51 Section 5's append-only history design has no
// concept of a blocking conflict), so this confirmation step is a UI
// safety net, not a workaround for a 409 that cannot occur.
function AiOutcomeCaptureDialog({ example, open, onOpenChange }: { example: AiLearningExample; open: boolean; onOpenChange: (open: boolean) => void }) {
  const [selected, setSelected] = React.useState<ManualOutcomeStatus | null>(null);
  const [explanation, setExplanation] = React.useState("");
  const [confirmCorrection, setConfirmCorrection] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const existing = useAiInteractionOutcome(example.feedback_id, open);
  const mutation = useRecordAiInteractionOutcome();

  function reset() {
    setSelected(null);
    setExplanation("");
    setConfirmCorrection(false);
    setError(null);
  }

  const existingStatus = existing.data?.outcome_status ?? null;
  const isCorrection = selected !== null && existingStatus !== null && selected !== existingStatus;
  const explanationValid = explanation.trim().length >= 5;
  const canSubmit = selected !== null && explanationValid && (!isCorrection || confirmCorrection) && !mutation.isPending;

  async function submit() {
    if (!selected) return;
    setError(null);
    try {
      await mutation.mutateAsync({ feedbackId: example.feedback_id, outcomeStatus: selected, note: explanation.trim() });
      onOpenChange(false);
      reset();
    } catch (err) {
      setError(describeError(err).description);
    }
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(o) => {
        onOpenChange(o);
        if (!o) reset();
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Record real business outcome</DialogTitle>
          <DialogDescription>
            AI chat interaction · {example.question_category ?? "uncategorized"} · {formatTimestamp(example.created_at)}
          </DialogDescription>
        </DialogHeader>

        <div className="flex flex-wrap items-center gap-2">
          <RealSyntheticBadge isSynthetic={example.is_synthetic} />
          <Badge variant={evaluationTone(example.evaluation)}>{example.evaluation}</Badge>
          <span className="text-xs text-muted-foreground">basis: {example.evaluation_basis.replace(/_/g, " ")}</span>
        </div>
        <ExampleMeta example={example} />

        {existing.isLoading && <p className="text-xs text-muted-foreground">Checking for an existing outcome…</p>}
        {existing.data && (
          <div className="rounded-[var(--radius-control)] border border-border p-2 text-xs text-muted-foreground">
            <p>
              Current recorded outcome: <Badge variant={outcomeTone(existing.data.outcome_status)}>{existing.data.outcome_status}</Badge> — by{" "}
              {existing.data.recorded_by} ({existing.data.recorded_by_role})
            </p>
            <p className="mt-1">&ldquo;{existing.data.note}&rdquo;</p>
            {existing.data.history.length > 1 && (
              <details className="mt-1">
                <summary className="cursor-pointer">Full history ({existing.data.history.length} event(s))</summary>
                <ul className="mt-1 space-y-1">
                  {existing.data.history.map((h) => (
                    <li key={h.event_id}>
                      {formatTimestamp(h.timestamp)} — {h.outcome_status} by {h.username}
                      {h.is_correction ? " (correction)" : ""}: &ldquo;{h.note}&rdquo;
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </div>
        )}
        {!existing.isLoading && !existing.data && (
          <p className="text-xs text-muted-foreground">No outcome recorded yet for this interaction.</p>
        )}

        <div>
          <p className="mb-1.5 text-xs font-medium text-foreground">Outcome</p>
          <div className="flex gap-2">
            {MANUAL_OUTCOME_STATUSES.map((status) => (
              <Button key={status} type="button" size="sm" variant={selected === status ? "default" : "outline"} onClick={() => setSelected(status)}>
                {status}
              </Button>
            ))}
          </div>
        </div>

        <div className="space-y-1.5">
          <Label htmlFor={`ai-outcome-explanation-${example.feedback_id}`}>Explanation (required)</Label>
          <textarea
            id={`ai-outcome-explanation-${example.feedback_id}`}
            className="flex w-full rounded-[var(--radius-control)] border border-border bg-surface px-3 py-2 text-sm"
            rows={3}
            value={explanation}
            onChange={(e) => setExplanation(e.target.value)}
            placeholder='e.g. "Customer confirmed the outstanding figure was correct and paid within the week."'
          />
          {explanation.length > 0 && !explanationValid && (
            <p className="text-xs text-danger">A real explanation needs at least 5 characters.</p>
          )}
        </div>

        {isCorrection && (
          <label className="flex items-center gap-2 text-xs text-muted-foreground">
            <input type="checkbox" checked={confirmCorrection} onChange={(e) => setConfirmCorrection(e.target.checked)} />
            This changes the previously recorded outcome ({existingStatus} → {selected}). I understand this is a correction and the
            full history will be preserved.
          </label>
        )}

        {error && <p className="text-xs text-danger">{error}</p>}

        <DialogFooter>
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button onClick={submit} disabled={!canSubmit}>
            {mutation.isPending ? "Recording…" : "Confirm"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function ExampleRow({ example }: { example: AiLearningExample }) {
  const [open, setOpen] = React.useState(false);
  return (
    <li className="rounded-[var(--radius-control)] border border-border p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <RealSyntheticBadge isSynthetic={example.is_synthetic} />
          <Badge variant={evaluationTone(example.evaluation)}>{example.evaluation}</Badge>
          {example.has_manual_outcome && example.outcome_status && (
            <Badge variant={outcomeTone(example.outcome_status)}>{example.outcome_status}</Badge>
          )}
        </div>
        <Button size="sm" variant="outline" onClick={() => setOpen(true)}>
          {example.has_manual_outcome ? "Review / Correct Outcome" : "Record Outcome"}
        </Button>
      </div>
      <ExampleMeta example={example} />
      <AiOutcomeCaptureDialog example={example} open={open} onOpenChange={setOpen} />
    </li>
  );
}

// Section 2 — the outcome-capture worklist. Built entirely from
// GET /api/ai/dataset/export (already the minimum-metadata, no-raw-text
// view Phase 51 built) — no new endpoint was added to list interactions.
function OutcomeWorklist() {
  const dataset = useAiDatasetExport();

  if (dataset.isLoading) return <SectionSkeleton rows={3} />;
  if (dataset.isError) return <ErrorState description="Could not load AI interaction evidence." onRetry={() => dataset.refetch()} />;
  if (!dataset.data) return null;

  const pending = dataset.data.examples.filter((e) => !e.has_manual_outcome);
  const reviewed = dataset.data.examples.filter((e) => e.has_manual_outcome);

  if (dataset.data.examples.length === 0) {
    return (
      <EmptyState
        icon={ClipboardList}
        title="No AI chat interactions with feedback yet"
        description="An interaction needs at least one submitted feedback record (from the Ask Business AI panel) before an outcome can be recorded against it."
      />
    );
  }

  return (
    <div className="space-y-4">
      <div>
        <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Needs an outcome ({pending.length})</p>
        {pending.length === 0 ? (
          <p className="mt-1 text-xs text-muted-foreground">Every tracked interaction already has a recorded outcome.</p>
        ) : (
          <ul className="mt-2 space-y-2">
            {pending.map((e) => (
              <ExampleRow key={e.feedback_id} example={e} />
            ))}
          </ul>
        )}
      </div>
      {reviewed.length > 0 && (
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Already has an outcome ({reviewed.length})</p>
          <p className="text-xs text-muted-foreground">Review what was recorded, or correct it if it was wrong.</p>
          <ul className="mt-2 space-y-2">
            {reviewed.map((e) => (
              <ExampleRow key={e.feedback_id} example={e} />
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function StatTile({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="rounded-[var(--radius-control)] border border-border p-3">
      <p className="text-xs uppercase tracking-wide text-muted-foreground">{label}</p>
      <p className="text-lg font-semibold text-foreground">{value}</p>
    </div>
  );
}

// Section 5 — the trusted-backend quality/readiness summary. Nothing here
// is recomputed client-side; every number is read directly from
// GET /api/ai/quality/summary and GET /api/ai/dataset/readiness.
function QualityAndReadinessSummary() {
  const quality = useAiQualitySummary();
  const readiness = useAiDatasetReadiness();

  return (
    <div className="space-y-4">
      {quality.isLoading && <SectionSkeleton rows={2} />}
      {quality.isError && <ErrorState description="Could not load the AI quality summary." onRetry={() => quality.refetch()} />}
      {quality.data && (
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Feedback Categories</p>
          <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
            {Object.entries(quality.data.by_category).map(([category, count]) => (
              <div key={category} className="rounded-[var(--radius-control)] border border-border p-2">
                <p className="text-xs text-muted-foreground">{category.replace(/_/g, " ")}</p>
                <p className="text-base font-semibold text-foreground">{count}</p>
              </div>
            ))}
          </div>
          <p className="mt-2 text-xs text-muted-foreground">
            {quality.data.recent_trend.status === "INSUFFICIENT_DATA"
              ? `Trend: INSUFFICIENT_DATA — ${quality.data.recent_trend.reason}`
              : `Trend: earlier accept rate ${quality.data.recent_trend.earlier_accept_rate} (n=${quality.data.recent_trend.earlier_count}) → recent ${quality.data.recent_trend.recent_accept_rate} (n=${quality.data.recent_trend.recent_count})`}
          </p>
        </div>
      )}

      {readiness.isLoading && <SectionSkeleton rows={2} />}
      {readiness.isError && <ErrorState description="Could not load dataset readiness." onRetry={() => readiness.refetch()} />}
      {readiness.data && (
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Dataset Readiness &amp; Data Quality</p>
          <p className="mt-1 text-xs text-muted-foreground">
            This dataset&rsquo;s readiness status doubles as its data-quality signal — see the itemized blockers below rather than a
            separate quality score.
          </p>
          <div className="mt-2 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <StatTile label="Total Evidence" value={readiness.data.real_example_count + readiness.data.synthetic_example_count} />
            <StatTile label="Real / Synthetic" value={`${readiness.data.real_example_count} / ${readiness.data.synthetic_example_count}`} />
            <StatTile label="Labeled Outcomes" value={readiness.data.outcome_diversity.examples_with_manual_outcome} />
            <StatTile label="Evaluable Examples" value={readiness.data.evaluable_count} />
            <StatTile label="SUCCESS" value={readiness.data.outcome_diversity.counts.SUCCESS ?? 0} />
            <StatTile label="FAILURE" value={readiness.data.outcome_diversity.counts.FAILURE ?? 0} />
            <StatTile label="INCONCLUSIVE" value={readiness.data.outcome_diversity.counts.INCONCLUSIVE ?? 0} />
            <StatTile
              label="OBSERVED"
              value={<span className="text-xs italic text-muted-foreground">N/A — never a manual outcome here</span>}
            />
          </div>
          <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <StatTile
              label="Temporal Coverage"
              value={`${readiness.data.temporal_coverage.distinct_days} day(s)`}
            />
            <StatTile label="Category Coverage" value={`${readiness.data.category_coverage.categories_represented} categor(y/ies)`} />
            <StatTile label="Customer Diversity" value={`${readiness.data.customer_diversity.distinct_customers} customer(s)`} />
          </div>
          <div className="mt-3">
            <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Status</p>
            <Badge variant="neutral">{readiness.data.status}</Badge>
          </div>
          <div className="mt-3">
            <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Current Blockers</p>
            <ul className="mt-1 space-y-0.5">
              {readiness.data.blockers.map((b) => (
                <li key={b} className="text-xs text-muted-foreground">
                  · {b}
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
}

// Phase 54 — the AI Interaction Outcome capture section, added to the
// existing Learning Intelligence page. Deliberately titled/described to
// make the separation from the Recommendation Evidence system (the rest
// of this page) and from operational feedback (the Ask Business AI
// panel's own accept/reject buttons) explicit to the reader — Section 6:
// "Keep operational AI feedback distinct from actual business outcomes."
export function AiInteractionOutcomeSection() {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <ClipboardList className="size-4" /> AI Interaction Outcomes (Ask Business AI)
        </CardTitle>
        <CardDescription>
          A separate system from the Recommendation Evidence below — this tracks real business outcomes for individual Ask Business AI
          chat interactions (Phase 51). Feedback (did the user accept the answer) is never treated as proof of SUCCESS; only an explicit
          SUCCESS/FAILURE/INCONCLUSIVE choice with a real explanation is.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-6">
        <QualityAndReadinessSummary />
        <div className="border-t border-border pt-4">
          <OutcomeWorklist />
        </div>
      </CardContent>
    </Card>
  );
}
