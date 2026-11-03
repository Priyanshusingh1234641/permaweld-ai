// Part 18 — Zustand ONLY for lightweight UI/client state. Nothing here is
// server data (that's TanStack Query's job, see lib/api/*). Sidebar
// collapse and the command palette's open flag are exactly the kind of
// state the spec calls out as appropriate for Zustand.
import { create } from "zustand";
import { persist } from "zustand/middleware";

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
  // MASTER TASK v2, Part A.3 — renamed from the visual-review pass's
  // `pageHeaderMinimal`. TopBar (components/layout/topbar.tsx) now renders
  // ONE unified header row on every route (title/subtitle left, AI search
  // + bell + avatar right — the reference's own single `.top` row), so the
  // old "minimal = hide search/bell too" meaning is gone. `greeting: true`
  // instead tells TopBar to show a real "{greeting}, {firstName}" +
  // role line (computed from the authenticated user, same as the old
  // DeskPageHeader/dashboard's own inline header did) instead of the
  // plain `title`/`subtitle` strings — used by the 5 "home" pages
  // (/dashboard + the 4 desk pages); every other route keeps the plain
  // title/subtitle it already had.
  pageHeaderGreeting: boolean;
  setPageHeader: (title: string, subtitle?: string, greeting?: boolean) => void;
}

export const useUiStore = create<UiState>()(
  persist(
    (set) => ({
      // MASTER TASK v2, Part A.2 — icon rail by default on desktop for
      // every role (persisted below), matching the reference's own
      // always-68px rail. Tablet/mobile behavior (sidebar.tsx's
      // effectiveCollapsed) is unaffected — this is only the desktop
      // manual-toggle default.
      sidebarCollapsed: true,
      toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
      mobileSidebarOpen: false,
      setMobileSidebarOpen: (open) => set({ mobileSidebarOpen: open }),
      commandOpen: false,
      setCommandOpen: (open) => set({ commandOpen: open }),
      pageTitle: "",
      pageSubtitle: undefined,
      pageHeaderGreeting: false,
      setPageHeader: (title, subtitle, greeting = false) => set({ pageTitle: title, pageSubtitle: subtitle, pageHeaderGreeting: greeting }),
    }),
    {
      // Visual-review fix — versioned ("-v2") because the old key's
      // already-persisted `sidebarCollapsed: false` (from before Part A.2
      // changed the default to collapsed) would otherwise keep winning
      // over the new default forever. A new key means every existing user
      // starts collapsed once more; their toggle from then on is respected
      // and persists under this key normally.
      name: "permaweld-ui-store-v2",
      // MASTER TASK v2, Part A.2 — "remember the user's choice": only the
      // desktop collapse preference persists. Every other field here is
      // transient per-session/per-page UI state that must never survive a
      // reload (a stale `pageTitle` from the last page visited before
      // closing the tab would flash wrong, and commandOpen/mobileSidebarOpen
      // persisting as `true` would re-open a dialog/drawer on load).
      partialize: (state) => ({ sidebarCollapsed: state.sidebarCollapsed }),
    }
  )
);
