import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import AiMemoryPage from "@/app/(dashboard)/ai-memory/page";
import * as memoryApi from "@/lib/api/memory";
import * as learningReviewApi from "@/lib/api/learning-review";
import type { ConsentRecord, MemoryEntry } from "@/lib/api/memory";

// Phase 66 page, previously untested — gap found and filled by Phase 67
// (which also added the "propose as training example" action this file
// now covers). Confirms: every role sees this page (not md-only), honest
// empty states, delete-all requires an explicit confirm dialog, and the
// propose action requires its own separate explicit confirm before firing.

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

function makeConsent(overrides: Partial<ConsentRecord> = {}): ConsentRecord {
  return {
    username: "priya",
    text_memory_enabled: true,
    voice_history_enabled: false,
    retention_days: 90,
    updated_at: "2026-10-05T09:00:00Z",
    ...overrides,
  };
}

beforeEach(() => {
  useAuthStore.setState({ accessToken: "t", user: { username: "priya", role: "desk1", name: "Priya" } });
  vi.spyOn(memoryApi, "getConsent").mockResolvedValue(makeConsent());
  vi.spyOn(memoryApi, "listConversationMemory").mockResolvedValue({ entries: [], total_stored: 0 });
  vi.spyOn(memoryApi, "listPreferences").mockResolvedValue({ confirmed: [], inferred: [] });
});

afterEach(() => {
  vi.restoreAllMocks();
  useAuthStore.setState({ accessToken: null, user: null });
});

describe("AI Memory & Privacy page", () => {
  it("is visible to every real role, not md-only", async () => {
    for (const role of ["md", "desk1", "desk2", "desk3", "desk4"] as const) {
      useAuthStore.setState({ accessToken: "t", user: { username: `${role}.user`, role, name: role } });
      const { unmount } = renderWithQueryClient(<AiMemoryPage />);
      expect(await screen.findByText("Memory & History Consent")).toBeInTheDocument();
      unmount();
    }
  });

  it("shows honest empty states for memory and preferences when nothing exists", async () => {
    renderWithQueryClient(<AiMemoryPage />);
    expect(await screen.findByText("No saved memory yet")).toBeInTheDocument();
    expect(screen.getAllByText("None yet.").length).toBe(2);
  });

  it("toggling consent fires the real mutation, no optimistic flip without it", async () => {
    const setConsentSpy = vi.spyOn(memoryApi, "setConsent").mockResolvedValue(makeConsent({ voice_history_enabled: true }));
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<AiMemoryPage />);

    await screen.findByText("Remember my voice conversations");
    const switches = screen.getAllByRole("switch");
    await user.click(switches[1]); // text memory is index 0, voice is index 1
    await waitFor(() => expect(setConsentSpy).toHaveBeenCalled());
    // mutationFn also receives react-query's internal context as a 2nd
    // arg — assert only on the real payload, not that opaque object.
    expect(setConsentSpy.mock.calls[0][0]).toEqual({ voice_history_enabled: true });
  });

  it("delete all memory requires an explicit confirm dialog before firing", async () => {
    vi.spyOn(memoryApi, "listConversationMemory").mockResolvedValue({
      entries: [{ entry_id: "mem_1", conversation_id: "c1", channel: "text", turn_role: "user", content: "hello", created_at: "2026-10-05T09:00:00Z" }],
      total_stored: 1,
    });
    const deleteSpy = vi.spyOn(memoryApi, "deleteAllConversationMemory").mockResolvedValue({ deleted_count: 1 });
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<AiMemoryPage />);

    await user.click(await screen.findByRole("button", { name: /delete all my memory/i }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(deleteSpy).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: /confirm delete/i }));
    await waitFor(() => expect(deleteSpy).toHaveBeenCalled());
  });

  it("Phase 67: each saved entry offers Propose as training example, requiring its own confirm dialog", async () => {
    const entry: MemoryEntry = { entry_id: "mem_1", conversation_id: "c1", channel: "text", turn_role: "user", content: "what is my outstanding", created_at: "2026-10-05T09:00:00Z" };
    vi.spyOn(memoryApi, "listConversationMemory").mockResolvedValue({ entries: [entry], total_stored: 1 });
    const proposeSpy = vi.spyOn(learningReviewApi, "proposeExample").mockResolvedValue({
      proposal_id: "prop_1",
      source: "conversation_memory",
      source_record_id: "mem_1",
      proposed_by: "priya",
      proposed_at: "2026-10-05T09:01:00Z",
      status: "PENDING",
      reviewed_by: null,
      reviewed_at: null,
      review_note: null,
    });
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<AiMemoryPage />);

    const proposeButton = await screen.findByRole("button", { name: /propose as training example/i });
    await user.click(proposeButton);
    expect(proposeSpy).not.toHaveBeenCalled(); // dialog first, never automatic
    expect(screen.getByRole("dialog")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /confirm propose/i }));
    await waitFor(() => expect(proposeSpy).toHaveBeenCalledWith("conversation_memory", "mem_1"));
    expect(await screen.findByText("Proposed for review")).toBeInTheDocument();
  });

  it("the propose dialog clearly distinguishes saved memory from an approved training dataset", async () => {
    const entry: MemoryEntry = { entry_id: "mem_1", conversation_id: "c1", channel: "text", turn_role: "user", content: "hi", created_at: "2026-10-05T09:00:00Z" };
    vi.spyOn(memoryApi, "listConversationMemory").mockResolvedValue({ entries: [entry], total_stored: 1 });
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<AiMemoryPage />);

    await user.click(await screen.findByRole("button", { name: /propose as training example/i }));
    expect(screen.getByText(/stays saved conversation memory/i)).toBeInTheDocument();
    expect(screen.getByText(/MD explicitly approves/i)).toBeInTheDocument();
  });
});
