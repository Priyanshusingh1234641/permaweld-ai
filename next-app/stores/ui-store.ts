// Part 18 — Zustand ONLY for lightweight UI/client state. Nothing here is
// server data (that's TanStack Query's job, see lib/api/*). Sidebar
// collapse and the command palette's open flag are exactly the kind of
// state the spec calls out as appropriate for Zustand.
import { create } from "zustand";

interface UiState {
  sidebarCollapsed: boolean;
  toggleSidebar: () => void;
  // Master task Part 3 — separate from `sidebarCollapsed` (the desktop
  // icon-rail toggle): this is whether the mobile drawer is currently
  // slid open. Two independent concerns on purpose — a user's desktop
  // collapse preference should never leak into whether the mobile drawer
  // happens to be open, and vice versa.
  mobileSidebarOpen: boolean;
  setMobileSidebarOpen: (open: boolean) => void;
  commandOpen: boolean;
  setCommandOpen: (open: boolean) => void;
  pageTitle: string;
  pageSubtitle: string | undefined;
  setPageHeader: (title: string, subtitle?: string) => void;
}

export const useUiStore = create<UiState>((set) => ({
  sidebarCollapsed: false,
  toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
  mobileSidebarOpen: false,
  setMobileSidebarOpen: (open) => set({ mobileSidebarOpen: open }),
  commandOpen: false,
  setCommandOpen: (open) => set({ commandOpen: open }),
  pageTitle: "",
  pageSubtitle: undefined,
  setPageHeader: (title, subtitle) => set({ pageTitle: title, pageSubtitle: subtitle }),
}));
