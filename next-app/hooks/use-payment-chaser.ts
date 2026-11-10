"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  approveChaserDraft,
  generateChaserDrafts,
  getChaserDraft,
  getChaserDrafts,
  getDisputeFlags,
  rejectChaserDraft,
  setDisputeFlag,
} from "@/lib/api/payment-chaser";
import type { PaymentChaserDraftStatus } from "@/types/payment-chaser";

// MASTER TASK v4, Phase 2 — Payment Chaser.

export function useChaserDrafts(status?: PaymentChaserDraftStatus) {
  return useQuery({ queryKey: ["payment-chaser-drafts", status ?? "all"], queryFn: () => getChaserDrafts(status), staleTime: 15_000 });
}

export function useChaserDraft(draftId: string | undefined) {
  return useQuery({
    queryKey: ["payment-chaser-draft", draftId],
    queryFn: () => getChaserDraft(draftId as string),
    enabled: Boolean(draftId),
  });
}

export function useGenerateChaserDraftsMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: generateChaserDrafts,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["payment-chaser-drafts"] }),
  });
}

export function useApproveChaserDraftMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ draftId, channel, language }: { draftId: string; channel: "email" | "whatsapp"; language: "en" | "hi" }) =>
      approveChaserDraft(draftId, channel, language),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["payment-chaser-drafts"] });
      queryClient.invalidateQueries({ queryKey: ["test-outbox"] });
    },
  });
}

export function useRejectChaserDraftMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: rejectChaserDraft,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["payment-chaser-drafts"] }),
  });
}

export function useDisputeFlags() {
  return useQuery({ queryKey: ["dispute-flags"], queryFn: getDisputeFlags, staleTime: 15_000 });
}

export function useSetDisputeFlagMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ clientName, flagged, reason }: { clientName: string; flagged: boolean; reason?: string }) =>
      setDisputeFlag(clientName, flagged, reason),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["dispute-flags"] });
      queryClient.invalidateQueries({ queryKey: ["payment-chaser-drafts"] });
    },
  });
}
