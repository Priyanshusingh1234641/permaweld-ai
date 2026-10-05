"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  approveExampleProposal,
  createDatasetSnapshot,
  deleteExampleProposal,
  getExampleProposalSource,
  listDatasetSnapshots,
  listExampleProposals,
  listModelVersions,
  proposeExample,
  rejectExampleProposal,
  type ProposalSource,
  type ProposalStatus,
} from "@/lib/api/learning-review";

// Phase 67 — mirrors hooks/use-approvals.ts's own convention exactly:
// every mutation invalidates and refetches real backend state afterward,
// never an optimistic update for an MD review decision.

export function useExampleProposals(status?: ProposalStatus) {
  return useQuery({ queryKey: ["example-proposals", status ?? "all"], queryFn: () => listExampleProposals(status) });
}

// Fetched lazily, on demand (never eagerly for a whole list at once) —
// Phase 2A's own "do not expose unnecessary private conversation content"
// instruction: a reviewer sees source text only for the one proposal they
// chose to open.
export function useExampleProposalSource(proposalId: string, enabled: boolean) {
  return useQuery({
    queryKey: ["example-proposal-source", proposalId],
    queryFn: () => getExampleProposalSource(proposalId),
    enabled,
  });
}

export function useProposeExampleMutation() {
  return useMutation({
    mutationFn: ({ source, sourceRecordId }: { source: ProposalSource; sourceRecordId: string }) => proposeExample(source, sourceRecordId),
  });
}

export function useExampleProposalActions() {
  const qc = useQueryClient();
  const invalidate = () => qc.invalidateQueries({ queryKey: ["example-proposals"] });

  const approve = useMutation({
    mutationFn: ({ proposalId, note }: { proposalId: string; note?: string }) => approveExampleProposal(proposalId, note),
    onSuccess: invalidate,
  });
  const reject = useMutation({
    mutationFn: ({ proposalId, note }: { proposalId: string; note?: string }) => rejectExampleProposal(proposalId, note),
    onSuccess: invalidate,
  });
  const remove = useMutation({
    mutationFn: (proposalId: string) => deleteExampleProposal(proposalId),
    onSuccess: invalidate,
  });

  return { approve, reject, remove };
}

export function useDatasetSnapshots() {
  return useQuery({ queryKey: ["dataset-snapshots"], queryFn: listDatasetSnapshots });
}

export function useCreateDatasetSnapshotMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: createDatasetSnapshot,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["dataset-snapshots"] }),
  });
}

export function useModelVersions() {
  return useQuery({ queryKey: ["model-versions"], queryFn: listModelVersions });
}
