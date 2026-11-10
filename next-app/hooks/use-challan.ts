"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { approveChallanDraft, extractChallan, getChallanDraft, getChallanDrafts, rejectChallanDraft } from "@/lib/api/challan";
import type { ChallanDraftStatus, ChallanStockDispatchEntry } from "@/types/challan";

// MASTER TASK v4, Phase 3 — Challan Vision OCR.

export function useChallanDrafts(status?: ChallanDraftStatus) {
  return useQuery({ queryKey: ["challan-drafts", status ?? "all"], queryFn: () => getChallanDrafts(status), staleTime: 15_000 });
}

export function useChallanDraft(draftId: string | undefined) {
  return useQuery({
    queryKey: ["challan-draft", draftId],
    queryFn: () => getChallanDraft(draftId as string),
    enabled: Boolean(draftId),
  });
}

export function useExtractChallanMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: extractChallan,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["challan-drafts"] }),
  });
}

export function useApproveChallanDraftMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ draftId, entries }: { draftId: string; entries: ChallanStockDispatchEntry[] }) => approveChallanDraft(draftId, entries),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["challan-drafts"] });
      queryClient.invalidateQueries({ queryKey: ["stock"] });
    },
  });
}

export function useRejectChallanDraftMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: rejectChallanDraft,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["challan-drafts"] }),
  });
}
