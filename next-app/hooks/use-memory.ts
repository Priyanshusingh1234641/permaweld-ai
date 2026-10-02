"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  deleteAllConversationMemory,
  deleteAllPreferences,
  deleteConversation,
  deletePreference,
  getConsent,
  listConversationMemory,
  listPreferences,
  setConsent,
  setPreference,
} from "@/lib/api/memory";

// Phase 66 — every query/mutation here reads or changes only the CURRENT
// user's own data (enforced server-side, see lib/api/memory.ts's own
// comment) — there is no username parameter anywhere in this file.

export function useConsent() {
  return useQuery({ queryKey: ["memory-consent"], queryFn: getConsent });
}

export function useSetConsentMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: setConsent,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["memory-consent"] }),
  });
}

export function useConversationMemory(limit = 20) {
  return useQuery({ queryKey: ["conversation-memory", limit], queryFn: () => listConversationMemory(limit) });
}

export function useDeleteConversationMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: deleteConversation,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["conversation-memory"] }),
  });
}

export function useDeleteAllConversationMemoryMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: deleteAllConversationMemory,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["conversation-memory"] }),
  });
}

export function usePreferences() {
  return useQuery({ queryKey: ["memory-preferences"], queryFn: listPreferences });
}

export function useSetPreferenceMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ key, value }: { key: string; value: string }) => setPreference(key, value),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["memory-preferences"] }),
  });
}

export function useDeletePreferenceMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: deletePreference,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["memory-preferences"] }),
  });
}

export function useDeleteAllPreferencesMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: deleteAllPreferences,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["memory-preferences"] }),
  });
}
