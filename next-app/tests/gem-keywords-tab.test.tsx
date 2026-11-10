import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import { GemKeywordsTab } from "@/components/tender/gem-keywords-tab";
import * as api from "@/lib/api/gem-extension";

// MASTER TASK v4, Phase 5 — GeM Chrome Extension.

afterEach(() => {
  vi.restoreAllMocks();
});

describe("GemKeywordsTab", () => {
  it("shows seeded keywords with needs-confirmation badges", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(api, "getGemKeywords").mockResolvedValue({
      keywords: [{ keyword: "grease", owner_confirmed: false, added_by: "system:seed", added_at: "2026-01-01T00:00:00Z" }],
    });
    renderWithQueryClient(<GemKeywordsTab />);
    expect(await screen.findByText("grease")).toBeInTheDocument();
    expect(screen.getByText("needs confirmation")).toBeInTheDocument();
  });

  it("shows confirmed badge for a confirmed keyword", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(api, "getGemKeywords").mockResolvedValue({
      keywords: [{ keyword: "grease", owner_confirmed: true, added_by: "md_user", added_at: "2026-01-01T00:00:00Z" }],
    });
    renderWithQueryClient(<GemKeywordsTab />);
    expect(await screen.findByText("confirmed")).toBeInTheDocument();
  });

  it("md can add a new keyword", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(api, "getGemKeywords").mockResolvedValue({ keywords: [] });
    const addSpy = vi.spyOn(api, "addGemKeyword").mockResolvedValue({
      keyword: "steam trap",
      owner_confirmed: false,
      added_by: "md_user",
      added_at: "2026-01-01T00:00:00Z",
    });

    renderWithQueryClient(<GemKeywordsTab />);
    const user = userEvent.setup();
    await user.type(screen.getByPlaceholderText("Add a keyword"), "steam trap");
    await user.click(screen.getByRole("button", { name: "Add" }));

    await waitFor(() => expect(addSpy).toHaveBeenCalled());
    expect(addSpy.mock.calls[0][0]).toBe("steam trap");
  });

  it("md can confirm a keyword", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(api, "getGemKeywords").mockResolvedValue({
      keywords: [{ keyword: "grease", owner_confirmed: false, added_by: "system:seed", added_at: "2026-01-01T00:00:00Z" }],
    });
    const confirmSpy = vi.spyOn(api, "confirmGemKeyword").mockResolvedValue({
      keyword: "grease",
      owner_confirmed: true,
      added_by: "system:seed",
      added_at: "2026-01-01T00:00:00Z",
    });

    renderWithQueryClient(<GemKeywordsTab />);
    const user = userEvent.setup();
    await screen.findByText("grease");

    await user.click(screen.getByText("confirm"));
    await waitFor(() => expect(confirmSpy).toHaveBeenCalledWith("grease", true));
  });

  it("md can remove a keyword", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(api, "getGemKeywords").mockResolvedValue({
      keywords: [{ keyword: "grease", owner_confirmed: false, added_by: "system:seed", added_at: "2026-01-01T00:00:00Z" }],
    });
    const removeSpy = vi.spyOn(api, "removeGemKeyword").mockResolvedValue({ status: "ok" });

    renderWithQueryClient(<GemKeywordsTab />);
    const user = userEvent.setup();
    await screen.findByText("grease");

    await user.click(screen.getByText("remove"));
    await waitFor(() => expect(removeSpy).toHaveBeenCalled());
    expect(removeSpy.mock.calls[0][0]).toBe("grease");
  });

  it("non-md cannot add, confirm, or remove keywords", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "desk2", name: "Desk2" });
    vi.spyOn(api, "getGemKeywords").mockResolvedValue({
      keywords: [{ keyword: "grease", owner_confirmed: false, added_by: "system:seed", added_at: "2026-01-01T00:00:00Z" }],
    });
    renderWithQueryClient(<GemKeywordsTab />);
    await screen.findByText("grease");
    expect(screen.queryByPlaceholderText("Add a keyword")).not.toBeInTheDocument();
    expect(screen.queryByText("confirm")).not.toBeInTheDocument();
    expect(screen.queryByText("remove")).not.toBeInTheDocument();
  });
});
