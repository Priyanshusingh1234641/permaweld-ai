import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import QuotationFollowUpPage from "@/app/(dashboard)/quotation-followup/page";
import * as api from "@/lib/api/quotation-followup";
import type { FollowUpConfig, FollowUpDashboard } from "@/types/quotation-followup";

// Phase 58 — Customer Follow-up & Quotations page. Confirms: md/desk1/
// desk2 access (never broader), the sweep control is md-only, dashboard
// buckets render real data honestly (never a fabricated "0 exceptions"
// when there are real ones), and task-creation/status-change calls go
// through the real hooks with real arguments — no customer-facing send
// exists anywhere on this page.

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

function makeDashboard(overrides: Partial<FollowUpDashboard> = {}): FollowUpDashboard {
  return {
    generated_for_date: "2026-09-30",
    total_active_quotations: 2,
    excluded_duplicate_count: 0,
    pending: [],
    nearing_expiry: [],
    expired_unresolved: [],
    accepted_awaiting_conversion: [],
    no_followup_recorded: [],
    by_quote_no: {},
    ...overrides,
  };
}

function makeConfig(overrides: Partial<FollowUpConfig> = {}): FollowUpConfig {
  return {
    default_validity_days: 30,
    expiry_warning_days: 7,
    auto_task_days_after_send: 5,
    default_follow_up_interval_days: 7,
    auto_task_creation_enabled: false,
    updated_at: null,
    updated_by: null,
    history: [],
    ...overrides,
  };
}

beforeEach(() => {
  useAuthStore.setState({ accessToken: "t", user: { username: "md.user", role: "md", name: "MD" } });
  vi.spyOn(api, "getFollowUpDashboard").mockResolvedValue(makeDashboard());
  vi.spyOn(api, "getTasks").mockResolvedValue({ tasks: [] });
  vi.spyOn(api, "getFollowUpConfig").mockResolvedValue(makeConfig());
  // MASTER TASK v3, Part 8 — the new drafts card mounted on this page.
  vi.spyOn(api, "getQuotationFollowupDrafts").mockResolvedValue({ status: "OK", drafts: [] });
});

afterEach(() => {
  vi.restoreAllMocks();
  useAuthStore.setState({ accessToken: null, user: null });
});

describe("Customer Follow-up & Quotations page", () => {
  it("is accessible to desk1 (not just md)", async () => {
    useAuthStore.setState({ accessToken: "t", user: { username: "desk1.user", role: "desk1", name: "Desk One" } });
    renderWithQueryClient(<QuotationFollowUpPage />);
    expect(await screen.findByText("Quotation Follow-up Dashboard")).toBeInTheDocument();
  });

  it("is not accessible to desk4", () => {
    useAuthStore.setState({ accessToken: "t", user: { username: "desk4.user", role: "desk4", name: "Desk Four" } });
    renderWithQueryClient(<QuotationFollowUpPage />);
    expect(screen.queryByText("Quotation Follow-up Dashboard")).not.toBeInTheDocument();
  });

  it("the Sweep and Configuration cards are md-only, hidden for desk1", async () => {
    useAuthStore.setState({ accessToken: "t", user: { username: "desk1.user", role: "desk1", name: "Desk One" } });
    renderWithQueryClient(<QuotationFollowUpPage />);
    await screen.findByText("Quotation Follow-up Dashboard");
    expect(screen.queryByText("Run Sweep Now")).not.toBeInTheDocument();
    expect(screen.queryByText("Configuration")).not.toBeInTheDocument();
  });

  it("md sees the Sweep and Configuration controls", async () => {
    renderWithQueryClient(<QuotationFollowUpPage />);
    expect(await screen.findByRole("button", { name: "Run Sweep Now" })).toBeInTheDocument();
    expect(await screen.findByText("Configuration")).toBeInTheDocument();
  });

  it("shows real quotation buckets, with an honest empty message when a bucket is genuinely empty", async () => {
    renderWithQueryClient(<QuotationFollowUpPage />);
    expect(await screen.findByText(/None nearing expiry/)).toBeInTheDocument();
    expect(await screen.findByText(/Every pending quotation has a recorded follow-up/)).toBeInTheDocument();
  });

  it("shows real quotations in the expired-unresolved bucket when present", async () => {
    vi.spyOn(api, "getFollowUpDashboard").mockResolvedValue(
      makeDashboard({
        expired_unresolved: [
          {
            quote_no: "Q-1/09", client_name: "Acme Ltd", date: "2026-08-01", grand_total: 55000, category: "Product",
            validity_date: "2026-08-31", days_to_expiry: -30, status: "EXPIRED", stored_status: "EXPIRED",
            order_reference: null, notes: "",
          },
        ],
      })
    );
    renderWithQueryClient(<QuotationFollowUpPage />);
    expect(await screen.findByText("Expired, Unresolved (1)")).toBeInTheDocument();
    expect(await screen.findByText("Acme Ltd")).toBeInTheDocument();
    expect(await screen.findByText("EXPIRED")).toBeInTheDocument();
  });

  it("running the sweep calls the real API and shows the real result, never a fabricated success", async () => {
    const sweepSpy = vi.spyOn(api, "runSweepNow").mockResolvedValue({
      status: "completed", expired: ["Q-1/09"], tasks_created: [], notifications_sent: ["QFU_1"],
    });
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<QuotationFollowUpPage />);

    await user.click(await screen.findByRole("button", { name: "Run Sweep Now" }));
    await waitFor(() => expect(sweepSpy).toHaveBeenCalled());
    expect(await screen.findByText(/1 expired, 0 task\(s\) created/)).toBeInTheDocument();
  });

  it("a skipped sweep (e.g. kill switch) shows the real reason, never presented as a success", async () => {
    vi.spyOn(api, "runSweepNow").mockResolvedValue({
      status: "skipped", reason: "Automation kill switch is active.", expired: [], tasks_created: [], notifications_sent: [],
    });
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<QuotationFollowUpPage />);

    await user.click(await screen.findByRole("button", { name: "Run Sweep Now" }));
    expect(await screen.findByText(/Skipped: Automation kill switch is active/)).toBeInTheDocument();
  });

  it("the config form saves real values including the auto-task-creation toggle", async () => {
    const updateSpy = vi.spyOn(api, "updateFollowUpConfig").mockResolvedValue(makeConfig({ auto_task_creation_enabled: true }));
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<QuotationFollowUpPage />);

    const checkbox = await screen.findByLabelText(/Automatically create follow-up tasks/);
    await user.click(checkbox);
    await user.click(screen.getByRole("button", { name: "Save Configuration" }));

    await waitFor(() => expect(updateSpy).toHaveBeenCalledWith(expect.objectContaining({ auto_task_creation_enabled: true })));
  });

  it("no email/WhatsApp send control exists anywhere on this page (Section 6/8 safety)", async () => {
    renderWithQueryClient(<QuotationFollowUpPage />);
    await screen.findByText("Quotation Follow-up Dashboard");
    expect(screen.queryByRole("button", { name: /send email/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /send whatsapp/i })).not.toBeInTheDocument();
  });

  it("shows an error state with retry when the dashboard fails to load", async () => {
    vi.spyOn(api, "getFollowUpDashboard").mockRejectedValue(new Error("network down"));
    renderWithQueryClient(<QuotationFollowUpPage />);
    expect(await screen.findByText("Could not load the follow-up dashboard.")).toBeInTheDocument();
  });

  // MASTER TASK v3, Part 8 — Tender & Quotation Agent, draft mode only.
  it("shows the quotation follow-up drafts card, with an honest empty state when there are none", async () => {
    renderWithQueryClient(<QuotationFollowUpPage />);
    expect(await screen.findByText("Quotation Follow-up Drafts (TEST MODE)")).toBeInTheDocument();
    expect(await screen.findByText("No drafts right now")).toBeInTheDocument();
  });

  it("shows real drafts and queues them to the TEST MODE outbox only, never a real send", async () => {
    vi.spyOn(api, "getQuotationFollowupDrafts").mockResolvedValue({
      status: "OK",
      drafts: [{ quote_no: "Q-1/09", client_name: "Acme Ltd", quote_date: "2026-09-01", subject: "s", body: "Dear Acme Ltd, ..." }],
    });
    const queueSpy = vi.spyOn(api, "queueQuotationFollowupDrafts").mockResolvedValue({
      status: "OK",
      queued: [{ quote_no: "Q-1/09", client_name: "Acme Ltd", outbox_id: "abc123" }],
    });
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<QuotationFollowUpPage />);

    expect(await screen.findByRole("button", { name: "Queue all 1 draft(s) (TEST MODE)" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Queue all 1 draft(s) (TEST MODE)" }));
    await waitFor(() => expect(queueSpy).toHaveBeenCalled());
    expect(await screen.findByText(/Queued 1 notification\(s\) to the local TEST MODE outbox/)).toBeInTheDocument();
  });
});
