// Part 18 — Zustand ONLY for lightweight UI/client state. Nothing here is
// server data (that's TanStack Query's job, see lib/api/*). Sidebar
// collapse and the command palette's open flag are exactly the kind of
// state the spec calls out as appropriate for Zustand.
import { create } from "zustand";

interface UiState {
  sidebarCollapsed: boolean;
  toggleSidebar: () => void;
  commandOpen: boolean;
  setCommandOpen: (open: boolean) => void;
  pageTitle: string;
  pageSubtitle: string | undefined;
  setPageHeader: (title: string, subtitle?: string) => void;
}

export const useUiStore = create<UiState>((set) => ({
  sidebarCollapsed: false,
  toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
  commandOpen: false,
  setCommandOpen: (open) => set({ commandOpen: open }),
  pageTitle: "",
  pageSubtitle: undefined,
  setPageHeader: (title, subtitle) => set({ pageTitle: title, pageSubtitle: subtitle }),
}));
