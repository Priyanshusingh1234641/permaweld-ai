import { apiGet, apiPost } from "./client";

// Phase 66 — AI Memory & Continuous Learning Foundation. Every call here
// is self-scoped to the CURRENT authenticated user server-side (Express
// forwards req.user!.username, never a client-supplied value) — there is
// no parameter on any of these functions for "whose" data to read/change,
// because it is always the caller's own.

export interface ConsentRecord {
  username: string;
  text_memory_enabled: boolean;
  voice_history_enabled: boolean;
  retention_days: number;
  updated_at: string | null;
}

export function getConsent() {
  return apiGet<ConsentRecord>("/api/memory/consent");
}

export function setConsent(update: { text_memory_enabled?: boolean; voice_history_enabled?: boolean; retention_days?: number }) {
  return apiPost<ConsentRecord>("/api/memory/consent", update);
}

export interface MemoryEntry {
  entry_id: string;
  conversation_id: string;
  channel: "text" | "voice";
  turn_role: "user" | "assistant";
  content: string;
  created_at: string;
}

export function listConversationMemory(limit = 20) {
  return apiGet<{ entries: MemoryEntry[]; total_stored: number }>(`/api/memory/conversation?limit=${limit}`);
}

export function deleteConversation(conversationId: string) {
  return apiPost<{ deleted_count: number }>("/api/memory/conversation/delete", { conversation_id: conversationId });
}

export function deleteAllConversationMemory() {
  return apiPost<{ deleted_count: number }>("/api/memory/conversation/delete-all", {});
}

export interface PreferenceRecord {
  username: string;
  key: string;
  value: string;
  source: "user_confirmed" | "ai_inferred";
  updated_at: string;
}

export const PREFERENCE_KEYS = [
  { key: "response_language", label: "Preferred response language" },
  { key: "detail_level", label: "Preferred level of detail" },
  { key: "communication_tone", label: "Professional communication tone" },
  { key: "email_writing_example", label: "Approved email-writing example" },
  { key: "business_workflow_preference", label: "Business workflow preference" },
] as const;

export function listPreferences() {
  return apiGet<{ confirmed: PreferenceRecord[]; inferred: PreferenceRecord[] }>("/api/memory/preferences");
}

export function setPreference(key: string, value: string) {
  return apiPost<PreferenceRecord>("/api/memory/preferences", { key, value });
}

export function deletePreference(key: string) {
  return apiPost<{ deleted: boolean }>("/api/memory/preferences/delete", { key });
}

export function deleteAllPreferences() {
  return apiPost<{ deleted_count: number }>("/api/memory/preferences/delete-all", {});
}
