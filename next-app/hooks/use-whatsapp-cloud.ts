"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  approveWhatsAppOutboundDraft,
  getWhatsAppCloudStatus,
  getWhatsAppInboundMessages,
  getWhatsAppOutboundDrafts,
  queueWhatsAppOutboundDraft,
  rejectWhatsAppOutboundDraft,
} from "@/lib/api/whatsapp-cloud";
import type { WhatsAppOutboundDraftStatus } from "@/types/whatsapp-cloud";

// MASTER TASK v4, Phase 6 — WhatsApp Cloud API.

export function useWhatsAppCloudStatus() {
  return useQuery({ queryKey: ["whatsapp-cloud-status"], queryFn: getWhatsAppCloudStatus, staleTime: 30_000 });
}

export function useWhatsAppInboundMessages() {
  return useQuery({ queryKey: ["whatsapp-inbound-messages"], queryFn: getWhatsAppInboundMessages, staleTime: 15_000 });
}

export function useWhatsAppOutboundDrafts(status?: WhatsAppOutboundDraftStatus) {
  return useQuery({
    queryKey: ["whatsapp-outbound-drafts", status ?? "all"],
    queryFn: () => getWhatsAppOutboundDrafts(status),
    staleTime: 15_000,
  });
}

export function useQueueWhatsAppOutboundDraftMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ templateName, toNumber, params }: { templateName: string; toNumber: string; params: Record<string, string> }) =>
      queueWhatsAppOutboundDraft(templateName, toNumber, params),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["whatsapp-outbound-drafts"] }),
  });
}

export function useApproveWhatsAppOutboundDraftMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: approveWhatsAppOutboundDraft,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["whatsapp-outbound-drafts"] }),
  });
}

export function useRejectWhatsAppOutboundDraftMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: rejectWhatsAppOutboundDraft,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["whatsapp-outbound-drafts"] }),
  });
}
