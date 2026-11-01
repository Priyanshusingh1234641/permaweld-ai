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
  // Visual review pass — a page that renders its own greeting block
  // (DeskPageHeader or /dashboard's own header) already shows a title-
  // equivalent and its own AI search + alerts bell; TopBar's matching
  // title/subtitle/search/bell would just be a second, duplicate copy of
  // the same chrome. True on exactly those redesigned pages; every other
  // route (no greeting block of its own) keeps TopBar's full chrome, same
  // as before this pass — this never removes the only copy, only the
  // duplicate one.
  pageHeaderMinimal: boolean;
  setPageHeader: (title: string, subtitle?: string, minimal?: boolean) => void;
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
  pageHeaderMinimal: false,
  setPageHeader: (title, subtitle, minimal = false) => set({ pageTitle: title, pageSubtitle: subtitle, pageHeaderMinimal: minimal }),
}));
