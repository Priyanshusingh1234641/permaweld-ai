import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { BusinessAiChatPanel } from "@/components/dashboard/business-ai-chat-panel";
import * as aiChatApi from "@/lib/api/ai-chat";
import type { AiChatResult } from "@/types/ai-chat";

// Phase 90 — Screen-Aware JARVIS, Step 5 scenarios 1-3. A dedicated file
// (rather than extending business-ai-chat-panel.test.tsx) because these
// tests need usePathname() to return a DIFFERENT value per test — a
// mutable mock via vi.hoisted(), never the fixed-per-file mocks the other
// voice/chat test files use.

const pathnameState = vi.hoisted(() => ({ current: "/dashboard" as string | null }));
vi.mock("next/navigation", () => ({
  usePathname: () => pathnameState.current,
}));

function makeResult(overrides: Partial<AiChatResult> = {}): AiChatResult {
  return {
    answer: "Here is the answer.",
    status: "ok",
    tool_calls: [],
    model: "claude-sonnet-5",
    input_tokens: 10,
    output_tokens: 5,
    duration_ms: 100,
    request_id: "req-90-1",
    ui_actions: [],
    active_context: null,
    speech_text: null,
    ...overrides,
  };
}

afterEach(() => {
  vi.restoreAllMocks();
  pathnameState.current = "/dashboard";
});

describe("Phase 90 Step 5 scenario 1 — the current route reaches the existing assistant request", () => {
  it("sends the normalized current route alongside the question", async () => {
    pathnameState.current = "/outstanding";
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());

    renderWithQueryClient(<BusinessAiChatPanel />);
    await user.type(screen.getByPlaceholderText(/Steer Engineering/), "What is this page?");
    await user.click(screen.getByRole("button", { name: /ask/i }));

    expect(aiChatApi.askBusinessAi).toHaveBeenCalledWith("What is this page?", "text", [], expect.any(String), "/outstanding");
  });
});

describe("Phase 90 Step 5 scenario 2 — missing/unrecognized route context preserves existing behavior", () => {
  it("omits screen context entirely when the current route is not a recognized page", async () => {
    pathnameState.current = "/some-unknown-future-page";
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());

    renderWithQueryClient(<BusinessAiChatPanel />);
    await user.type(screen.getByPlaceholderText(/Steer Engineering/), "hello");
    await user.click(screen.getByRole("button", { name: /ask/i }));

    expect(aiChatApi.askBusinessAi).toHaveBeenCalledWith("hello", "text", [], expect.any(String), undefined);
  });

  it("omits screen context entirely when usePathname() itself returns null", async () => {
    pathnameState.current = null;
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());

    renderWithQueryClient(<BusinessAiChatPanel />);
    await user.type(screen.getByPlaceholderText(/Steer Engineering/), "hello");
    await user.click(screen.getByRole("button", { name: /ask/i }));

    expect(aiChatApi.askBusinessAi).toHaveBeenCalledWith("hello", "text", [], expect.any(String), undefined);
  });
});

describe("Phase 90 Step 5 scenario 3 — route changes update screen context correctly between turns", () => {
  it("a later question, asked after the user navigated, sends the NEW route, not the old one", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());

    pathnameState.current = "/outstanding";
    renderWithQueryClient(<BusinessAiChatPanel />);
    await user.type(screen.getByPlaceholderText(/Steer Engineering/), "first question");
    await user.click(screen.getByRole("button", { name: /ask/i }));
    await screen.findByText("first question");
    expect(aiChatApi.askBusinessAi).toHaveBeenNthCalledWith(1, "first question", "text", [], expect.any(String), "/outstanding");

    // Simulate navigation to a different real page before the next turn —
    // BusinessAiChatPanel re-reads usePathname() on every render, so the
    // next submit() must reflect this, not the stale first value.
    pathnameState.current = "/sales";
    await user.type(screen.getByPlaceholderText(/Steer Engineering/), "second question");
    await user.click(screen.getByRole("button", { name: /ask/i }));
    await screen.findByText("second question");
    expect(aiChatApi.askBusinessAi).toHaveBeenNthCalledWith(2, "second question", "text", expect.any(Array), expect.any(String), "/sales");
  });
});
