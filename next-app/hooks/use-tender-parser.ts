"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  approveTenderDraft,
  getTenderDraft,
  getTenderDrafts,
  getUpcomingTenderDeadlines,
  parseTenderPdf,
  rejectTenderDraft,
} from "@/lib/api/tender-parser";
import type { TenderDraftStatus } from "@/types/tender-parser";
import type { TenderRecord } from "@/types/tender";

// MASTER TASK v4, Phase 4 — Tender Parser.

export function useTenderDrafts(status?: TenderDraftStatus) {
  return useQuery({ queryKey: ["tender-drafts", status ?? "all"], queryFn: () => getTenderDrafts(status), staleTime: 15_000 });
}

export function useTenderDraft(draftId: string | undefined) {
  return useQuery({
    queryKey: ["tender-draft", draftId],
    queryFn: () => getTenderDraft(draftId as string),
    enabled: Boolean(draftId),
  });
}

export function useParseTenderPdfMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: parseTenderPdf,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["tender-drafts"] }),
  });
}

export function useApproveTenderDraftMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ draftId, entry }: { draftId: string; entry: Partial<TenderRecord> & { offer_no: string; client_name: string } }) =>
      approveTenderDraft(draftId, entry),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["tender-drafts"] });
      queryClient.invalidateQueries({ queryKey: ["tender"] });
      queryClient.invalidateQueries({ queryKey: ["upcoming-tender-deadlines"] });
    },
  });
}

export function useRejectTenderDraftMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: rejectTenderDraft,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["tender-drafts"] }),
  });
}

export function useUpcomingTenderDeadlines() {
  return useQuery({ queryKey: ["upcoming-tender-deadlines"], queryFn: getUpcomingTenderDeadlines, staleTime: 60_000 });
}
