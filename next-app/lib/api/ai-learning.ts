// Phase 54 — thin client for the Phase 51 AI-interaction outcome/
// evaluation/dataset-readiness API. No new backend endpoints were added
// for this phase (server/src/routes/aiChat.routes.ts already exposes all
// of these, md-only) — this file only wires the existing routes into the
// frontend for the first time (Phase 51 Section 5's own disclosed
// limitation: "A dedicated outcome-capture UI screen was not built").
import { apiGet, apiPost, ApiError } from "./client";
import type { AiDatasetExport, AiDatasetReadiness, AiInteractionOutcome, AiQualitySummary, ManualOutcomeStatus } from "@/types/ai-learning";

export function getAiQualitySummary() {
  return apiGet<AiQualitySummary>("/api/ai/quality/summary");
}

export function getAiDatasetReadiness() {
  return apiGet<AiDatasetReadiness>("/api/ai/dataset/readiness");
}

// The minimum-metadata dataset view doubles as the outcome-capture
// worklist: an example with has_manual_outcome === false is exactly an
// "interaction requiring an outcome" (Phase 54 Section 2). No separate
// "list feedback" endpoint exists or is added — this is the one that
// already carries the right (privacy-safe, no-raw-text) shape.
export function getAiDatasetExport() {
  return apiGet<AiDatasetExport>("/api/ai/dataset/export");
}

// A feedback_id with no recorded outcome yet is a normal, expected state
// (not an error) — the backend 404s; this resolves that to null rather
// than throwing, so callers don't have to special-case ApiError everywhere.
export async function getAiInteractionOutcome(feedbackId: string): Promise<AiInteractionOutcome | null> {
  try {
    return await apiGet<AiInteractionOutcome>(`/api/ai/outcomes/${encodeURIComponent(feedbackId)}`);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
  }
}

// The ONLY way a real business outcome for an AI chat interaction gets
// recorded (agent_core.llm.outcomes.OutcomeStore.record_manual_outcome is
// the sole write path server-side). A real, non-empty note is required
// server-side (>=5 chars) — enforced again here so the form can show an
// inline validation message before ever calling the network.
export function recordAiInteractionOutcome(feedbackId: string, outcomeStatus: ManualOutcomeStatus, note: string) {
  const trimmed = note.trim();
  if (trimmed.length < 5) {
    throw new Error("A real explanation (at least 5 characters) is required to record an outcome.");
  }
  return apiPost<AiInteractionOutcome>(`/api/ai/outcomes/${encodeURIComponent(feedbackId)}`, {
    outcome_status: outcomeStatus,
    note: trimmed,
  });
}
