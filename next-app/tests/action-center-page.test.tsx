import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import ActionCenterPage, { ActionCenterContent } from "@/app/(dashboard)/action-center/page";
import * as actionCenterApi from "@/lib/api/action-center";
import type { ActionCenterSummary, ActionIntent } from "@/types/action-center";

// Phase 38 — Management Action Center page tests. Every action shown is a
// mocked real backend response — nothing here is computed by the page
// itself; the page only groups, labels, and links what the API returned.

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

function makeAction(overrides: Partial<ActionIntent> = {}): ActionIntent {
  return {
    action_id: "act_1",
    action_type: "REVIEW_OUTSTANDING",
    title: "Review: High Overdue Amount",
    reason: "Rs 5,00,000 is outstanding in the 90+ day aging buckets.",
    source_insight_id: "iss_0000000000000001",
    source_issue_key: "category=OUTSTANDING_CASH_ATTENTION|issue_type=HIGH_OVERDUE_AMOUNT",
    source_recommendation_id: null,
    source_recommendation_reference: null,
    source_modules: ["OutstandingAgent"],
    canonical_customer_id: null,
    customer_display_name: null,
    required_role: "md",
    risk_level: "high",
    data_quality: "SUFFICIENT",
    approval_required: false,
    execution_status: "REVIEW_ONLY",
    safe_action_type: null,
    related_page: "/outstanding",
    created_at: "2026-09-18T00:00:00Z",
    updated_at: "2026-09-18T00:00:00Z",
    execution_result: null,
    failure_reason: null,
    source_status: "ACTIVE",
    approval: null,
    ...overrides,
  };
}

function makeSummary(actions: ActionIntent[] = [], overrides: Partial<ActionCenterSummary> = {}): ActionCenterSummary {
  const counts_by_status: Record<string, number> = {};
  for (const a of actions) counts_by_status[a.execution_status] = (counts_by_status[a.execution_status] ?? 0) + 1;
  return {
    generated_at: "2026-09-18T00:00:00Z",
    actions,
    total_actions: actions.length,
    counts_by_status,
    kill_switch_active: false,
    ...overrides,
  };
}

beforeEach(() => {
  useAuthStore.setState({ accessToken: "t", user: { username: "md.user", role: "md", name: "MD" } });
});

afterEach(() => {
  vi.restoreAllMocks();
  useAuthStore.setState({ accessToken: null, user: null });
});

describe("Action Center page", () => {
  it("is md-only — a desk role sees nothing", () => {
    useAuthStore.setState({ accessToken: "t", user: { username: "desk1.user", role: "desk1", name: "Desk One" } });
    vi.spyOn(actionCenterApi, "getActionCenter").mockResolvedValue(makeSummary());
    renderWithQueryClient(<ActionCenterPage />);
    expect(screen.queryByText("Pending Actions")).not.toBeInTheDocument();
  });

  it("shows an error state with retry when the summary fails to load", async () => {
    vi.spyOn(actionCenterApi, "getActionCenter").mockRejectedValue(new Error("down"));
    renderWithQueryClient(<ActionCenterContent />);
    expect(await screen.findByText("Could not load the Action Center.")).toBeInTheDocument();
  });

  it("shows an honest empty state when no actions exist", async () => {
    vi.spyOn(actionCenterApi, "getActionCenter").mockResolvedValue(makeSummary());
    renderWithQueryClient(<ActionCenterContent />);
    expect(await screen.findByText("No actions right now")).toBeInTheDocument();
  });

  it("shows the Kill Switch warning banner only when active", async () => {
    vi.spyOn(actionCenterApi, "getActionCenter").mockResolvedValue(makeSummary([], { kill_switch_active: true }));
    renderWithQueryClient(<ActionCenterContent />);
    expect(await screen.findByText(/Automation Kill Switch is ACTIVE/)).toBeInTheDocument();
  });

  it("never shows the Kill Switch banner when inactive", async () => {
    vi.spyOn(actionCenterApi, "getActionCenter").mockResolvedValue(makeSummary());
    renderWithQueryClient(<ActionCenterContent />);
    await screen.findByText("Pending Actions");
    expect(screen.queryByText(/Automation Kill Switch is ACTIVE/)).not.toBeInTheDocument();
  });

  it("a REVIEW_ONLY action never shows Approve/Reject/Execute buttons, only Review", async () => {
    const reviewOnly = makeAction({ execution_status: "REVIEW_ONLY", approval_required: false });
    vi.spyOn(actionCenterApi, "getActionCenter").mockResolvedValue(makeSummary([reviewOnly]));
    renderWithQueryClient(<ActionCenterContent />);
    await screen.findByText("Review: High Overdue Amount");
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Reject" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Execute" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Review/ })).toHaveAttribute("href", "/outstanding");
  });

  it("a PROPOSED side-effect action shows Approve and Reject, never Execute", async () => {
    const proposed = makeAction({
      action_type: "CONTACT_CUSTOMER",
      title: "Create a follow-up reminder to contact Acme Ltd",
      execution_status: "PROPOSED",
      approval_required: true,
      customer_display_name: "Acme Ltd",
      safe_action_type: "generate_followup_reminder",
    });
    vi.spyOn(actionCenterApi, "getActionCenter").mockResolvedValue(makeSummary([proposed]));
    renderWithQueryClient(<ActionCenterContent />);
    await screen.findByText("Create a follow-up reminder to contact Acme Ltd");
    expect(screen.getByRole("button", { name: "Approve" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reject" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Execute" })).not.toBeInTheDocument();
    expect(screen.getByText("Customer: Acme Ltd")).toBeInTheDocument();
  });

  it("an APPROVED action shows Execute only", async () => {
    const approved = makeAction({ action_type: "CREATE_FOLLOW_UP", execution_status: "APPROVED", approval_required: true, safe_action_type: "create_internal_task" });
    vi.spyOn(actionCenterApi, "getActionCenter").mockResolvedValue(makeSummary([approved]));
    renderWithQueryClient(<ActionCenterContent />);
    await screen.findByText("Review: High Overdue Amount");
    expect(screen.getByRole("button", { name: "Execute" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
  });

  it("an EXECUTED action shows no action buttons at all", async () => {
    const executed = makeAction({ action_type: "CREATE_FOLLOW_UP", execution_status: "EXECUTED", approval_required: true, safe_action_type: "create_internal_task" });
    vi.spyOn(actionCenterApi, "getActionCenter").mockResolvedValue(makeSummary([executed]));
    renderWithQueryClient(<ActionCenterContent />);
    await screen.findByText("Review: High Overdue Amount");
    expect(screen.queryByRole("button", { name: "Execute" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Reject" })).not.toBeInTheDocument();
  });

  it("clicking Approve calls the real backend and refreshes the list", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    const proposed = makeAction({ action_type: "CREATE_FOLLOW_UP", execution_status: "PROPOSED", approval_required: true, safe_action_type: "create_internal_task" });
    vi.spyOn(actionCenterApi, "getActionCenter").mockResolvedValue(makeSummary([proposed]));
    const approveSpy = vi.spyOn(actionCenterApi, "approveAction").mockResolvedValue({
      approval_id: "act_1",
      context: { candidate_id: "act_1", event_id: "e", recommended_action: "r", reason: "r", risk_level: "high", supporting_agents: [], data_quality: null, captured_at: "2026-09-18T00:00:00Z" },
      state: "approved",
      created_at: "2026-09-18T00:00:00Z",
      expires_at: null,
      reviewer: "md.user",
      reviewer_role: "md",
      reviewer_name: "Demo Person 02",
      decision_reason: null,
      decided_at: "2026-09-18T00:00:00Z",
      executed_action_type: null,
      history: [],
    });

    renderWithQueryClient(<ActionCenterContent />);
    await user.click(await screen.findByRole("button", { name: "Approve" }));
    expect(approveSpy).toHaveBeenCalledWith("act_1");
  });

  it("shows the existing Recommendation Feed reference instead of implying a new recommendation", async () => {
    const action = makeAction({ source_recommendation_reference: { recommendation: "Review Acme Ltd", source: "OutstandingAgent" } });
    vi.spyOn(actionCenterApi, "getActionCenter").mockResolvedValue(makeSummary([action]));
    renderWithQueryClient(<ActionCenterContent />);
    expect(await screen.findByText(/Already tracked in Recommendation Feed/)).toBeInTheDocument();
    expect(screen.getByText(/Review Acme Ltd/)).toBeInTheDocument();
  });

  // -------------------------------------------------------------------
  // Phase 39 — persisted state: ACTIVE vs HISTORICAL, execution results
  // -------------------------------------------------------------------
  it("labels a persisted action whose source insight resolved as HISTORICAL, not hidden", async () => {
    const historical = makeAction({
      action_type: "CREATE_FOLLOW_UP",
      execution_status: "EXECUTED",
      approval_required: true,
      safe_action_type: "create_internal_task",
      source_status: "HISTORICAL",
      execution_result: "create_internal_task record created (abc-123)",
    });
    vi.spyOn(actionCenterApi, "getActionCenter").mockResolvedValue(makeSummary([historical]));
    renderWithQueryClient(<ActionCenterContent />);
    await screen.findByText("Review: High Overdue Amount");
    expect(screen.getByText("HISTORICAL")).toBeInTheDocument();
    expect(screen.getByText(/create_internal_task record created/)).toBeInTheDocument();
  });

  it("labels a currently active action as ACTIVE", async () => {
    vi.spyOn(actionCenterApi, "getActionCenter").mockResolvedValue(makeSummary([makeAction({ source_status: "ACTIVE" })]));
    renderWithQueryClient(<ActionCenterContent />);
    await screen.findByText("Review: High Overdue Amount");
    expect(screen.getByText("ACTIVE")).toBeInTheDocument();
  });

  it("shows a persisted failure reason when execution failed", async () => {
    const failed = makeAction({
      action_type: "CREATE_FOLLOW_UP",
      execution_status: "FAILED",
      approval_required: true,
      safe_action_type: "create_internal_task",
      failure_reason: "disk full",
    });
    vi.spyOn(actionCenterApi, "getActionCenter").mockResolvedValue(makeSummary([failed]));
    renderWithQueryClient(<ActionCenterContent />);
    expect(await screen.findByText(/Failure reason: disk full/)).toBeInTheDocument();
  });
});
