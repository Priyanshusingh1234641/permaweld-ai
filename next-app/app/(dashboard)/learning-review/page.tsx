"use client";
import * as React from "react";
import { ClipboardCheck, Database, Cpu, MessageSquare } from "lucide-react";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { SectionSkeleton, ErrorState, EmptyState } from "@/components/shared/state-views";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge, ProposalStatusBadge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter, DialogClose } from "@/components/ui/dialog";
import { ProposalActions } from "@/components/learning/proposal-actions";
import { ProposalSourceView } from "@/components/learning/proposal-source-view";
import { useCreateDatasetSnapshotMutation, useDatasetSnapshots, useExampleProposals, useModelVersions } from "@/hooks/use-learning-review";
import { useAiFeedbackList } from "@/hooks/use-ai-feedback";
import type { ProposalStatus } from "@/lib/api/learning-review";
import { formatDateTime } from "@/lib/utils/format";
import { describeError } from "@/lib/utils/error";

// Phase 67 — the previously-deferred Phase 66 Part 5 frontend (see
// PHASE66_COMPLETION_REPORT.md §6 and §9.5). All data here comes from the
// existing, already-tested Phase 66 backend (fastapi_service/routers/
// memory.py) — no new review/approval logic lives in this file, only
// presentation and the explicit human confirmation dialogs every
// destructive/consequential action here requires (components/learning/
// proposal-actions.tsx). MD-only at the page level, matching every one of
// these endpoints' own backend gate — but that gate, not this page, is
// what actually enforces it (see components/shared/auth-guard.tsx).

const PROPOSAL_TABS: { value: ProposalStatus | "all"; label: string }[] = [
  { value: "all", label: "All" },
  { value: "PENDING", label: "Pending" },
  { value: "APPROVED", label: "Approved" },
  { value: "REJECTED", label: "Rejected" },
];

function ProposalsSection() {
  const [tab, setTab] = React.useState<ProposalStatus | "all">("PENDING");
  const { data, isLoading, isError, refetch } = useExampleProposals(tab === "all" ? undefined : tab);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Training Example Proposals</CardTitle>
        <CardDescription>
          Any team member may propose one of their own saved conversations or feedback entries as a candidate training
          example. Nothing here changes the AI&apos;s behaviour — a proposal is only a request for MD review.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <Tabs value={tab} onValueChange={(v) => setTab(v as ProposalStatus | "all")}>
          <TabsList>
            {PROPOSAL_TABS.map((t) => (
              <TabsTrigger key={t.value} value={t.value}>
                {t.label}
              </TabsTrigger>
            ))}
          </TabsList>
          <TabsContent value={tab}>
            {isLoading && <SectionSkeleton rows={3} />}
            {isError && <ErrorState description="Could not load training example proposals." onRetry={() => refetch()} />}
            {data && data.proposals.length === 0 && (
              <EmptyState
                icon={ClipboardCheck}
                title="Nothing to review"
                description="Proposals appear here when a user proposes one of their own saved conversations or AI-feedback entries as a candidate training example."
              />
            )}
            {data && data.proposals.length > 0 && (
              <ul className="divide-y divide-border rounded-[var(--radius-card)] border border-border bg-surface">
                {data.proposals.map((p) => (
                  <li key={p.proposal_id} className="space-y-2 px-4 py-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant={p.source === "conversation_memory" ? "info" : "neutral"}>{p.source.replace("_", " ")}</Badge>
                      <ProposalStatusBadge status={p.status} />
                      <span className="text-xs text-muted-foreground">
                        Proposed by {p.proposed_by} · {formatDateTime(p.proposed_at)}
                      </span>
                    </div>
                    {p.reviewed_by && (
                      <p className="text-xs text-muted-foreground">
                        Reviewed by {p.reviewed_by} · {p.reviewed_at && formatDateTime(p.reviewed_at)}
                        {p.review_note && <> — &quot;{p.review_note}&quot;</>}
                      </p>
                    )}
                    <ProposalSourceView proposalId={p.proposal_id} />
                    <ProposalActions proposalId={p.proposal_id} status={p.status} />
                  </li>
                ))}
              </ul>
            )}
          </TabsContent>
        </Tabs>
      </CardContent>
    </Card>
  );
}

function DatasetSnapshotsSection() {
  const { data, isLoading, isError, refetch } = useDatasetSnapshots();
  const createSnapshot = useCreateDatasetSnapshotMutation();
  const [dialogOpen, setDialogOpen] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  async function handleCreate() {
    setError(null);
    try {
      await createSnapshot.mutateAsync();
      setDialogOpen(false);
    } catch (err) {
      setError(describeError(err).description);
    }
  }

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between space-y-0">
        <div>
          <CardTitle>Dataset Snapshots</CardTitle>
          <CardDescription>
            A named, versioned, read-only freeze of currently-approved training example proposals. Creating a snapshot
            does not train or activate any model — it only records which approved examples existed at that moment.
          </CardDescription>
        </div>
        <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
          <Button size="sm" onClick={() => { setError(null); setDialogOpen(true); }}>
            <Database className="size-3.5" />
            Create snapshot
          </Button>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Create a new dataset snapshot?</DialogTitle>
              <DialogDescription>
                Freezes the current list of approved training example proposals into a new, permanent, versioned
                snapshot record. This does not start training or change the AI&apos;s behaviour in any way, and an
                earlier snapshot is never modified or replaced.
              </DialogDescription>
            </DialogHeader>
            {error && <p className="mt-2 text-sm text-danger">{error}</p>}
            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline">Cancel</Button>
              </DialogClose>
              <Button onClick={handleCreate} disabled={createSnapshot.isPending}>
                {createSnapshot.isPending ? "Creating…" : "Confirm create"}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </CardHeader>
      <CardContent>
        {isLoading ? (
          <SectionSkeleton rows={2} />
        ) : isError || !data ? (
          <ErrorState description="Could not load dataset snapshots." onRetry={() => refetch()} />
        ) : data.snapshots.length === 0 ? (
          <EmptyState icon={Database} title="No snapshots yet" description="Create one once you have approved training example proposals you want to freeze into a named dataset version." />
        ) : (
          <ul className="divide-y divide-border rounded-[var(--radius-card)] border border-border bg-surface">
            {data.snapshots.map((s) => (
              <li key={s.dataset_id} className="px-4 py-3 text-sm">
                <p className="font-medium text-foreground">{s.dataset_id}</p>
                <p className="text-xs text-muted-foreground">
                  {formatDateTime(s.generated_at)} · {s.example_count} example{s.example_count === 1 ? "" : "s"} · schema v{s.schema_version}
                </p>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

function ModelVersionsSection() {
  const { data, isLoading, isError, refetch } = useModelVersions();

  return (
    <Card>
      <CardHeader>
        <CardTitle>Model Versions</CardTitle>
        <CardDescription>
          Read-only. No model has ever been trained in this application — this view exists for whenever real training
          infrastructure is built and a version is registered. Activation (promoting a version to active) is a
          separate, explicit, MD-only step with no automatic promotion, and is not available from this screen.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {isLoading ? (
          <SectionSkeleton rows={2} />
        ) : isError || !data ? (
          <ErrorState description="Could not load model versions." onRetry={() => refetch()} />
        ) : data.versions.length === 0 ? (
          <EmptyState icon={Cpu} title="No model versions registered" description="Nothing has ever been trained in this application yet — shown honestly as empty, not a placeholder." />
        ) : (
          <ul className="divide-y divide-border rounded-[var(--radius-card)] border border-border bg-surface">
            {data.versions.map((v) => (
              <li key={v.version_id} className="space-y-1 px-4 py-3 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium text-foreground">{v.version_id}</span>
                  {v.promoted ? <Badge variant="success">ACTIVE</Badge> : <Badge variant="neutral">NOT ACTIVE</Badge>}
                  <span className="text-xs text-muted-foreground">{formatDateTime(v.created_at)}</span>
                </div>
                {v.evaluations.length === 0 ? (
                  <p className="text-xs italic text-muted-foreground">No evaluation results recorded yet.</p>
                ) : (
                  <ul className="space-y-0.5 text-xs text-muted-foreground">
                    {v.evaluations.map((e, i) => (
                      <li key={i}>
                        {e.metric_name}: {e.metric_value ?? "—"}
                        {e.baseline_metric_value !== null && <> (baseline {e.baseline_metric_value})</>}
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

// MASTER TASK v3, Item 9 (2026-11-10) — the 👍/👎 widget on JARVIS
// answers (the chat panel, shared by Command Center and Command Deck)
// stores its feedback via the existing endpoint; this is the simple,
// MD-only list of what was recorded, so a reviewer can actually read
// it. Same read-only, no-new-logic convention as the three sections
// above — every field here is shown exactly as the backend returns it.
function FeedbackReviewSection() {
  const { data, isLoading, isError, refetch } = useAiFeedbackList(50);

  return (
    <Card>
      <CardHeader>
        <CardTitle>JARVIS Answer Feedback</CardTitle>
        <CardDescription>
          The most recent 👍/👎 ratings on JARVIS answers, newest first. Nothing here changes JARVIS&apos;s behaviour —
          this is a read-only record of what people rated.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {isLoading && <SectionSkeleton rows={3} />}
        {isError && <ErrorState description="Could not load feedback." onRetry={() => refetch()} />}
        {data && data.feedback.length === 0 && (
          <EmptyState
            icon={MessageSquare}
            title="No feedback yet"
            description="Feedback appears here once someone rates a JARVIS answer with the thumbs up or down buttons."
          />
        )}
        {data && data.feedback.length > 0 && (
          <ul className="divide-y divide-border rounded-[var(--radius-card)] border border-border bg-surface">
            {data.feedback.map((f) => (
              <li key={f.feedback_id} className="space-y-1.5 px-4 py-3 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant={f.accepted ? "success" : "danger"}>{f.accepted ? "Helpful" : "Not helpful"}</Badge>
                  <span className="text-xs text-muted-foreground">
                    {f.username} ({f.role}) · {formatDateTime(f.created_at)}
                    {f.data_as_of && ` · data as of ${f.data_as_of}`}
                  </span>
                </div>
                <p className="font-medium text-foreground">{f.question}</p>
                {f.answer && <p className="text-muted-foreground">{f.answer}</p>}
                {f.explanation && <p className="italic text-muted-foreground">Comment: &quot;{f.explanation}&quot;</p>}
                {f.tools_used.length > 0 && (
                  <div className="flex flex-wrap gap-1">
                    {f.tools_used.map((t) => (
                      <Badge key={t} variant="neutral">
                        {t}
                      </Badge>
                    ))}
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

function LearningReviewContent() {
  usePageHeader("Learning Data Review", "Review proposed training examples, inspect dataset snapshots, and view model versions");
  return (
    // UI-match pass (app-wide rollout, batch 8) — same `.ai-workspace`
    // token scope as the other named pages. Purely a token-cascade
    // change; every proposal-review action, snapshot-creation dialog,
    // and the MD-only RBAC gate below are untouched.
    <div className="ai-workspace space-y-6">
      <ProposalsSection />
      <FeedbackReviewSection />
      <DatasetSnapshotsSection />
      <ModelVersionsSection />
    </div>
  );
}

export default function LearningReviewPage() {
  return (
    <RequireRole allow={["md"]}>
      <LearningReviewContent />
    </RequireRole>
  );
}
