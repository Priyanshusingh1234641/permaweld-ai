import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, fireEvent, act } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { Sidebar } from "@/components/layout/sidebar";
import { useAuthStore } from "@/stores/auth-store";
import { useUiStore } from "@/stores/ui-store";
import { TooltipProvider } from "@/components/ui/tooltip";

// Phase 15, Part 10 — confirms the sidebar actually wires up the new
// role-based nav filtering (getVisibleNavGroups), not just that the
// underlying function is correct in isolation (already covered by
// nav-config.test.ts). Does not re-test every role/route combination.

vi.mock("next/navigation", () => ({
  usePathname: () => "/dashboard",
  useRouter: () => ({ push: vi.fn() }),
}));

// MASTER TASK v2, Part A.2 — the sidebar collapses to the icon rail by
// default now (previously expanded), so EVERY render exercises the
// Tooltip-wrapped icon-only path (nav items, Collapse, Sign out) — not
// just the tablet-specific one this file used to special-case. A real
// TooltipProvider ancestor (same as the real app root, app/providers.tsx)
// is needed for all of them now.
function renderSidebar() {
  return renderWithQueryClient(
    <TooltipProvider>
      <Sidebar />
    </TooltipProvider>
  );
}

beforeEach(() => {
  useAuthStore.setState({ accessToken: null, user: null });
  // MASTER TASK v2, Part A.2 — sidebarCollapsed now persists via
  // zustand's persist middleware; reset the in-memory store state (not
  // real localStorage, jsdom's own per-file instance) to the real default
  // before each test so no test's toggle leaks into the next.
  useUiStore.setState({ sidebarCollapsed: true });
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Sidebar — role-based visibility", () => {
  // MASTER TASK v2, Part A.2 — these tests check WHICH items render for a
  // role, not collapse behavior (covered separately below) — expanded so
  // labels are plain text in the DOM, same simple queries this file
  // already used before the default changed.
  beforeEach(() => {
    useUiStore.setState({ sidebarCollapsed: false });
  });

  it("shows md-only items (Dashboard, Admin) for the md role", () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    renderSidebar();
    expect(screen.getByText("Dashboard")).toBeInTheDocument();
    expect(screen.getByText("Users")).toBeInTheDocument();
  });

  it("hides md-only items for desk1, while still showing desk1's own real pages", () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "desk1", name: "Desk1" });
    renderSidebar();
    expect(screen.queryByText("Dashboard")).not.toBeInTheDocument();
    // Not "Command Center" the text — that string also appears as the
    // sidebar's own header subtitle ("Permaweld AI / Command Center"),
    // unrelated to the nav item — check the actual nav link instead.
    expect(screen.queryByRole("link", { name: /Command Center/ })).not.toBeInTheDocument();
    expect(screen.queryByText("Users")).not.toBeInTheDocument();
    expect(screen.getByText("Sales")).toBeInTheDocument();
    expect(screen.getByText("Sales Intelligence")).toBeInTheDocument();
  });

  it("shows Alert Center and Alert History for every desk role", () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "desk4", name: "Desk4" });
    renderSidebar();
    expect(screen.getByText("Alert Center")).toBeInTheDocument();
    expect(screen.getByText("Alert History")).toBeInTheDocument();
  });

  it("renders nothing in the nav when unauthenticated (no user)", () => {
    renderSidebar();
    expect(screen.queryByText("Dashboard")).not.toBeInTheDocument();
    expect(screen.queryByText("Sales")).not.toBeInTheDocument();
  });
});

// Master task Part 3 — mobile drawer (<768px) and tablet icon rail
// (768-1023px). window.matchMedia is mocked per-test to report true for
// exactly the one query under test (mirroring the real
// hooks/use-media-query.ts query strings), everything else false — the
// SAME global vitest.setup.ts matchMedia polyfill (always matches:false)
// is only a safe default for tests that don't care about a specific
// breakpoint; these tests need a real, query-aware fake.
function mockMatchMedia(matchingQuery: string | null) {
  window.matchMedia = vi.fn().mockImplementation((query: string) => ({
    matches: query === matchingQuery,
    media: query,
    onchange: null,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    addListener: vi.fn(),
    removeListener: vi.fn(),
    dispatchEvent: vi.fn(),
  }));
}

const MOBILE_QUERY = "(max-width: 767px)";
const TABLET_QUERY = "(min-width: 768px) and (max-width: 1023px)";

describe("Sidebar — responsive drawer (mobile) and icon rail (tablet)", () => {
  beforeEach(() => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
  });

  afterEach(() => {
    useUiStore.setState({ mobileSidebarOpen: false });
  });

  it("tablet (768-1023px) always shows the icon rail — no labels, no visible Collapse toggle — regardless of the desktop collapse preference", () => {
    mockMatchMedia(TABLET_QUERY);
    renderSidebar();
    // Labels are not rendered at all on the icon rail (not merely hidden
    // via CSS) — same pattern the existing collapsed-desktop branch uses.
    expect(screen.queryByText("Dashboard")).not.toBeInTheDocument();
    // The Collapse toggle is CSS-hidden (`hidden lg:flex`) below 1024px
    // rather than removed from the DOM — not meaningfully assertable in
    // jsdom (no real layout/visibility engine); its class list is the
    // honest check here.
    expect(screen.getByText("Collapse").closest("button")).toHaveClass("hidden", "lg:flex");
    // The real nav items are still reachable (by their icon's tooltip),
    // never actually removed from the page.
    expect(screen.getAllByRole("link").length).toBeGreaterThan(0);
  });

  it("mobile (<768px) starts closed (hidden from assistive tech) and labels are present once open", () => {
    mockMatchMedia(MOBILE_QUERY);
    const { container } = renderSidebar();
    const dialog = container.querySelector('[role="dialog"]');
    expect(dialog).toHaveAttribute("aria-hidden", "true");

    act(() => useUiStore.getState().setMobileSidebarOpen(true));
    expect(dialog).toHaveAttribute("aria-hidden", "false");
    expect(screen.getByText("Dashboard")).toBeInTheDocument();
  });

  it("mobile: Escape closes the open drawer", () => {
    mockMatchMedia(MOBILE_QUERY);
    renderSidebar();
    act(() => useUiStore.getState().setMobileSidebarOpen(true));
    expect(useUiStore.getState().mobileSidebarOpen).toBe(true);

    fireEvent.keyDown(document, { key: "Escape" });
    expect(useUiStore.getState().mobileSidebarOpen).toBe(false);
  });

  it("mobile: clicking the backdrop closes the open drawer", () => {
    mockMatchMedia(MOBILE_QUERY);
    const { container } = renderSidebar();
    act(() => useUiStore.getState().setMobileSidebarOpen(true));

    const backdrop = container.querySelector('.fixed.inset-0[aria-hidden="true"]');
    expect(backdrop).toBeTruthy();
    fireEvent.click(backdrop!);
    expect(useUiStore.getState().mobileSidebarOpen).toBe(false);
  });

  it("mobile: clicking a real nav link closes the drawer (desktop/tablet behavior is unaffected by this handler)", () => {
    mockMatchMedia(MOBILE_QUERY);
    renderSidebar();
    act(() => useUiStore.getState().setMobileSidebarOpen(true));

    fireEvent.click(screen.getByText("Sales"));
    expect(useUiStore.getState().mobileSidebarOpen).toBe(false);
  });

  it("desktop (neither mobile nor tablet query matches) collapses to the icon rail by default, and the manual toggle still expands it", () => {
    mockMatchMedia(null);
    renderSidebar();
    // MASTER TASK v2, Part A.2 — collapsed by default now: nav labels are
    // not in the DOM at all yet (same "removed, not merely hidden"
    // treatment the tablet icon rail already used), only reachable via
    // each item's own tooltip. The toggle's own label stays in the DOM
    // (sr-only) even while collapsed.
    expect(screen.queryByText("Dashboard")).not.toBeInTheDocument();
    act(() => fireEvent.click(screen.getByText("Collapse").closest("button")!));
    expect(screen.getByText("Dashboard")).toBeInTheDocument();
  });
});
