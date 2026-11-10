"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { approveRfqDraft, createRfqDraft, getRfqDraft, getRfqDrafts, rejectRfqDraft } from "@/lib/api/rfq";
import type { RfqDraftRecord } from "@/types/rfq";

export function useRfqDrafts(status?: RfqDraftRecord["status"]) {
  return useQuery({ queryKey: ["rfq-drafts", status ?? "all"], queryFn: () => getRfqDrafts(status), staleTime: 15_000 });
}

export function useRfqDraft(draftId: string | undefined) {
  return useQuery({
    queryKey: ["rfq-draft", draftId],
    queryFn: () => getRfqDraft(draftId as string),
    enabled: Boolean(draftId),
  });
}

export function useCreateRfqDraftMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createRfqDraft,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["rfq-drafts"] }),
  });
}

export function useApproveRfqDraftMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ draftId, payload }: { draftId: string; payload: Parameters<typeof approveRfqDraft>[1] }) =>
      approveRfqDraft(draftId, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["rfq-drafts"] });
      queryClient.invalidateQueries({ queryKey: ["quotation-history"] });
    },
  });
}

export function useRejectRfqDraftMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: rejectRfqDraft,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["rfq-drafts"] }),
  });
}
