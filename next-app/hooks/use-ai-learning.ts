"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  getAiDatasetExport,
  getAiDatasetReadiness,
  getAiInteractionOutcome,
  getAiQualitySummary,
  recordAiInteractionOutcome,
} from "@/lib/api/ai-learning";
import type { ManualOutcomeStatus } from "@/types/ai-learning";

// Phase 54 — hooks for the Phase 51 AI-interaction outcome-capture UI.
// Kept in a dedicated file (never merged into hooks/use-learning.ts,
// which is the separate Recommendation Evidence system) so the two
// domains stay as distinguishable in the frontend as they already are in
// agent_core (Section 6: "Keep operational AI feedback distinct from
// actual business outcomes... Reuse the existing feedback interface
// rather than adding duplicate feedback buttons").

export function useAiQualitySummary() {
  return useQuery({ queryKey: ["ai-quality-summary"], queryFn: getAiQualitySummary, staleTime: 60_000 });
}

export function useAiDatasetReadiness() {
  return useQuery({ queryKey: ["ai-dataset-readiness"], queryFn: getAiDatasetReadiness, staleTime: 60_000 });
}

export function useAiDatasetExport() {
  return useQuery({ queryKey: ["ai-dataset-export"], queryFn: getAiDatasetExport, staleTime: 30_000 });
}

// Only fetched when a detail/record dialog is actually open for this
// feedback_id (enabled) — avoids firing a request per row on page load.
export function useAiInteractionOutcome(feedbackId: string | null, enabled: boolean) {
  return useQuery({
    queryKey: ["ai-interaction-outcome", feedbackId],
    queryFn: () => getAiInteractionOutcome(feedbackId as string),
    enabled: enabled && Boolean(feedbackId),
  });
}

export function useRecordAiInteractionOutcome() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ feedbackId, outcomeStatus, note }: { feedbackId: string; outcomeStatus: ManualOutcomeStatus; note: string }) =>
      recordAiInteractionOutcome(feedbackId, outcomeStatus, note),
    onSuccess: (record) => {
      // Refresh the worklist, readiness, and quality summary — all three
      // are trusted-backend-computed and must reflect the new outcome
      // immediately (Section 7: "Refresh readiness information after
      // valid outcome submissions").
      queryClient.invalidateQueries({ queryKey: ["ai-dataset-export"] });
      queryClient.invalidateQueries({ queryKey: ["ai-dataset-readiness"] });
      queryClient.invalidateQueries({ queryKey: ["ai-quality-summary"] });
      queryClient.invalidateQueries({ queryKey: ["ai-interaction-outcome", record.feedback_id] });
    },
  });
}
