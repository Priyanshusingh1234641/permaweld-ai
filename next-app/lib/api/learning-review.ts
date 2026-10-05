import { apiGet, apiPost } from "./client";

// Phase 67 — thin client for Phase 66 Part 5's example-proposal review,
// dataset-snapshot, and model-version endpoints (fastapi_service/routers/
// memory.py, proxied by server/src/routes/memory.routes.ts). Distinct
// file from lib/api/learning.ts (the unrelated Phase 23-36A evidence/
// outcome/readiness feature) and lib/api/ai-learning.ts (Phase 51's
// outcome-capture worklist) — different domain, deliberately not merged
// into either.
//
// Propose is self-service (any authenticated user, their own interaction
// only — the backend takes no "whose" argument here either, same pattern
// lib/api/memory.ts's consent/preferences functions already use). Every
// other function here is MD-only at the backend; the frontend never
// re-implements that check, only renders accordingly (see
// components/shared/auth-guard.tsx's own comment on this).

export type ProposalSource = "ai_feedback" | "conversation_memory";
export type ProposalStatus = "PENDING" | "APPROVED" | "REJECTED";

export interface ExampleProposal {
  proposal_id: string;
  source: ProposalSource;
  source_record_id: string;
  proposed_by: string;
  proposed_at: string;
  status: ProposalStatus;
  reviewed_by: string | null;
  reviewed_at: string | null;
  review_note: string | null;
}

export function proposeExample(source: ProposalSource, sourceRecordId: string) {
  return apiPost<ExampleProposal>("/api/memory/learning/example-proposals/propose", { source, source_record_id: sourceRecordId });
}

export function listExampleProposals(status?: ProposalStatus) {
  const qs = status ? `?status=${encodeURIComponent(status)}` : "";
  return apiGet<{ proposals: ExampleProposal[] }>(`/api/memory/learning/example-proposals${qs}`);
}

export interface ProposalSourceContent {
  available: boolean;
  source: ProposalSource;
  // conversation_memory shape:
  channel?: "text" | "voice";
  turn_role?: "user" | "assistant";
  content?: string;
  // ai_feedback shape:
  question?: string;
  tools_used?: string[];
  grounded_answer_status?: string;
  accepted?: boolean;
  issue_category?: string | null;
  explanation?: string | null;
  question_category?: string | null;
  created_at?: string;
}

export function getExampleProposalSource(proposalId: string) {
  return apiGet<ProposalSourceContent>(`/api/memory/learning/example-proposals/${encodeURIComponent(proposalId)}/source`);
}

export function approveExampleProposal(proposalId: string, note?: string) {
  return apiPost<ExampleProposal>(`/api/memory/learning/example-proposals/${encodeURIComponent(proposalId)}/approve`, { note });
}

export function rejectExampleProposal(proposalId: string, note?: string) {
  return apiPost<ExampleProposal>(`/api/memory/learning/example-proposals/${encodeURIComponent(proposalId)}/reject`, { note });
}

export function deleteExampleProposal(proposalId: string) {
  return apiPost<{ deleted: boolean }>(`/api/memory/learning/example-proposals/${encodeURIComponent(proposalId)}/delete`, {});
}

export interface DatasetSnapshot {
  dataset_id: string;
  generated_at: string;
  example_count: number;
  time_order_valid_example_count: number;
  schema_version: number;
  source_evidence_ids: string[];
}

export function listDatasetSnapshots() {
  return apiGet<{ snapshots: DatasetSnapshot[] }>("/api/memory/learning/dataset-snapshots");
}

export function createDatasetSnapshot() {
  return apiPost<DatasetSnapshot>("/api/memory/learning/dataset-snapshots", {});
}

export interface ModelEvaluationResult {
  model_version_id: string;
  metric_name: string;
  metric_value: number | null;
  evaluated_at: string;
  baseline_metric_value: number | null;
  extra: Record<string, unknown>;
}

export interface ModelVersion {
  version_id: string;
  trained_from_run_id: string;
  created_at: string;
  promoted: boolean;
  promoted_at: string | null;
  promoted_by: string | null;
  evaluations: ModelEvaluationResult[];
}

export function listModelVersions() {
  return apiGet<{ versions: ModelVersion[]; active: ModelVersion | null }>("/api/memory/learning/model-versions");
}
