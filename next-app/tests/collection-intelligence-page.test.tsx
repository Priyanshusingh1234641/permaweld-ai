import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import { OutstandingContent } from "@/app/(dashboard)/outstanding/page";
import * as accountsApi from "@/lib/api/accounts";
import * as outstandingIntelligenceApi from "@/lib/api/outstanding-intelligence";
import * as collectionApi from "@/lib/api/collection-intelligence";
import type { OutstandingData } from "@/types/accounts";
import type { OutstandingComparisonResponse, OutstandingCustomerRow, OutstandingIntelligenceCurrent } from "@/types/outstanding-intelligence";
import type { CollectionDashboard, RecordedReceipts } from "@/types/collection-intelligence";

// Master task Part 2 — OutstandingContent now renders DeskPageHeader
// (components/dashboard/desk-page-header.tsx), which calls useRouter()
// for its AI search bar — same mock pattern other page-level tests in
// this suite already use for a page that reads the Next.js router.
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

// Phase 59 — Payment Collection Intelligence & Cash Flow Monitoring,
// extending the existing Outstanding page. Confirms: md/desk3 access
// (never broader — reuses the page's own RequireRole), the sweep/config
// controls are md-only, cash-visibility buckets and their honest
// unavailable/empty states render real data, the receipts dialog shows
// both real sources (Tally + manual) distinctly, task creation/completion
// go through the real hooks, and no email/WhatsApp send control exists
// anywhere on this page.

function makeCustomer(overrides: Partial<OutstandingCustomerRow> = {}): OutstandingCustomerRow {
  return {
    collection_priority_rank: 1, client: "Acme Ltd", total_outstanding: 50000, risk: "CRITICAL",
    risk_source: "test", aging: {}, overdue_days: 40, is_overdue: true, ...overrides,
  };
}

function makeOutstandingData(): OutstandingData {
  return {
    total_outstanding: 50000, od_limit: 100000, od_pct: 50, od_free: 50000,
    critical_amount: 0, critical_count: 0, overdue_count: 1,
    top_outstanding: [{ client: "Acme Ltd", amount: 50000 }], aging: { "0-30": 50000 },
  };
}

function makeIntelligence(overrides: Partial<OutstandingIntelligenceCurrent> = {}): OutstandingIntelligenceCurrent {
  return {
    status: "success",
    outstanding_agent_result: { status: "success", data: {}, findings: [], risk_level: "critical" },
    daily_status: { status: "CRITICAL", source: "test" },
    customers: [makeCustomer()],
    number_of_customers_with_outstanding: 1,
    aging_reconciled: true,
    alerts: [],
    data_authority_note: "test",
    ...overrides,
  };
}

const UNAVAILABLE_COMPARISON: OutstandingComparisonResponse = {
  latest_snapshot_date: null, previous_snapshot_date: null,
  comparison: { status: "DATA_NOT_AVAILABLE", direction: "DATA_NOT_AVAILABLE" }, alert: null,
};

function makeDashboard(overrides: Partial<CollectionDashboard> = {}): CollectionDashboard {
  return {
    generated_for_date: "2026-09-30",
    collection_priorities: [],
    number_of_customers_with_outstanding: 0,
    cash_visibility: {
      as_of: "2026-09-30", status: "AVAILABLE",
      buckets: [
        { label: "Already overdue (past due date)", amount: 10000, bill_count: 1 },
        { label: "Due within 7 days", amount: 5000, bill_count: 1 },
      ],
      bucket_order: ["overdue", "due_0_7"],
      excluded_unknown_due_date: { amount: 0, bill_count: 0 },
      total_scheduled_amount: 15000,
      data_authority_note: "test note",
    },
    outstanding_freshness: { source_id: "outstanding_data.xlsx", status: "FRESH", last_checked_at: "2026-09-30T08:00:00Z", last_successful_refresh_at: "2026-09-30T08:00:00Z" },
    config: { auto_task_creation_enabled: false, auto_task_min_risk: "HIGH", default_task_due_in_days: 3, updated_at: null, updated_by: null, history: [] },
    data_authority_note: "test",
    ...overrides,
  };
}

function makeReceipts(overrides: Partial<RecordedReceipts> = {}): RecordedReceipts {
  return {
    client_name: "Acme Ltd", customer_key: "acme ltd",
    manual_entries: [], manual_entries_note: "manual note",
    tally_vouchers: [], tally_vouchers_note: "tally note",
    bill_level_settlement_available: false, bill_level_settlement_note: "no bill-level settlement",
    ...overrides,
  };
}

beforeEach(() => {
  vi.spyOn(accountsApi, "getOutstanding").mockResolvedValue(makeOutstandingData());
  vi.spyOn(outstandingIntelligenceApi, "getOutstandingComparison").mockResolvedValue(UNAVAILABLE_COMPARISON);
  vi.spyOn(outstandingIntelligenceApi, "getOutstandingIntelligence").mockResolvedValue(makeIntelligence());
  vi.spyOn(collectionApi, "getCollectionDashboard").mockResolvedValue(makeDashboard());
  vi.spyOn(collectionApi, "getCollectionTasks").mockResolvedValue({ tasks: [] });
  vi.spyOn(collectionApi, "getRecordedReceipts").mockResolvedValue(makeReceipts());
});

afterEach(() => {
  vi.restoreAllMocks();
  useAuthStore.setState({ accessToken: null, user: null });
});

describe("Payment Collection Intelligence (Outstanding page extension)", () => {
  it("desk3 sees cash visibility and follow-up tasks but not the md-only sweep/config", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "desk3", name: "Desk3" });
    renderWithQueryClient(<OutstandingContent />);
    expect(await screen.findByText("Near-term Cash Visibility")).toBeInTheDocument();
    expect(await screen.findByText("Collection Follow-up Tasks")).toBeInTheDocument();
    expect(screen.queryByText("Collection Sweep")).not.toBeInTheDocument();
    expect(screen.queryByText("Collection Configuration")).not.toBeInTheDocument();
  });

  it("md sees the Collection Sweep and Collection Configuration cards", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    renderWithQueryClient(<OutstandingContent />);
    expect(await screen.findByRole("heading", { name: "Collection Sweep" })).toBeInTheDocument();
    expect(await screen.findByText("Collection Configuration")).toBeInTheDocument();
  });

  it("shows real cash-visibility buckets with their real totals", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    renderWithQueryClient(<OutstandingContent />);
    expect(await screen.findByText(/total scheduled: ₹15,000/)).toBeInTheDocument();
    expect(await screen.findByText("Already overdue (past due date)")).toBeInTheDocument();
  });

  it("shows the honest unavailable state when cash visibility has no usable data, never a fabricated bucket", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(collectionApi, "getCollectionDashboard").mockResolvedValue(
      makeDashboard({ cash_visibility: { as_of: "2026-09-30", status: "DATA_NOT_AVAILABLE", reason: "no usable columns", buckets: [], bucket_order: [], excluded_unknown_due_date: { amount: 0, bill_count: 0 }, total_scheduled_amount: 0, data_authority_note: "x" } })
    );
    renderWithQueryClient(<OutstandingContent />);
    expect(await screen.findByText("no usable columns")).toBeInTheDocument();
  });

  it("surfaces bills with an unknown due date as excluded, never silently bucketed", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(collectionApi, "getCollectionDashboard").mockResolvedValue(
      makeDashboard({ cash_visibility: { ...makeDashboard().cash_visibility, excluded_unknown_due_date: { amount: 8000, bill_count: 2 } } })
    );
    renderWithQueryClient(<OutstandingContent />);
    expect(await screen.findByText(/2 bill\(s\) totalling ₹8,000/)).toBeInTheDocument();
  });

  it("shows an honest empty state for collection tasks when none exist", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    renderWithQueryClient(<OutstandingContent />);
    expect(await screen.findByText("No collection follow-up tasks yet")).toBeInTheDocument();
  });

  it("renders a real collection task and its complete action", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    const updateSpy = vi.spyOn(collectionApi, "updateCollectionTask").mockResolvedValue({} as never);
    vi.spyOn(collectionApi, "getCollectionTasks").mockResolvedValue({
      tasks: [{
        task_id: "t1", quote_no: null, customer_name: "Acme Ltd", customer_key: "acme ltd", assigned_to: "desk3",
        due_date: "2026-10-05", priority: "HIGH", reason: "CRITICAL risk", notes: "", status: "PENDING",
        next_follow_up_date: null, requires_external_contact: false, source: "manual", task_type: "collection",
        related_reference: null, related_amount: 50000, created_by: "md", created_role: "md",
        created_at: "2026-09-30T00:00:00Z", updated_at: "2026-09-30T00:00:00Z", history: [],
      }],
    });
    renderWithQueryClient(<OutstandingContent />);
    const user = userEvent.setup();
    expect(await screen.findByText("Acme Ltd", { selector: "p.font-medium" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Complete" }));
    await waitFor(() => expect(updateSpy).toHaveBeenCalledWith("t1", expect.objectContaining({ status: "COMPLETED" })));
  });

  it("running the sweep calls the real API and shows the real result, never a fabricated success", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    const sweepSpy = vi.spyOn(collectionApi, "runCollectionSweepNow").mockResolvedValue({
      status: "completed", tasks_created: ["t1"], notifications_sent: ["COL_1"],
    });
    renderWithQueryClient(<OutstandingContent />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Run Sweep Now" }));
    await waitFor(() => expect(sweepSpy).toHaveBeenCalled());
    expect(await screen.findByText(/1 task\(s\) created/)).toBeInTheDocument();
  });

  it("a skipped sweep shows the real reason, never presented as a success", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(collectionApi, "runCollectionSweepNow").mockResolvedValue({
      status: "skipped", reason: "Automation kill switch is active.", tasks_created: [], notifications_sent: [],
    });
    renderWithQueryClient(<OutstandingContent />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Run Sweep Now" }));
    expect(await screen.findByText(/Skipped: Automation kill switch is active/)).toBeInTheDocument();
  });

  it("opening a customer's Receipts & Follow-up shows both real receipt sources, distinctly labeled", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(collectionApi, "getRecordedReceipts").mockResolvedValue(
      makeReceipts({
        tally_vouchers: [{ event_type: "RECEIPT", date: "2026-09-10", amount: 20000, voucher_no: "RCPT-9", raw_name: "Acme Ltd", source: "tally_history" }],
        manual_entries: [{ date: "2026-09-11", client: "Acme Ltd", invoice_no: "INV-3", amount_received: 8000, payment_mode: "UPI", transaction_no: "", remarks: "", saved_at: "", source: "manual_entry_desk3" }],
      })
    );
    renderWithQueryClient(<OutstandingContent />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Receipts & Follow-up" }));
    expect(await screen.findByText("Tally Receipts/Payments (1)")).toBeInTheDocument();
    expect(await screen.findByText("Manual desk3 Entries (1)")).toBeInTheDocument();
    expect(await screen.findByText(/RCPT-9/)).toBeInTheDocument();
    expect(await screen.findByText(/Invoice INV-3/)).toBeInTheDocument();
    expect(await screen.findByText("no bill-level settlement")).toBeInTheDocument();
  });

  it("creating a collection task from the dialog calls the real API with the real outstanding amount", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    const createSpy = vi.spyOn(collectionApi, "createCollectionTask").mockResolvedValue({} as never);
    renderWithQueryClient(<OutstandingContent />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Receipts & Follow-up" }));
    await screen.findByText("Create Collection Follow-up Task");
    await user.type(screen.getByPlaceholderText("Assign to (username)"), "desk3user");
    const dueInput = document.querySelector('input[type="date"]') as HTMLInputElement;
    await user.type(dueInput, "2026-10-15");
    await user.click(screen.getByRole("button", { name: "Create Follow-up Task" }));
    await waitFor(() =>
      expect(createSpy).toHaveBeenCalledWith(expect.objectContaining({ customerName: "Acme Ltd", assignedTo: "desk3user", relatedAmount: 50000 }))
    );
  });

  it("no email/WhatsApp send control exists anywhere on this page", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    renderWithQueryClient(<OutstandingContent />);
    await screen.findByText("Near-term Cash Visibility");
    expect(screen.queryByRole("button", { name: /send email/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /send whatsapp/i })).not.toBeInTheDocument();
  });
});
