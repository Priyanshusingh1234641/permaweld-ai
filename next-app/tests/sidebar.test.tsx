import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { Sidebar } from "@/components/layout/sidebar";
import { useAuthStore } from "@/stores/auth-store";

// Phase 15, Part 10 — confirms the sidebar actually wires up the new
// role-based nav filtering (getVisibleNavGroups), not just that the
// underlying function is correct in isolation (already covered by
// nav-config.test.ts). Does not re-test every role/route combination.

vi.mock("next/navigation", () => ({
  usePathname: () => "/dashboard",
  useRouter: () => ({ push: vi.fn() }),
}));

beforeEach(() => {
  useAuthStore.setState({ accessToken: null, user: null });
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Sidebar — role-based visibility", () => {
  it("shows md-only items (Dashboard, Admin) for the md role", () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    renderWithQueryClient(<Sidebar />);
    expect(screen.getByText("Dashboard")).toBeInTheDocument();
    expect(screen.getByText("Users")).toBeInTheDocument();
  });

  it("hides md-only items for desk1, while still showing desk1's own real pages", () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "desk1", name: "Desk1" });
    renderWithQueryClient(<Sidebar />);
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
    renderWithQueryClient(<Sidebar />);
    expect(screen.getByText("Alert Center")).toBeInTheDocument();
    expect(screen.getByText("Alert History")).toBeInTheDocument();
  });

  it("renders nothing in the nav when unauthenticated (no user)", () => {
    renderWithQueryClient(<Sidebar />);
    expect(screen.queryByText("Dashboard")).not.toBeInTheDocument();
    expect(screen.queryByText("Sales")).not.toBeInTheDocument();
  });
});
