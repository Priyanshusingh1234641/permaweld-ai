"use client";
import * as React from "react";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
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
  useCaptureRecommendationEvidence,
  useCollectionHealth,
  useDatasetQuality,
  useDatasetReadiness,
  useLearningDataset,
  useLearningEvidence,
  useLearningOperations,
  useMarkRecommendationViewed,
  useRecordRecommendationFeedback,
  useRecordRecommendationOutcome,
  useRunObservationSweep,
  useTrainingReadiness,
} from "@/hooks/use-learning";
import { useCustomer360 } from "@/hooks/use-customer-360";
import { AiInteractionOutcomeSection } from "@/components/learning/ai-outcome-capture";
import type { CategoryReadiness, LearningEvidenceRecord, ManualOutcomeStatus, WorkflowGroupsResult } from "@/types/learning";
import { DATA_NOT_AVAILABLE } from "@/types/learning";
import { formatLongDate } from "@/lib/utils/format";
import { ApiError } from "@/lib/api/client";
import { describeError } from "@/lib/utils/error";
import { BrainCircuit, ClipboardCheck } from "lucide-react";

// Phase 36A — a real MD user recording what actually happened, only ever
// on a real event. ACCEPTED/VIEWED/OBSERVED/time-elapsed never imply one
// of these three; only an explicit SUCCESS/FAILURE/INCONCLUSIVE choice
// plus a real, required explanation does. Replaces Phase 24's free-form
// inline buttons with a proper confirmation dialog that also shows enough
// context (category, date, VERIFIED customer if any) to know what is
// being evaluated, and safely refuses to silently overwrite an existing
// terminal human outcome (backend returns 409 — surfaced here, not masked).
function OutcomeCaptureDialog({ item }: { item: LearningEvidenceRecord }) {
  const [open, setOpen] = React.useState(false);
  const [selected, setSelected] = React.useState<ManualOutcomeStatus | null>(null);
  const [explanation, setExplanation] = React.useState("");
  const [confirmCorrection, setConfirmCorrection] = React.useState(false);
  const [conflict, setConflict] = React.useState<{ existing_outcome_status?: string; existing_recorded_by?: string } | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const outcomeMutation = useRecordRecommendationOutcome();
  // Only ever fetched for a real VERIFIED (CUSTOMER_SCOPED) canonical id —
  // never for an UNRESOLVED (MATCH_REVIEW_REQUIRED/CONFLICT) attribution.
  const customer = useCustomer360(item.customer_scope_status === "CUSTOMER_SCOPED" ? item.canonical_customer_id : null);

  const hasExistingHumanOutcome = item.outcome_source === "human";
  const needsConfirmation = hasExistingHumanOutcome || conflict !== null;

  function reset() {
    setSelected(null);
    setExplanation("");
    setConfirmCorrection(false);
    setConflict(null);
    setError(null);
  }

  async function submit() {
    if (!selected || !explanation.trim()) return;
    setError(null);
    try {
      await outcomeMutation.mutateAsync({ evidenceId: item.evidence_id, outcome: selected, explanation: explanation.trim(), confirmCorrection });
      setOpen(false);
      reset();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        const detail = (err.body as { detail?: { existing_outcome_status?: string; existing_recorded_by?: string } } | undefined)?.detail;
        setConflict(detail ?? {});
      } else {
        setError(describeError(err).description);
      }
    }
  }

  return (
    <>
      <Button size="sm" variant="outline" onClick={() => setOpen(true)}>
        {hasExistingHumanOutcome ? "Correct Outcome" : "Record Outcome"}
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
            <DialogTitle>Record real business outcome</DialogTitle>
            <DialogDescription>
              &ldquo;{item.summary}&rdquo; · {item.category ?? "uncategorized"} · observed {formatLongDate(item.first_observed_at)}
              {item.customer_scope_status === "CUSTOMER_SCOPED" && customer.data?.identity?.display_name && (
                <> · Customer: {customer.data.identity.display_name}</>
              )}
              {item.customer_scope_status === "UNRESOLVED" && <> · Customer identity pending review — not attributed</>}
            </DialogDescription>
          </DialogHeader>

          <p className="text-xs text-muted-foreground">
            Current feedback status: {item.feedback_status} · Current outcome:{" "}
            {item.outcome_status ? `${item.outcome_status} (${item.outcome_source})` : "none recorded yet"}
          </p>

          {hasExistingHumanOutcome && !conflict && (
            <p className="text-xs text-warning">
              This evidence already has a real recorded outcome: {item.outcome_status} by {item.outcome_recorded_by}. Recording again
              requires explicit confirmation below.
            </p>
          )}
          {conflict && (
            <p className="text-xs text-danger">
              Already recorded as {conflict.existing_outcome_status ?? "an outcome"}
              {conflict.existing_recorded_by ? ` by ${conflict.existing_recorded_by}` : ""}. Check the box below to replace it.
            </p>
          )}

          <div className="flex gap-2">
            {(["SUCCESS", "FAILURE", "INCONCLUSIVE"] as const).map((status) => (
              <Button key={status} size="sm" variant={selected === status ? "default" : "outline"} onClick={() => setSelected(status)}>
                {status}
              </Button>
            ))}
          </div>

          <div className="space-y-1.5">
            <Label htmlFor={`outcome-explanation-${item.evidence_id}`}>Explanation (required)</Label>
            <Input
              id={`outcome-explanation-${item.evidence_id}`}
              value={explanation}
              onChange={(e) => setExplanation(e.target.value)}
              placeholder='e.g. "Customer placed an order after the recommendation."'
            />
          </div>

          {needsConfirmation && (
            <label className="flex items-center gap-2 text-xs text-muted-foreground">
              <input type="checkbox" checked={confirmCorrection} onChange={(e) => setConfirmCorrection(e.target.checked)} />
              I understand this will replace the existing recorded outcome.
            </label>
          )}

          {error && <p className="text-xs text-danger">{error}</p>}

          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline">Cancel</Button>
            </DialogClose>
            <Button
              onClick={submit}
              disabled={!selected || !explanation.trim() || outcomeMutation.isPending || (needsConfirmation && !confirmCorrection)}
            >
              {outcomeMutation.isPending ? "Recording…" : "Confirm"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

// Phase 24 — read-only outcome/evaluation summary (the OutcomeCaptureDialog
// above is the only way to CHANGE this; this component never itself
// submits anything).
function OutcomeSummary({ item }: { item: LearningEvidenceRecord }) {
  return (
    <div className="mt-2 border-t border-border pt-2">
      <p className="text-xs text-muted-foreground">
        Outcome:{" "}
        {item.outcome_status ? (
          <>
            <Badge variant="neutral">{item.outcome_status}</Badge>
            {item.outcome_source === "human" ? (
              <> — recorded by {item.outcome_recorded_by}{item.outcome_note ? `: "${item.outcome_note}"` : ""}</>
            ) : (
              <> — OBSERVED — NOT A HUMAN-CONFIRMED OUTCOME{item.outcome_note ? `: "${item.outcome_note}"` : ""}</>
            )}
          </>
        ) : (
          "Not yet checked"
        )}
      </p>
      <p className="mt-1 text-xs text-muted-foreground">Evaluation: {item.evaluation_status ?? "Not yet evaluated"}</p>
      <div className="mt-2">
        <OutcomeCaptureDialog item={item} />
      </div>
    </div>
  );
}

// Phase 23 — Continuous Learning Foundation. md-only, matching the same
// gate the Recommendation Feed itself already uses. Everything below is
// read directly from agent_core.learning's real, persisted evidence store
// — no chart, trend, or confidence value here is invented. Where real
// data does not yet exist, the status says so explicitly (NOT_READY /
// COLLECTING_DATA / INSUFFICIENT_DATA / THRESHOLD_NOT_DEFINED) rather than
// showing an empty chart or a fabricated placeholder.
// Fix 7 — raw backend status keys (e.g. "needs_decision") previously
// relied on a CSS `uppercase` transform to look intentional regardless
// of casing; this label now shows real sentence case instead.
function humanizeStatus(status: string): string {
  const words = status.replace(/_/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

function readinessTone(status: CategoryReadiness["status"]): "neutral" | "warning" | "success" {
  if (status === "READY_FOR_EVALUATION") return "success";
  if (status === "COLLECTING_DATA") return "warning";
  return "neutral";
}

// Phase 25 — Dataset Quality Validator status tone.
function qualityTone(status: "HEALTHY" | "WARNING" | "INVALID"): "success" | "warning" | "danger" {
  if (status === "HEALTHY") return "success";
  if (status === "WARNING") return "warning";
  return "danger";
}

// Phase 34 — outcome diversity tone. SINGLE_CLASS is a warning (Part 13:
// 100% one outcome must never read as healthy/ready), never a danger (it
// is a normal, expected early state, not a defect).
function diversityTone(status: "NO_EVALUABLE_OUTCOMES" | "SINGLE_CLASS" | "DIVERSE"): "neutral" | "warning" | "success" {
  if (status === "DIVERSE") return "success";
  if (status === "SINGLE_CLASS") return "warning";
  return "neutral";
}

// Phase 36A, Part 7 — per-item context: recommendation, category, date,
// source, real feedback state, and the VERIFIED customer if this evidence
// is genuinely CUSTOMER_SCOPED (never shown for an UNRESOLVED/pending
// identity review — see item.customer_scope_status).
function PendingItemHeader({ item }: { item: LearningEvidenceRecord }) {
  const customer = useCustomer360(item.customer_scope_status === "CUSTOMER_SCOPED" ? item.canonical_customer_id : null);
  return (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div>
        <p className="text-sm font-medium text-foreground">{item.summary}</p>
        <p className="mt-1 text-xs text-muted-foreground">
          {item.category ?? "uncategorized"} · observed {formatLongDate(item.first_observed_at)} · Source: {item.source}
          {item.customer_scope_status === "CUSTOMER_SCOPED" && customer.data?.identity?.display_name && (
            <> · Customer: {customer.data.identity.display_name}</>
          )}
          {item.customer_scope_status === "UNRESOLVED" && <> · Customer identity pending review — not attributed</>}
        </p>
      </div>
      <Badge variant="neutral">{item.feedback_status}</Badge>
    </div>
  );
}

// Phase 36A, Part 4 — groups the SAME real evidence into the MD-facing
// workflow vocabulary. NOT_SUITABLE_FOR_LEARNING and COMPLETED are not
// actionable here — COMPLETED already has a real outcome (see the full
// history card below to review it); NOT_SUITABLE_FOR_LEARNING only ever
// holds non-"recommendation" evidence with no discrete outcome path.
function PendingLearningOutcomesList({
  workflowGroups,
  evidenceById,
  markViewed,
  feedback,
}: {
  workflowGroups: WorkflowGroupsResult;
  evidenceById: Map<string, LearningEvidenceRecord>;
  markViewed: ReturnType<typeof useMarkRecommendationViewed>;
  feedback: ReturnType<typeof useRecordRecommendationFeedback>;
}) {
  const needsDecision = workflowGroups.groups.NEEDS_DECISION.map((i) => evidenceById.get(i.evidence_id)).filter(
    (e): e is LearningEvidenceRecord => Boolean(e)
  );
  const outcomePending = workflowGroups.groups.OUTCOME_PENDING.map((i) => evidenceById.get(i.evidence_id)).filter(
    (e): e is LearningEvidenceRecord => Boolean(e)
  );

  if (needsDecision.length === 0 && outcomePending.length === 0) {
    return (
      <EmptyState
        icon={ClipboardCheck}
        title="Nothing needs attention right now"
        description="Every observed recommendation is either already decided and outcome-recorded, or not suitable for learning. This means more real data is needed, not that anything is broken."
      />
    );
  }

  return (
    <div className="space-y-4">
      {needsDecision.length > 0 && (
        <div>
          <p className="text-xs font-semibold tracking-wide text-muted-foreground">Needs Decision ({needsDecision.length})</p>
          <ul className="mt-2 space-y-2">
            {needsDecision.map((item) => (
              <li key={item.evidence_id} className="rounded-[var(--radius-control)] border border-border p-3">
                <PendingItemHeader item={item} />
                <div className="mt-2 flex gap-2">
                  <Button size="sm" variant="outline" onClick={() => markViewed.mutate(item.evidence_id)} disabled={markViewed.isPending}>
                    Mark Viewed
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => feedback.mutate({ evidenceId: item.evidence_id, decision: "ACCEPTED" })}
                    disabled={feedback.isPending}
                  >
                    Accept
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => feedback.mutate({ evidenceId: item.evidence_id, decision: "REJECTED" })}
                    disabled={feedback.isPending}
                  >
                    Reject
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
      {outcomePending.length > 0 && (
        <div>
          <p className="text-xs font-semibold tracking-wide text-muted-foreground">Outcome Pending ({outcomePending.length})</p>
          <p className="text-xs text-muted-foreground">A decision was made — record what actually happened, once it genuinely has.</p>
          <ul className="mt-2 space-y-2">
            {outcomePending.map((item) => (
              <li key={item.evidence_id} className="rounded-[var(--radius-control)] border border-border p-3">
                <PendingItemHeader item={item} />
                <div className="mt-2">
                  <OutcomeCaptureDialog item={item} />
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function LearningIntelligenceContent() {
  usePageHeader("Learning Intelligence", "Continuous learning foundation — real evidence collection, not a trained model");

  const evidence = useLearningEvidence();
  const readiness = useTrainingReadiness();
  const dataset = useLearningDataset();
  const quality = useDatasetQuality(false);
  const capture = useCaptureRecommendationEvidence();
  const observationSweep = useRunObservationSweep();
  const datasetReadiness = useDatasetReadiness();
  const markViewed = useMarkRecommendationViewed();
  const feedback = useRecordRecommendationFeedback();
  const operations = useLearningOperations();
  const collectionHealth = useCollectionHealth();

  return (
    // UI-match pass (app-wide sweep, batch 15) — same `.ai-workspace`
    // token scope as the other pages. Purely a token-cascade change —
    // this is the largest file in the app (943 lines) but every
    // mutation (capture, observation sweep, mark-viewed, accept/reject,
    // outcome-recording dialogs, full-validation) and every readiness/
    // quality status card below is completely untouched.
    <div className="ai-workspace space-y-6">
      {/* 1. Learning Status */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <BrainCircuit className="size-4" /> Learning Status
          </CardTitle>
          <CardDescription>
            This page only observes what the existing agents already produce. It never replaces an authoritative
            business calculation and never trains a model — see Training Readiness below.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="outline" onClick={() => capture.mutate()} disabled={capture.isPending}>
              {capture.isPending ? "Capturing…" : "Capture Current Recommendations Now"}
            </Button>
            <Button size="sm" variant="outline" onClick={() => observationSweep.mutate()} disabled={observationSweep.isPending}>
              {observationSweep.isPending ? "Checking…" : "Run Automatic Observation Sweep"}
            </Button>
          </div>
          {capture.isSuccess && (
            <p className="mt-2 text-xs text-muted-foreground">
              Observed {capture.data.recommendations_observed} recommendation(s) — {capture.data.total_recommendation_evidence}{" "}
              total tracked to date.
            </p>
          )}
          {observationSweep.isSuccess && (
            <p className="mt-2 text-xs text-muted-foreground">
              Checked {observationSweep.data.checked} record(s) —{" "}
              {Object.entries(observationSweep.data.counts)
                .map(([status, count]) => `${count} ${status.replace(/_/g, " ")}`)
                .join(", ")}
              . Never a SUCCESS/FAILURE claim — only a neutral, real OBSERVED signal where a later real event exists.
            </p>
          )}
        </CardContent>
      </Card>

      {/* Phase 54 — AI Interaction Outcome capture (Ask Business AI chat,
          Phase 51's outcomes.py/dataset.py/quality.py). Deliberately a
          separate card, clearly labeled, from the Recommendation Evidence
          workflow below — two different domains this codebase has kept
          apart since Phase 46/48/51. */}
      <AiInteractionOutcomeSection />

      {/* Phase 36A — Pending Learning Outcomes. The primary MD action
          surface: what needs a decision, what is waiting for a real
          outcome, and what is already complete — grouped from the same
          real pending-feedback data the "Recommendation Feedback Status"
          card below already shows, never a second lifecycle. */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <ClipboardCheck className="size-4" /> Pending Learning Outcomes
          </CardTitle>
          <CardDescription>
            Recommendations that need MD attention — a decision, or a real outcome. ACCEPTED, VIEWED, and OBSERVED are never treated
            as SUCCESS; only an explicit human choice below is.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {(operations.isLoading || evidence.isLoading) && <SectionSkeleton rows={3} />}
          {operations.isError && <ErrorState description="Could not load pending learning outcomes." onRetry={() => operations.refetch()} />}
          {operations.data && evidence.data && (
            <PendingLearningOutcomesList
              workflowGroups={operations.data.workflow_groups}
              evidenceById={new Map(evidence.data.evidence.map((e) => [e.evidence_id, e]))}
              markViewed={markViewed}
              feedback={feedback}
            />
          )}
        </CardContent>
      </Card>

      {/* 2 & 3. Historical Evidence + Recommendation Outcomes */}
      <Card>
        <CardHeader>
          <CardTitle>Historical Evidence &amp; Recommendation Outcomes</CardTitle>
          <CardDescription>Full history — every real recommendation observed to date, with any real feedback/outcome recorded against it.</CardDescription>
        </CardHeader>
        <CardContent>
          {evidence.isLoading && <SectionSkeleton rows={3} />}
          {evidence.isError && <ErrorState description="Could not load learning evidence." onRetry={() => evidence.refetch()} />}
          {evidence.data && evidence.data.evidence.length === 0 && (
            <EmptyState icon={BrainCircuit} title="No evidence collected yet" description="No recommendation has been observed yet — use the button above, or wait for the daily snapshot job to run." />
          )}
          {evidence.data && evidence.data.evidence.length > 0 && (
            <ul className="space-y-3">
              {evidence.data.evidence.map((item) => (
                <li key={item.evidence_id} className="rounded-[var(--radius-control)] border border-border p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-sm font-medium text-foreground">{item.summary}</p>
                    <Badge variant="neutral">{item.feedback_status}</Badge>
                  </div>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Source: {item.source} · Data quality: {item.data_quality} · First observed {formatLongDate(item.first_observed_at)} ·
                    Seen {item.observation_count} time(s)
                  </p>
                  <div className="mt-2 flex gap-2">
                    <Button size="sm" variant="outline" onClick={() => markViewed.mutate(item.evidence_id)} disabled={markViewed.isPending}>
                      Mark Viewed
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => feedback.mutate({ evidenceId: item.evidence_id, decision: "ACCEPTED" })}
                      disabled={feedback.isPending}
                    >
                      Accept
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => feedback.mutate({ evidenceId: item.evidence_id, decision: "REJECTED" })}
                      disabled={feedback.isPending}
                    >
                      Reject
                    </Button>
                  </div>
                  <OutcomeSummary item={item} />
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      {/* Phase 26, Part 2 — Data Accumulation */}
      <Card>
        <CardHeader>
          <CardTitle>Data Accumulation</CardTitle>
          <CardDescription>Real, persisted counts only — a missing timestamp is shown as DATA NOT AVAILABLE, never invented.</CardDescription>
        </CardHeader>
        <CardContent>
          {operations.isLoading && <SectionSkeleton rows={2} />}
          {operations.isError && <ErrorState description="Could not load accumulation status." onRetry={() => operations.refetch()} />}
          {operations.data && (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {(
                [
                  ["Total Evidence", operations.data.accumulation.total_evidence_records],
                  ["Total Feedback", operations.data.accumulation.total_feedback_records],
                  ["Total Outcomes", operations.data.accumulation.total_outcomes],
                  ["Evaluable Records", operations.data.accumulation.evaluable_records],
                ] as const
              ).map(([label, value]) => (
                <div key={label} className="rounded-[var(--radius-control)] border border-border p-3">
                  <p className="text-xs tracking-wide text-muted-foreground">{label}</p>
                  <p className="text-lg font-semibold text-foreground">{value}</p>
                </div>
              ))}
              {(
                [
                  ["First Evidence At", operations.data.accumulation.first_evidence_at],
                  ["Latest Evidence At", operations.data.accumulation.latest_evidence_at],
                  ["Latest Feedback At", operations.data.accumulation.latest_feedback_at],
                  ["Latest Outcome At", operations.data.accumulation.latest_outcome_at],
                ] as const
              ).map(([label, value]) => (
                <div key={label} className="rounded-[var(--radius-control)] border border-border p-3">
                  <p className="text-xs tracking-wide text-muted-foreground">{label}</p>
                  <p className="text-sm text-foreground">
                    {value === DATA_NOT_AVAILABLE ? <span className="italic text-muted-foreground">DATA NOT AVAILABLE</span> : formatLongDate(value)}
                  </p>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Phase 26, Part 3 — Pending Feedback Follow-up */}
      <Card>
        <CardHeader>
          <CardTitle>Recommendation Feedback Status</CardTitle>
          <CardDescription>Objective lifecycle state only — nothing here is ever auto-rejected or auto-expired.</CardDescription>
        </CardHeader>
        <CardContent>
          {operations.data && (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {(
                Object.entries(operations.data.pending_feedback.counts) as [string, number][]
              ).map(([status, count]) => (
                <div key={status} className="rounded-[var(--radius-control)] border border-border p-3">
                  <p className="text-xs tracking-wide text-muted-foreground">{humanizeStatus(status)}</p>
                  <p className="text-lg font-semibold text-foreground">{count}</p>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Phase 26, Part 4 — Learning Lifecycle Health */}
      <Card>
        <CardHeader>
          <CardTitle>Learning Lifecycle</CardTitle>
          <CardDescription>Recommendation lifecycle (human decisions) and outcome states (what actually happened) — kept separate, never merged.</CardDescription>
        </CardHeader>
        <CardContent>
          {operations.data && (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <p className="text-xs font-semibold tracking-wide text-muted-foreground">Recommendation Lifecycle</p>
                <div className="mt-2 grid grid-cols-2 gap-2">
                  {Object.entries(operations.data.lifecycle.recommendation_lifecycle).map(([status, count]) => (
                    <div key={status} className="rounded-[var(--radius-control)] border border-border p-2">
                      <p className="text-xs text-muted-foreground">{status}</p>
                      <p className="text-base font-semibold text-foreground">{count}</p>
                    </div>
                  ))}
                </div>
              </div>
              <div>
                <p className="text-xs font-semibold tracking-wide text-muted-foreground">Outcome States</p>
                <div className="mt-2 grid grid-cols-2 gap-2">
                  {Object.entries(operations.data.lifecycle.outcome_states).map(([status, count]) => (
                    <div key={status} className="rounded-[var(--radius-control)] border border-border p-2">
                      <p className="text-xs text-muted-foreground">{status}</p>
                      <p className="text-base font-semibold text-foreground">{count}</p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* 4. Prediction Evaluation */}
      <Card>
        <CardHeader>
          <CardTitle>Prediction Evaluation</CardTitle>
        </CardHeader>
        <CardContent>
          {readiness.data && readiness.data.predictions.evidence_count === 0 ? (
            <p className="text-sm italic text-muted-foreground">
              DATA NOT AVAILABLE — no real, discrete prediction exists anywhere in the current system to evaluate
              (Stock&rsquo;s demand forecast and the Cash Flow/Tender/Pricing projections are live, on-demand estimates
              with no persisted identity to check against a later outcome).
            </p>
          ) : (
            <p className="text-sm text-muted-foreground">
              {readiness.data?.predictions.evidence_count ?? 0} prediction(s) tracked — see Data Readiness below.
            </p>
          )}
        </CardContent>
      </Card>

      {/* 5. Data Readiness */}
      <Card>
        <CardHeader>
          <CardTitle>Data Readiness</CardTitle>
          <CardDescription>Real accumulated evidence counts, per category — never an invented percentage.</CardDescription>
        </CardHeader>
        <CardContent>
          {readiness.isLoading && <SectionSkeleton rows={3} />}
          {readiness.isError && <ErrorState description="Could not load readiness status." onRetry={() => readiness.refetch()} />}
          {readiness.data && (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {Object.entries(readiness.data.recommendations.by_category).map(([category, status]) => (
                <div key={category} className="rounded-[var(--radius-control)] border border-border p-3">
                  <p className="text-xs tracking-wide text-muted-foreground">{humanizeStatus(category)}</p>
                  <Badge variant={readinessTone(status.status)}>{status.status}</Badge>
                  <p className="mt-1 text-xs text-muted-foreground">{status.evidence_count} record(s)</p>
                </div>
              ))}
              <div className="rounded-[var(--radius-control)] border border-border p-3">
                <p className="text-xs tracking-wide text-muted-foreground">Predictions</p>
                <Badge variant={readinessTone(readiness.data.predictions.status)}>{readiness.data.predictions.status}</Badge>
                <p className="mt-1 text-xs text-muted-foreground">{readiness.data.predictions.evidence_count} record(s)</p>
              </div>
              <div className="rounded-[var(--radius-control)] border border-border p-3">
                <p className="text-xs tracking-wide text-muted-foreground">Alerts</p>
                <Badge variant={readinessTone(readiness.data.alerts.status)}>{readiness.data.alerts.status}</Badge>
                <p className="mt-1 text-xs text-muted-foreground">{readiness.data.alerts.evidence_count} record(s)</p>
              </div>
              <div className="rounded-[var(--radius-control)] border border-border p-3">
                <p className="text-xs tracking-wide text-muted-foreground">Snapshots</p>
                <Badge variant={readinessTone(readiness.data.snapshots.status)}>{readiness.data.snapshots.status}</Badge>
                <p className="mt-1 text-xs text-muted-foreground">{readiness.data.snapshots.evidence_count} record(s)</p>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Learning Dataset Readiness */}
      <Card>
        <CardHeader>
          <CardTitle>Learning Dataset</CardTitle>
          <CardDescription>Recommendation → Feedback → Outcome → Evaluation, joined read-only from the evidence store above.</CardDescription>
        </CardHeader>
        <CardContent>
          {dataset.isLoading && <SectionSkeleton rows={1} />}
          {dataset.isError && <ErrorState description="Could not load the learning dataset." onRetry={() => dataset.refetch()} />}
          {dataset.data && (
            <p className="text-sm text-muted-foreground">
              {dataset.data.total_examples} example(s) tracked — {dataset.data.evaluable_examples} with a real, human-confirmed
              outcome to evaluate against. The rest are honestly {dataset.data.total_examples === 0 ? "DATA NOT AVAILABLE" : "INSUFFICIENT_DATA / OUTCOME_PENDING"} until a real
              outcome is recorded.
            </p>
          )}
        </CardContent>
      </Card>

      {/* Dataset Quality (Phase 25) */}
      <Card>
        <CardHeader>
          <CardTitle>Dataset Quality</CardTitle>
          <CardDescription>A deterministic, read-only inspection of the real evidence store — it never rewrites history, it only reports.</CardDescription>
        </CardHeader>
        <CardContent>
          {readiness.data && (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <div className="rounded-[var(--radius-control)] border border-border p-3">
                <p className="text-xs tracking-wide text-muted-foreground">Total Evidence</p>
                <p className="text-lg font-semibold text-foreground">{readiness.data.data_quality_summary.total_records}</p>
              </div>
              <div className="rounded-[var(--radius-control)] border border-border p-3">
                <p className="text-xs tracking-wide text-muted-foreground">Evaluable Records</p>
                <p className="text-lg font-semibold text-foreground">{readiness.data.evaluable_record_count}</p>
              </div>
              <div className="rounded-[var(--radius-control)] border border-border p-3">
                <p className="text-xs tracking-wide text-muted-foreground">Human Outcomes</p>
                <p className="text-lg font-semibold text-foreground">{readiness.data.outcome_source_breakdown.human}</p>
              </div>
              <div className="rounded-[var(--radius-control)] border border-border p-3">
                <p className="text-xs tracking-wide text-muted-foreground">Automatic Outcomes</p>
                <p className="text-lg font-semibold text-foreground">{readiness.data.outcome_source_breakdown.automatic}</p>
              </div>
              <div className="rounded-[var(--radius-control)] border border-border p-3">
                <p className="text-xs tracking-wide text-muted-foreground">Dataset Quality Status</p>
                <Badge variant={qualityTone(readiness.data.data_quality_status)}>{readiness.data.data_quality_status}</Badge>
              </div>
              <div className="rounded-[var(--radius-control)] border border-border p-3">
                <p className="text-xs tracking-wide text-muted-foreground">Current Training Readiness</p>
                <Badge variant="neutral">{readiness.data.training_readiness}</Badge>
              </div>
              {/* Phase 34 — outcome diversity: 100% one outcome class is
                  explicitly NOT the same as being training-ready. */}
              <div className="rounded-[var(--radius-control)] border border-border p-3">
                <p className="text-xs tracking-wide text-muted-foreground">Outcome Diversity</p>
                <Badge variant={diversityTone(readiness.data.outcome_diversity.status)}>{readiness.data.outcome_diversity.status.replace(/_/g, " ")}</Badge>
                <p className="mt-1 text-xs text-muted-foreground">
                  {readiness.data.outcome_diversity.distinct_outcome_count} distinct value(s)
                  {readiness.data.outcome_diversity.outcomes_represented.length > 0 && `: ${readiness.data.outcome_diversity.outcomes_represented.join(", ")}`}
                </p>
              </div>
              <div className="rounded-[var(--radius-control)] border border-border p-3">
                <p className="text-xs tracking-wide text-muted-foreground">Customer-Scoped Examples</p>
                <p className="text-lg font-semibold text-foreground">{readiness.data.customer_scope_breakdown.customer_scoped}</p>
                <p className="mt-1 text-xs text-muted-foreground">
                  {readiness.data.customer_scope_breakdown.generic_business_scoped} business-scoped ·{" "}
                  {readiness.data.customer_scope_breakdown.unresolved_pending_review} pending identity review (never counted as verified)
                </p>
              </div>
            </div>
          )}

          <div className="mt-3">
            <p className="text-xs font-semibold tracking-wide text-muted-foreground">Active Blockers</p>
            <ul className="mt-1 space-y-0.5">
              {readiness.data?.blockers.map((b) => (
                <li key={b} className="text-xs text-muted-foreground">
                  · {b}
                </li>
              ))}
            </ul>
          </div>

          <div className="mt-3 border-t border-border pt-3">
            <Button size="sm" variant="outline" onClick={() => quality.refetch()} disabled={quality.isFetching}>
              {quality.isFetching ? "Validating…" : "Run Full Validation"}
            </Button>
            {quality.data && quality.data.errors.length === 0 && quality.data.warnings.length === 0 && (
              <p className="mt-2 text-xs text-muted-foreground">
                No issues found — {quality.data.valid_records} of {quality.data.total_records} record(s) valid.
              </p>
            )}
            {quality.data && (quality.data.errors.length > 0 || quality.data.warnings.length > 0) && (
              <ul className="mt-2 space-y-0.5">
                {quality.data.errors.map((e, i) => (
                  <li key={`error-${i}`} className="text-xs text-danger">
                    {e}
                  </li>
                ))}
                {quality.data.warnings.map((w, i) => (
                  <li key={`warning-${i}`} className="text-xs text-warning">
                    {w}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </CardContent>
      </Card>

      {/* 6. Training Readiness */}
      <Card>
        <CardHeader>
          <CardTitle>Training Readiness</CardTitle>
        </CardHeader>
        <CardContent>
          {readiness.data && (
            <>
              <Badge variant="neutral">{readiness.data.training_readiness}</Badge>
              <p className="mt-2 text-sm text-muted-foreground">{readiness.data.training_readiness_reason}</p>
              <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-3">
                {(
                  [
                    ["Evidence Collection", readiness.data.collection_status.evidence_collection_active],
                    ["Feedback Collection", readiness.data.collection_status.feedback_collection_active],
                    ["Outcome Collection", readiness.data.collection_status.outcome_collection_active],
                  ] as const
                ).map(([label, active]) => (
                  <div key={label} className="rounded-[var(--radius-control)] border border-border p-2">
                    <p className="text-xs text-muted-foreground">{label}</p>
                    <Badge variant={active ? "success" : "neutral"}>{active ? "ACTIVE" : "INACTIVE"}</Badge>
                  </div>
                ))}
              </div>
            </>
          )}
        </CardContent>
      </Card>

      {/* Phase 35 — Training Dataset Readiness. "Not Ready" here means
          more real learning data is required — never that the system is
          broken. No Train/Activate Model button, no score, ever. */}
      <Card>
        <CardHeader>
          <CardTitle>Training Dataset Readiness</CardTitle>
          <CardDescription>
            A structured, real, auditable view of whether the learning dataset could justify training a model —
            never a Train/Activate control. &ldquo;Not Ready&rdquo; means more real data is needed, not that anything is broken.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {datasetReadiness.isLoading && <SectionSkeleton rows={3} />}
          {datasetReadiness.isError && (
            <ErrorState description="Could not load dataset readiness." onRetry={() => datasetReadiness.refetch()} />
          )}
          {datasetReadiness.data && (
            <div className="space-y-4">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {(
                  [
                    ["Total Evidence", datasetReadiness.data.total_examples],
                    ["Outcome-Labeled", datasetReadiness.data.outcome_labeled_examples],
                    ["Evaluable", datasetReadiness.data.evaluable_examples],
                    ["Success", datasetReadiness.data.success_count],
                    ["Failure", datasetReadiness.data.failure_count],
                    ["Inconclusive", datasetReadiness.data.inconclusive_count],
                    ["Observed (non-causal)", datasetReadiness.data.observed_only_count],
                    ["Unique Customers", datasetReadiness.data.customer_coverage.unique_customers],
                  ] as const
                ).map(([label, value]) => (
                  <div key={label} className="rounded-[var(--radius-control)] border border-border p-3">
                    <p className="text-xs tracking-wide text-muted-foreground">{label}</p>
                    <p className="text-lg font-semibold text-foreground">{value}</p>
                  </div>
                ))}
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <div className="rounded-[var(--radius-control)] border border-border p-3">
                  <p className="text-xs tracking-wide text-muted-foreground">Data Quality</p>
                  <Badge variant={qualityTone(datasetReadiness.data.data_quality_status)}>{datasetReadiness.data.data_quality_status}</Badge>
                </div>
                <div className="rounded-[var(--radius-control)] border border-border p-3">
                  <p className="text-xs tracking-wide text-muted-foreground">Temporal Readiness</p>
                  <Badge variant={datasetReadiness.data.temporal_coverage.temporal_split_status === "TEMPORAL_SPLIT_READY" ? "success" : "neutral"}>
                    {datasetReadiness.data.temporal_coverage.temporal_split_status.replace(/_/g, " ")}
                  </Badge>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {datasetReadiness.data.temporal_coverage.overall.earliest ?? "No date"} →{" "}
                    {datasetReadiness.data.temporal_coverage.overall.latest ?? "No date"}
                  </p>
                </div>
                <div className="rounded-[var(--radius-control)] border border-border p-3">
                  <p className="text-xs tracking-wide text-muted-foreground">Point-in-Time / Leakage</p>
                  <Badge variant={datasetReadiness.data.leakage_risk === "NO_LEAKAGE_DETECTED" ? "success" : "neutral"}>
                    {datasetReadiness.data.leakage_risk.replace(/_/g, " ")}
                  </Badge>
                </div>
                <div className="rounded-[var(--radius-control)] border border-border p-3">
                  <p className="text-xs tracking-wide text-muted-foreground">Threshold Status</p>
                  <Badge variant="neutral">{datasetReadiness.data.threshold_status.replace(/_/g, " ")}</Badge>
                </div>
              </div>

              <div>
                <p className="text-xs font-semibold tracking-wide text-muted-foreground">Category Coverage</p>
                <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                  {Object.entries(datasetReadiness.data.category_coverage.by_category).map(([category, stats]) => (
                    <div key={category} className="rounded-[var(--radius-control)] border border-border p-2">
                      <p className="text-xs font-medium text-foreground">{category}</p>
                      <p className="text-xs text-muted-foreground">
                        {stats.evidence_count} evidence · {stats.evaluable_count} evaluable · {stats.success} success / {stats.failure} failure /{" "}
                        {stats.inconclusive} inconclusive
                      </p>
                    </div>
                  ))}
                </div>
                {datasetReadiness.data.category_coverage.category_separation_required && (
                  <p className="mt-2 text-xs text-warning">
                    Multiple categories have evaluable examples — these are fundamentally different tasks and must never be pooled into one
                    shared model input.
                  </p>
                )}
              </div>

              <div>
                <p className="text-xs font-semibold tracking-wide text-muted-foreground">Current Blockers</p>
                <ul className="mt-1 space-y-0.5">
                  {datasetReadiness.data.blockers.map((b) => (
                    <li key={b} className="text-xs text-muted-foreground">
                      · {b}
                    </li>
                  ))}
                </ul>
              </div>

              <p className="border-t border-border pt-3 text-xs italic text-muted-foreground">
                Dataset version {datasetReadiness.data.dataset_fingerprint.dataset_version} — reproducible from the same underlying data.
              </p>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Phase 26, Part 7 — Scheduler / Collection Health */}
      <Card>
        <CardHeader>
          <CardTitle>Scheduler &amp; Collection Health</CardTitle>
          <CardDescription>Real status from the running server process — never a fabricated health check.</CardDescription>
        </CardHeader>
        <CardContent>
          {collectionHealth.isLoading && <SectionSkeleton rows={2} />}
          {collectionHealth.isError && (
            <ErrorState description="Could not load scheduler health." onRetry={() => collectionHealth.refetch()} />
          )}
          {collectionHealth.data && (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="rounded-[var(--radius-control)] border border-border p-3">
                <p className="text-xs tracking-wide text-muted-foreground">Daily Snapshot Job</p>
                <p className="mt-1 text-sm text-foreground">
                  Last run: {collectionHealth.data.snapshotScheduler.status.lastRun ?? "Never run yet"}
                </p>
                <p className="text-sm text-foreground">
                  Last result: {collectionHealth.data.snapshotScheduler.status.lastResult ?? "DATA NOT AVAILABLE"}
                </p>
              </div>
              <div className="rounded-[var(--radius-control)] border border-border p-3">
                <p className="text-xs tracking-wide text-muted-foreground">Learning Evidence Capture</p>
                <p className="mt-1 text-sm text-foreground">
                  Last run: {collectionHealth.data.learningCapture.status.lastRun ?? "Never run yet"}
                </p>
                <p className="text-sm text-foreground">
                  Last result: {collectionHealth.data.learningCapture.status.lastResult ?? "DATA NOT AVAILABLE"}
                </p>
                <Badge variant={collectionHealth.data.learningCapture.status.captureActive ? "success" : "neutral"}>
                  {collectionHealth.data.learningCapture.status.captureActive ? "ACTIVE" : "INACTIVE"}
                </Badge>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export default function LearningIntelligencePage() {
  return (
    <RequireRole allow={["md"]}>
      <LearningIntelligenceContent />
    </RequireRole>
  );
}
