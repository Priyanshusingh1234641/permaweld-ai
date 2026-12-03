import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import UnavailablePage from "@/app/unavailable/page";
import { useAuthStore } from "@/stores/auth-store";

// Urgent fix, 2026-12-03, requirement 4: remove "use the legacy
// application" and replace with "This page isn't available for your
// login. Please contact Priyanshu." Both incidents that led here (Mani
// blocked from saving an invoice, Lijo's sidebar link landing here) were
// real bugs, not "go use the old app" situations, so the copy must not
// imply there is a working fallback elsewhere.

vi.mock("next/navigation", () => ({ useRouter: () => ({ replace: vi.fn(), push: vi.fn() }) }));

afterEach(() => {
  vi.restoreAllMocks();
  useAuthStore.getState().clearSession();
});

describe("UnavailablePage copy", () => {
  it("never mentions the legacy application", () => {
    useAuthStore.getState().setSession("t", { username: "lijo", role: "desk1", name: "Lijo" });
    renderWithQueryClient(<UnavailablePage />);
    expect(screen.queryByText(/legacy/i)).not.toBeInTheDocument();
  });

  it("says the page isn't available for the login, and to contact Priyanshu", () => {
    useAuthStore.getState().setSession("t", { username: "lijo", role: "desk1", name: "Lijo" });
    renderWithQueryClient(<UnavailablePage />);
    expect(screen.getByText(/This page isn.t available for your login \(desk1\)\. Please contact Priyanshu\./)).toBeInTheDocument();
  });

  it("still works with no user signed in", () => {
    renderWithQueryClient(<UnavailablePage />);
    expect(screen.getByText(/This page isn.t available for your login\. Please contact Priyanshu\./)).toBeInTheDocument();
  });
});
