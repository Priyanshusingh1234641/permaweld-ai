// Smart Features Phase 6 — voice-specific ephemeral UI state, kept in its
// own small Zustand store rather than added to stores/ui-store.ts: that
// store is generic cross-cutting UI (sidebar, command palette, page
// header) used by many unrelated components, and voice is a cohesive,
// self-contained feature — giving it its own store avoids growing the
// generic one with voice-only fields, while still following the exact
// same "Zustand for lightweight client state" convention that store
// itself documents. History is session-only (in-memory, lost on reload)
// — no backend storage, per the explicit "no unnecessary backend
// storage" instruction.
import { create } from "zustand";
import type { VoiceHistoryEntry } from "@/types/voice";

const MAX_HISTORY = 20;

interface VoiceState {
  assistantOpen: boolean;
  setAssistantOpen: (open: boolean) => void;
  history: VoiceHistoryEntry[];
  addHistoryEntry: (entry: VoiceHistoryEntry) => void;
  clearHistory: () => void;
}

export const useVoiceStore = create<VoiceState>((set) => ({
  assistantOpen: false,
  setAssistantOpen: (open) => set({ assistantOpen: open }),
  history: [],
  addHistoryEntry: (entry) => set((s) => ({ history: [entry, ...s.history].slice(0, MAX_HISTORY) })),
  clearHistory: () => set({ history: [] }),
}));
