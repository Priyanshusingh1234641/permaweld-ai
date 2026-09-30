import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { CommandBar } from "@/components/layout/command-bar";
import { useAuthStore } from "@/stores/auth-store";
import { useUiStore } from "@/stores/ui-store";

// Phase 15, Part 10 — confirms the Cmd-K command palette is now
// role-filtered too (previously matched every nav item by text alone,
// regardless of the current user's role).

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

beforeEach(() => {
  useAuthStore.setState({ accessToken: null, user: null });
  useUiStore.setState({ commandOpen: true });
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("CommandBar — role-based visibility", () => {
  it("does not surface an md-only page (Users) for a desk1 search", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "desk1", name: "Desk1" });
    renderWithQueryClient(<CommandBar />);
    const user = userEvent.setup();
    await user.type(screen.getByPlaceholderText("Search pages…"), "Users");
    expect(screen.getByText("No pages found.")).toBeInTheDocument();
  });

  it("surfaces desk1's own real page for a matching search", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "desk1", name: "Desk1" });
    renderWithQueryClient(<CommandBar />);
    const user = userEvent.setup();
    await user.type(screen.getByPlaceholderText("Search pages…"), "Sales");
    expect(screen.getByText("Sales")).toBeInTheDocument();
  });

  it("md can find the md-only Users page", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    renderWithQueryClient(<CommandBar />);
    const user = userEvent.setup();
    await user.type(screen.getByPlaceholderText("Search pages…"), "Users");
    expect(screen.getByText("Users")).toBeInTheDocument();
  });
});
