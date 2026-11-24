import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { ApprovalDetailView } from "@/components/approvals/approval-detail-view";
import * as approvalsApi from "@/lib/api/approvals";
import type { ApprovalRecord } from "@/types/approvals";

// Multi-person accounts — the Reviewer field prefers reviewer_name (the
// real person behind a shared login like "md") over the bare account
// username, falling back when a record predates this field.

afterEach(() => {
  vi.restoreAllMocks();
});

function makeApproval(overrides: Partial<ApprovalRecord> = {}): ApprovalRecord {
  return {
    approval_id: "a1",
    context: {
      candidate_id: "c1", event_id: "e1", recommended_action: "Review something",
      reason: "because", risk_level: "high", supporting_agents: [], data_quality: null,
      captured_at: "2026-09-01T09:00:00Z",
    },
    state: "approved",
    created_at: "2026-09-01T09:00:00Z",
    expires_at: null,
    reviewer: "md",
    reviewer_role: "md",
    reviewer_name: null,
    decision_reason: null,
    decided_at: null,
    executed_action_type: null,
    history: [],
    ...overrides,
  };
}

describe("ApprovalDetailView — Reviewer field", () => {
  it("shows the person's name when reviewer_name is set, not the bare account username", async () => {
    vi.spyOn(approvalsApi, "getApproval").mockResolvedValue(makeApproval({ reviewer: "md", reviewer_name: "Demo Person 02" }));
    renderWithQueryClient(<ApprovalDetailView id="a1" />);

    await screen.findByText("Reviewer");
    expect(screen.getByText("Demo Person 02 (md)")).toBeInTheDocument();
    expect(screen.queryByText("md (md)")).not.toBeInTheDocument();
  });

  it("falls back to the bare reviewer username when reviewer_name is absent (a record from before this field existed)", async () => {
    vi.spyOn(approvalsApi, "getApproval").mockResolvedValue(makeApproval({ reviewer: "md", reviewer_name: null }));
    renderWithQueryClient(<ApprovalDetailView id="a1" />);

    await screen.findByText("Reviewer");
    expect(screen.getByText("md (md)")).toBeInTheDocument();
  });

  it("shows no Reviewer field at all before anyone has reviewed it", async () => {
    vi.spyOn(approvalsApi, "getApproval").mockResolvedValue(makeApproval({ reviewer: null, reviewer_name: null }));
    renderWithQueryClient(<ApprovalDetailView id="a1" />);

    await screen.findByText(/supporting sources/i);
    expect(screen.queryByText("Reviewer")).not.toBeInTheDocument();
  });
});
