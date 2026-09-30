"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  captureRecommendationEvidence,
  getCollectionHealth,
  getDatasetQuality,
  getDatasetReadiness,
  getLearningDataset,
  getLearningEvidence,
  getLearningOperations,
  getTrainingReadiness,
  markRecommendationViewed,
  recordRecommendationFeedback,
  recordRecommendationOutcome,
  runObservationSweep,
} from "@/lib/api/learning";
import type { ManualOutcomeStatus } from "@/types/learning";

// Phase 23 — Continuous Learning Foundation.
export function useLearningEvidence() {
  return useQuery({ queryKey: ["learning-evidence"], queryFn: getLearningEvidence, staleTime: 60_000 });
}

export function useTrainingReadiness() {
  return useQuery({ queryKey: ["learning-readiness"], queryFn: getTrainingReadiness, staleTime: 60_000 });
}

export function useLearningDataset() {
  return useQuery({ queryKey: ["learning-dataset"], queryFn: getLearningDataset, staleTime: 60_000 });
}

// Phase 25 — Dataset Quality Validator, on-demand (not auto-run on every
// page load — it's a real inspection, invoked explicitly).
export function useDatasetQuality(enabled = true) {
  return useQuery({ queryKey: ["learning-dataset-quality"], queryFn: getDatasetQuality, staleTime: 60_000, enabled });
}

// Phase 26 — bundled accumulation/pending-feedback/lifecycle view.
export function useLearningOperations() {
  return useQuery({ queryKey: ["learning-operations"], queryFn: getLearningOperations, staleTime: 60_000 });
}

// Phase 35 — structured training-readiness report.
export function useDatasetReadiness() {
  return useQuery({ queryKey: ["learning-dataset-readiness"], queryFn: getDatasetReadiness, staleTime: 60_000 });
}

// Phase 26, Part 7 — scheduler/collection health (Express-process-local).
export function useCollectionHealth() {
  return useQuery({ queryKey: ["learning-collection-health"], queryFn: getCollectionHealth, staleTime: 60_000 });
}

export function useCaptureRecommendationEvidence() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: captureRecommendationEvidence,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["learning-evidence"] });
      queryClient.invalidateQueries({ queryKey: ["learning-readiness"] });
      queryClient.invalidateQueries({ queryKey: ["learning-operations"] });
      queryClient.invalidateQueries({ queryKey: ["learning-dataset-readiness"] });
    },
  });
}

// Phase 34 — real automatic outcome observation sweep.
export function useRunObservationSweep() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: runObservationSweep,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["learning-evidence"] });
      queryClient.invalidateQueries({ queryKey: ["learning-readiness"] });
      queryClient.invalidateQueries({ queryKey: ["learning-operations"] });
      queryClient.invalidateQueries({ queryKey: ["learning-dataset-readiness"] });
    },
  });
}

export function useMarkRecommendationViewed() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (evidenceId: string) => markRecommendationViewed(evidenceId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["learning-evidence"] }),
  });
}

export function useRecordRecommendationFeedback() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ evidenceId, decision }: { evidenceId: string; decision: "ACCEPTED" | "REJECTED" }) =>
      recordRecommendationFeedback(evidenceId, decision),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["learning-evidence"] });
      queryClient.invalidateQueries({ queryKey: ["learning-readiness"] });
      queryClient.invalidateQueries({ queryKey: ["learning-operations"] });
      queryClient.invalidateQueries({ queryKey: ["learning-dataset-readiness"] });
    },
  });
}

// Phase 24 — a real MD user recording what actually happened.
export function useRecordRecommendationOutcome() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      evidenceId,
      outcome,
      explanation,
      confirmCorrection,
    }: {
      evidenceId: string;
      outcome: ManualOutcomeStatus;
      explanation: string;
      confirmCorrection?: boolean;
    }) => recordRecommendationOutcome(evidenceId, outcome, explanation, confirmCorrection),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["learning-evidence"] });
      queryClient.invalidateQueries({ queryKey: ["learning-readiness"] });
      queryClient.invalidateQueries({ queryKey: ["learning-dataset"] });
      queryClient.invalidateQueries({ queryKey: ["learning-operations"] });
      queryClient.invalidateQueries({ queryKey: ["learning-dataset-readiness"] });
    },
  });
}
