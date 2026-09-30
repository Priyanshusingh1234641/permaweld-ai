import { apiGet, apiPost } from "./client";
import type {
  CollectionHealth,
  DatasetQualityResult,
  DatasetReadinessReport,
  LearningDataset,
  LearningEvidenceList,
  LearningEvidenceRecord,
  LearningOperations,
  ManualOutcomeStatus,
  ObservationSweepResult,
  TrainingReadiness,
} from "@/types/learning";

// Phase 23 — Continuous Learning Foundation. md-only
// (server/src/routes/learning.routes.ts — matches INTELLIGENCE_ROLES,
// the same gate the Recommendation Feed itself already uses).
export function captureRecommendationEvidence() {
  return apiPost<{ recommendations_observed: number; total_recommendation_evidence: number }>(
    "/api/learning/evidence/capture-recommendations"
  );
}

// Phase 34 — real automatic outcome observation. Never SUCCESS/FAILURE,
// only ever the neutral OBSERVED status (or NO_RELIABLE_OUTCOME_SOURCE).
export function runObservationSweep() {
  return apiPost<ObservationSweepResult>("/api/learning/observations/sweep");
}

// Phase 35 — structured training-readiness report. Never invents a
// training threshold — see agent_core.learning.dataset_readiness.
export function getDatasetReadiness() {
  return apiGet<DatasetReadinessReport>("/api/learning/dataset-readiness");
}

export function getLearningEvidence() {
  return apiGet<LearningEvidenceList>("/api/learning/evidence");
}

export function markRecommendationViewed(evidenceId: string) {
  return apiPost<LearningEvidenceRecord>(`/api/learning/recommendations/${evidenceId}/view`);
}

export function recordRecommendationFeedback(evidenceId: string, decision: "ACCEPTED" | "REJECTED") {
  return apiPost<LearningEvidenceRecord>(`/api/learning/recommendations/${evidenceId}/feedback`, { decision });
}

export function getTrainingReadiness() {
  return apiGet<TrainingReadiness>("/api/learning/readiness");
}

// Phase 24 — a real MD user recording what actually happened. Never
// automatic; never inferred from ACCEPTED/REJECTED. Phase 36A: a real,
// non-blank explanation is now required by the backend; confirmCorrection
// must be explicitly true to overwrite an existing terminal human outcome
// (otherwise the backend returns 409 — see ApiError.status/body).
export function recordRecommendationOutcome(evidenceId: string, outcome: ManualOutcomeStatus, explanation: string, confirmCorrection = false) {
  return apiPost<LearningEvidenceRecord>(`/api/learning/recommendations/${evidenceId}/outcome`, {
    outcome,
    explanation,
    confirm_correction: confirmCorrection,
  });
}

export function getLearningDataset() {
  return apiGet<LearningDataset>("/api/learning/dataset");
}

// Phase 25 — Dataset Quality Validator (read-only, never modifies data).
export function getDatasetQuality() {
  return apiGet<DatasetQualityResult>("/api/learning/validate");
}

// Phase 26 — bundled accumulation/pending-feedback/lifecycle view.
export function getLearningOperations() {
  return apiGet<LearningOperations>("/api/learning/operations");
}

// Phase 26, Part 7 — Express-process-local scheduler/collection health.
export function getCollectionHealth() {
  return apiGet<CollectionHealth>("/api/learning/collection-health");
}
