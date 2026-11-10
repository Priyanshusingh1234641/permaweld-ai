import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import LearningReviewPage from "@/app/(dashboard)/learning-review/page";
import * as learningReviewApi from "@/lib/api/learning-review";
import type { ExampleProposal, ModelVersion } from "@/lib/api/learning-review";
import * as aiChatApi from "@/lib/api/ai-chat";
import type { AiFeedbackListItem } from "@/lib/api/ai-chat";

// Phase 67 — the previously-deferred Phase 66 Part 5 frontend. Confirms:
// md-only gate, honest empty states, never a fabricated "trained"/"active"
// claim, approve/reject/delete only after an explicit confirm dialog, and
// that a source preview is fetched lazily (never eagerly for every row).

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

function makeProposal(overrides: Partial<ExampleProposal> = {}): ExampleProposal {
  return {
    proposal_id: "prop_abc123",
    source: "conversation_memory",
    source_record_id: "mem_xyz",
    proposed_by: "priya",
    proposed_at: "2026-10-05T09:00:00Z",
    status: "PENDING",
    reviewed_by: null,
    reviewed_at: null,
    review_note: null,
    ...overrides,
  };
}

function makeFeedbackItem(overrides: Partial<AiFeedbackListItem> = {}): AiFeedbackListItem {
  return {
    feedback_id: "fb_abc123",
    created_at: "2026-11-10T09:00:00Z",
    username: "priya",
    role: "desk1",
    question: "What is Acme Ltd's outstanding?",
    answer: "Outstanding for Acme Ltd is Rs 5,00,000.",
    tools_used: ["get_outstanding_intelligence"],
    accepted: true,
    ...overrides,
  };
}

beforeEach(() => {
  useAuthStore.setState({ accessToken: "t", user: { username: "md.user", role: "md", name: "MD" } });
  vi.spyOn(learningReviewApi, "listExampleProposals").mockResolvedValue({ proposals: [] });
  vi.spyOn(learningReviewApi, "listDatasetSnapshots").mockResolvedValue({ snapshots: [] });
  vi.spyOn(learningReviewApi, "listModelVersions").mockResolvedValue({ versions: [], active: null });
  vi.spyOn(learningReviewApi, "getExampleProposalSource").mockResolvedValue({
    available: true,
    source: "conversation_memory",
    channel: "text",
    turn_role: "user",
    content: "what is my outstanding",
  });
  // MASTER TASK v3, Item 9 (2026-11-10) — the Feedback review section.
  vi.spyOn(aiChatApi, "getAiFeedbackList").mockResolvedValue({ feedback: [] });
});

afterEach(() => {
  vi.restoreAllMocks();
  useAuthStore.setState({ accessToken: null, user: null });
});

describe("Learning Data Review page", () => {
  it("remains md-only — a desk role sees nothing", () => {
    useAuthStore.setState({ accessToken: "t", user: { username: "desk1.user", role: "desk1", name: "Desk One" } });
    renderWithQueryClient(<LearningReviewPage />);
    expect(screen.queryByText("Training Example Proposals")).not.toBeInTheDocument();
  });

  it("shows an honest empty state for proposals, snapshots, feedback, and model versions", async () => {
    renderWithQueryClient(<LearningReviewPage />);
    expect(await screen.findByText("Nothing to review")).toBeInTheDocument();
    expect(await screen.findByText("No snapshots yet")).toBeInTheDocument();
    expect(await screen.findByText("No model versions registered")).toBeInTheDocument();
    expect(await screen.findByText("No feedback yet")).toBeInTheDocument();
  });

  describe("Feedback review section (MASTER TASK v3, Item 9)", () => {
    it("lists a real feedback entry with its question, answer, and helpful badge", async () => {
      vi.spyOn(aiChatApi, "getAiFeedbackList").mockResolvedValue({ feedback: [makeFeedbackItem()] });
      renderWithQueryClient(<LearningReviewPage />);
      expect(await screen.findByText("What is Acme Ltd's outstanding?")).toBeInTheDocument();
      expect(screen.getByText("Outstanding for Acme Ltd is Rs 5,00,000.")).toBeInTheDocument();
      expect(screen.getByText("Helpful")).toBeInTheDocument();
      expect(screen.getByText("get_outstanding_intelligence")).toBeInTheDocument();
    });

    it("shows a thumbs-down entry's comment", async () => {
      vi.spyOn(aiChatApi, "getAiFeedbackList").mockResolvedValue({
        feedback: [makeFeedbackItem({ accepted: false, explanation: "Named the wrong customer" })],
      });
      renderWithQueryClient(<LearningReviewPage />);
      expect(await screen.findByText("Not helpful")).toBeInTheDocument();
      expect(screen.getByText(/Named the wrong customer/)).toBeInTheDocument();
    });

    it("never renders raw developer text like the internal feedback_id", async () => {
      vi.spyOn(aiChatApi, "getAiFeedbackList").mockResolvedValue({ feedback: [makeFeedbackItem()] });
      renderWithQueryClient(<LearningReviewPage />);
      await screen.findByText("What is Acme Ltd's outstanding?");
      expect(screen.queryByText(/fb_abc123/)).not.toBeInTheDocument();
    });

    it("a desk role never sees the feedback review section", () => {
      useAuthStore.setState({ accessToken: "t", user: { username: "desk1.user", role: "desk1", name: "Desk One" } });
      renderWithQueryClient(<LearningReviewPage />);
      expect(screen.queryByText("JARVIS Answer Feedback")).not.toBeInTheDocument();
    });
  });

  it("defaults to the Pending tab and lists a real pending proposal", async () => {
    vi.spyOn(learningReviewApi, "listExampleProposals").mockResolvedValue({ proposals: [makeProposal()] });
    renderWithQueryClient(<LearningReviewPage />);
    expect(await screen.findByText("PENDING")).toBeInTheDocument();
    expect(screen.getByText(/Proposed by priya/)).toBeInTheDocument();
    expect(learningReviewApi.listExampleProposals).toHaveBeenCalledWith("PENDING");
  });

  it("a pending proposal offers approve, reject, and delete", async () => {
    vi.spyOn(learningReviewApi, "listExampleProposals").mockResolvedValue({ proposals: [makeProposal()] });
    renderWithQueryClient(<LearningReviewPage />);
    expect(await screen.findByRole("button", { name: "Approve" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reject" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete" })).toBeInTheDocument();
  });

  it("an approved proposal offers only delete, never re-approve/reject", async () => {
    vi.spyOn(learningReviewApi, "listExampleProposals").mockResolvedValue({
      proposals: [makeProposal({ status: "APPROVED", reviewed_by: "md.user", reviewed_at: "2026-10-05T10:00:00Z" })],
    });
    renderWithQueryClient(<LearningReviewPage />);
    await screen.findByRole("tab", { name: "Pending" });
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    await user.click(screen.getByRole("tab", { name: "All" }));
    expect(await screen.findByRole("button", { name: "Delete" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Reject" })).not.toBeInTheDocument();
  });

  it("clicking Approve opens a confirm dialog and never fires optimistically", async () => {
    vi.spyOn(learningReviewApi, "listExampleProposals").mockResolvedValue({ proposals: [makeProposal()] });
    const approveSpy = vi.spyOn(learningReviewApi, "approveExampleProposal").mockResolvedValue(makeProposal({ status: "APPROVED" }));
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<LearningReviewPage />);

    await user.click(await screen.findByRole("button", { name: "Approve" }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(approveSpy).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Confirm approve" }));
    await waitFor(() => expect(approveSpy).toHaveBeenCalledWith("prop_abc123", undefined));
  });

  it("the approve dialog never claims the model has been trained or has learned anything", async () => {
    vi.spyOn(learningReviewApi, "listExampleProposals").mockResolvedValue({ proposals: [makeProposal()] });
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<LearningReviewPage />);
    await user.click(await screen.findByRole("button", { name: "Approve" }));
    expect(screen.queryByText(/has been trained/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/has learned/i)).not.toBeInTheDocument();
  });

  it("source content is not fetched until View source is clicked (lazy, scoped exposure)", async () => {
    vi.spyOn(learningReviewApi, "listExampleProposals").mockResolvedValue({ proposals: [makeProposal()] });
    const sourceSpy = vi.spyOn(learningReviewApi, "getExampleProposalSource");
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<LearningReviewPage />);

    await screen.findByText("PENDING");
    expect(sourceSpy).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: /view source/i }));
    expect(await screen.findByText(/what is my outstanding/)).toBeInTheDocument();
    expect(sourceSpy).toHaveBeenCalledWith("prop_abc123");
  });

  it("creating a dataset snapshot requires an explicit confirm dialog", async () => {
    const createSpy = vi.spyOn(learningReviewApi, "createDatasetSnapshot").mockResolvedValue({
      dataset_id: "dataset_1",
      generated_at: "2026-10-05T10:00:00Z",
      example_count: 0,
      time_order_valid_example_count: 0,
      schema_version: 1,
      source_evidence_ids: [],
    });
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<LearningReviewPage />);

    await user.click(await screen.findByRole("button", { name: /create snapshot/i }));
    expect(createSpy).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: /confirm create/i }));
    await waitFor(() => expect(createSpy).toHaveBeenCalled());
  });

  it("never shows an activate/train control on the Model Versions section, even with real versions", async () => {
    const version: ModelVersion = {
      version_id: "v1",
      trained_from_run_id: "run1",
      created_at: "2026-10-05T00:00:00Z",
      promoted: false,
      promoted_at: null,
      promoted_by: null,
      evaluations: [{ model_version_id: "v1", metric_name: "accuracy", metric_value: 0.81, evaluated_at: "2026-10-05T00:00:00Z", baseline_metric_value: 0.76, extra: {} }],
    };
    vi.spyOn(learningReviewApi, "listModelVersions").mockResolvedValue({ versions: [version], active: null });
    renderWithQueryClient(<LearningReviewPage />);

    expect(await screen.findByText("v1")).toBeInTheDocument();
    expect(screen.getByText(/accuracy: 0.81/)).toBeInTheDocument();
    expect(screen.getByText(/baseline 0.76/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /activate/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /train/i })).not.toBeInTheDocument();
  });
});
