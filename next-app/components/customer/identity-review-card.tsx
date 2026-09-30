"use client";
import * as React from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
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
import { formatDateTime } from "@/lib/utils/format";
import { describeError } from "@/lib/utils/error";
import { useResolveIdentityReview } from "@/hooks/use-customer-identity-review";
import { useCustomer360 } from "@/hooks/use-customer-360";
import { CandidateSummary } from "./candidate-summary";
import type { PendingIdentityReview } from "@/types/customer-identity-review";

// Phase 30 — Customer Identity Review. Every action here maps 1:1 to the
// existing agent_core.customer_identity.review.resolve_review() contract:
// this component only decides WHICH decision/target to send, never how a
// resolution is carried out (canonical id generation, alias attachment,
// etc. all stay backend-side).
type PendingAction =
  | { kind: "verify"; targetId: string; targetLabel: "Candidate A" | "Candidate B" | "the matched customer" }
  | { kind: "reject" };

function useCandidateName(canonicalCustomerId: string | null | undefined) {
  const { data } = useCustomer360(canonicalCustomerId);
  return data?.identity?.display_name ?? canonicalCustomerId ?? "";
}

export function IdentityReviewCard({ review }: { review: PendingIdentityReview }) {
  const isConflict = Boolean(review.conflicting_canonical_id);
  const [pending, setPending] = React.useState<PendingAction | null>(null);
  const [note, setNote] = React.useState("");
  const [error, setError] = React.useState<string | null>(null);
  const resolve = useResolveIdentityReview();

  const candidateAName = useCandidateName(review.matched_canonical_id);
  const candidateBName = useCandidateName(review.conflicting_canonical_id);

  async function handleConfirm() {
    if (!pending) return;
    setError(null);
    try {
      if (pending.kind === "verify") {
        await resolve.mutateAsync({
          reviewId: review.review_id,
          body: {
            decision: "VERIFIED",
            note: note || undefined,
            // Only pass an explicit target for the CONFLICT case — an
            // ordinary single-candidate review keeps the backend's own
            // default (matched_canonical_id), exactly as before this phase.
            target_canonical_customer_id: isConflict ? pending.targetId : undefined,
          },
        });
      } else {
        await resolve.mutateAsync({
          reviewId: review.review_id,
          body: { decision: "REJECTED", note: note || undefined },
        });
      }
      setPending(null);
      setNote("");
    } catch (err) {
      setError(describeError(err).description);
    }
  }

  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between space-y-0">
        <div>
          <CardTitle className="text-base">{review.candidate_display_name}</CardTitle>
          <p className="mt-1 text-xs text-muted-foreground">
            Source: {review.source_system} · Submitted: {formatDateTime(review.created_at)}
          </p>
        </div>
        <Badge variant={isConflict ? "warning" : "info"}>{isConflict ? "CONFLICT" : "MATCH_REVIEW_REQUIRED"}</Badge>
      </CardHeader>
      <CardContent className="space-y-4">
        <p className="text-xs text-muted-foreground">
          Normalized name: <span className="font-mono">{review.candidate_normalized_name}</span>
          {review.similarity_score != null && <> · Similarity: {(review.similarity_score * 100).toFixed(0)}%</>}
        </p>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {review.matched_canonical_id && <CandidateSummary canonicalCustomerId={review.matched_canonical_id} label="Candidate A" />}
          {review.conflicting_canonical_id && <CandidateSummary canonicalCustomerId={review.conflicting_canonical_id} label="Candidate B" />}
        </div>

        <div className="flex flex-wrap gap-2">
          {isConflict ? (
            <>
              <Button
                variant="default"
                onClick={() => {
                  setError(null);
                  setPending({ kind: "verify", targetId: review.matched_canonical_id as string, targetLabel: "Candidate A" });
                }}
              >
                Select Candidate A
              </Button>
              <Button
                variant="default"
                onClick={() => {
                  setError(null);
                  setPending({ kind: "verify", targetId: review.conflicting_canonical_id as string, targetLabel: "Candidate B" });
                }}
              >
                Select Candidate B
              </Button>
            </>
          ) : (
            <Button
              variant="default"
              onClick={() => {
                setError(null);
                setPending({ kind: "verify", targetId: review.matched_canonical_id as string, targetLabel: "the matched customer" });
              }}
            >
              Confirm match
            </Button>
          )}
          <Button
            variant="destructive"
            onClick={() => {
              setError(null);
              setPending({ kind: "reject" });
            }}
          >
            Reject / create separate customer
          </Button>
        </div>
      </CardContent>

      <Dialog open={pending !== null} onOpenChange={(open) => !open && setPending(null)}>
        <DialogContent>
          {pending && (
            <>
              <DialogHeader>
                <DialogTitle>{pending.kind === "reject" ? "Create a separate customer?" : "Confirm identity match?"}</DialogTitle>
                <DialogDescription>
                  {pending.kind === "reject" ? (
                    <>
                      This will create a NEW, separate canonical customer for &quot;{review.candidate_display_name}&quot;. It will NOT
                      be linked to any existing canonical customer. This decision is permanent and auditable.
                    </>
                  ) : isConflict ? (
                    <>
                      You selected {pending.targetLabel} ({pending.targetLabel === "Candidate A" ? candidateAName : candidateBName}).{" "}
                      {pending.targetLabel === "Candidate A" ? "Candidate B" : "Candidate A"} (
                      {pending.targetLabel === "Candidate A" ? candidateBName : candidateAName}) will NOT be linked. This decision is
                      permanent and auditable.
                    </>
                  ) : (
                    <>
                      You are assigning &quot;{review.candidate_display_name}&quot; to: {candidateAName}. This decision is permanent
                      and auditable.
                    </>
                  )}
                </DialogDescription>
              </DialogHeader>

              <div className="space-y-1.5">
                <Label htmlFor={`review-note-${review.review_id}`}>Note (optional)</Label>
                <Input id={`review-note-${review.review_id}`} value={note} onChange={(e) => setNote(e.target.value)} />
              </div>

              {error && <p className="mt-2 text-sm text-danger">{error}</p>}

              <DialogFooter>
                <DialogClose asChild>
                  <Button variant="outline">Cancel</Button>
                </DialogClose>
                <Button variant={pending.kind === "reject" ? "destructive" : "default"} onClick={handleConfirm} disabled={resolve.isPending}>
                  {resolve.isPending ? "Working…" : "Confirm"}
                </Button>
              </DialogFooter>
            </>
          )}
        </DialogContent>
      </Dialog>
    </Card>
  );
}
