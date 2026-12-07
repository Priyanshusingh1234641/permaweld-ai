// The Outstanding page, rendered against the shape the backend really
// returns since the headline-source change (owner decision 2026-12-07,
// pending the accountant's confirmation).
//
// Every number below was read live from GET /api/accounts/outstanding on
// 2026-12-07, so this is a render of the real component against the real
// payload rather than an invented one. What it protects:
//
//   * the headline is the LEDGER BALANCE and says which Tally figure it is
//   * "Not available" when the chosen source has nothing synced — never a
//     silent substitution of the other, larger figure
//   * the reconciling line the owner asked for, verbatim
//   * the payables gap listed BY PARTY, which is what the accountant needs
//
// These are the assertions that would have caught the page showing an
// unlabelled big number, or quietly swapping in the bill-wise total when
// the ledger balance was missing.
import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import { OutstandingContent } from "@/app/(dashboard)/outstanding/page";
import * as accountsApi from "@/lib/api/accounts";
import * as outstandingIntelligenceApi from "@/lib/api/outstanding-intelligence";
import type { OutstandingData } from "@/types/accounts";
import type { OutstandingComparisonResponse, OutstandingIntelligenceCurrent } from "@/types/outstanding-intelligence";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

const HEADLINE_SOURCE = {
  source: "ledger_balance" as const,
  label: "Tally Balance Sheet ledger balance",
  explanation:
    "Each party ledger's net closing balance, as Tally's own Balance Sheet reports it. This is net of payments received on account, including any not yet allocated against a specific bill.",
  origin: "default" as const,
  changed_at: null,
  changed_by: null,
  note: "No explicit setting; using the documented default (owner decision, 2026-12-07).",
  other_source: "bill_wise",
};

// Live receivables, 2026-12-07: the two Tally figures agree to 0.76%.
const RECEIVABLES_RECONCILIATION = {
  comparable: true,
  side: "receivables",
  bill_wise_total: 12389053.08,
  unadjusted_on_account: 93016.4,
  ledger_balance: 12296036.68,
  reconciling_line:
    "Bill-wise pending Rs 12,389,053.08 - unadjusted on-account/advances Rs 93,016.40 = Ledger balance Rs 12,296,036.68",
  difference: 93016.4,
  difference_pct: 0.76,
  materially_different: false,
  note: null,
};

// Live payables, 2026-12-07: the same two Tally reports differ by 402%.
const PAYABLES_RECONCILIATION = {
  comparable: true,
  side: "payables",
  bill_wise_total: 8858383.32,
  unadjusted_on_account: 7095781.67,
  ledger_balance: 1762601.65,
  reconciling_line:
    "Bill-wise pending Rs 8,858,383.32 - unadjusted on-account/advances Rs 7,095,781.67 = Ledger balance Rs 1,762,601.65",
  difference: 7095781.67,
  difference_pct: 402.57,
  materially_different: true,
  note: "Tally's own Bills Payable report and its own Balance Sheet 'Sundry Creditors' line differ by Rs 7,095,781.67 (402.57%).",
};

const PAYABLES_GAP = [
  { party: "TLV India Private Limited", bill_wise_pending: 3370233, bill_count: 6, ledger_balance: 1552561, gap: 1817672, ledger_found: true, oldest_overdue_days: 180 },
  { party: "Berrio Logistics India Pvt Ltd", bill_wise_pending: 1191160, bill_count: 3, ledger_balance: 3068, gap: 1188092, ledger_found: true, oldest_overdue_days: 95 },
  { party: "CS INSTRUMENTS INDIA PRIVATE LIMITED", bill_wise_pending: 501087, bill_count: 1, ledger_balance: 0, gap: 501087, ledger_found: true, oldest_overdue_days: 60 },
];

function makeOutstandingData(overrides: Partial<OutstandingData> = {}): OutstandingData {
  return {
    total_outstanding: 12296036.68,
    od_limit: 0,
    od_pct: 0,
    od_free: 0,
    critical_amount: 368227.6,
    critical_count: 1,
    overdue_count: 84,
    top_outstanding: [{ client: "ANDHRA PRADESH POWER GENERATION CORPORATION L TD", amount: 1831926 }],
    aging: { "0-30": 5712380, "30-60": 2807599.56, "60-90": 2690495, "90-180": 324022.92, "180-360": 486328, "360+": 368227.6 },
    source: "tally_balance_sheet_ledger_balance",
    synced_at: "2026-12-07T03:58:25.685101+00:00",
    headline_source: HEADLINE_SOURCE,
    reconciliation: RECEIVABLES_RECONCILIATION,
    bill_wise_total: 12389053.08,
    payables: {
      available: true,
      total: 8858383.32,
      bill_count: 228,
      party_count: 60,
      reconciliation: PAYABLES_RECONCILIATION,
      gap_by_party: PAYABLES_GAP,
    },
    ...overrides,
  };
}

const UNAVAILABLE_COMPARISON: OutstandingComparisonResponse = {
  latest_snapshot_date: null,
  previous_snapshot_date: null,
  comparison: { status: "DATA_NOT_AVAILABLE", direction: "DATA_NOT_AVAILABLE" },
  alert: null,
};

const INTELLIGENCE: OutstandingIntelligenceCurrent = {
  status: "success",
  outstanding_agent_result: { status: "success", data: {}, findings: [], risk_level: "high" },
  daily_status: { status: "HIGH", source: "OutstandingAgent.risk_level (existing, deterministic)" },
  alerts: [],
  customers: [],
  aging_reconciled: true,
  number_of_customers_with_outstanding: 51,
  data_authority_note: "smart_accounts.calculate_outstanding_analysis() is the sole authority.",
};

describe("The Outstanding page headline", () => {
  beforeEach(() => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(outstandingIntelligenceApi, "getOutstandingIntelligence").mockResolvedValue(INTELLIGENCE);
    vi.spyOn(outstandingIntelligenceApi, "getOutstandingComparison").mockResolvedValue(UNAVAILABLE_COMPARISON);
  });

  it("leads with the ledger balance and names which Tally figure it is", async () => {
    vi.spyOn(accountsApi, "getOutstanding").mockResolvedValue(makeOutstandingData());
    renderWithQueryClient(<OutstandingContent />);

    expect(await screen.findByText("Total Outstanding")).toBeInTheDocument();
    // An unlabelled big number would be misleading whichever figure it is,
    // because Tally reports two and they disagree. The label appears on
    // both the receivables headline and the payables card, which is the
    // point — neither side shows a figure without naming its source.
    expect(screen.getAllByText(/Tally Balance Sheet ledger balance/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/Total receivable from all customers/)).toHaveTextContent("Tally Balance Sheet ledger balance");
  });

  it("shows the reconciling line the owner asked for, not just the headline", async () => {
    vi.spyOn(accountsApi, "getOutstanding").mockResolvedValue(makeOutstandingData());
    renderWithQueryClient(<OutstandingContent />);

    // Scoped to the receivables card: "Bill-wise pending" deliberately
    // appears on the payables card too, so an unscoped query matches both.
    const card = (await screen.findByText("How this reconciles")).closest("div[class]")!.parentElement!;
    expect(within(card).getByText("Bill-wise pending")).toBeInTheDocument();
    expect(within(card).getByText("− Unadjusted on-account / advances")).toBeInTheDocument();
    expect(within(card).getByText("= Ledger balance")).toBeInTheDocument();
    // The three parts must actually reconcile on screen, not merely be present.
    expect(within(card).getByText("₹1,23,89,053")).toBeInTheDocument();
    expect(within(card).getByText("₹93,016")).toBeInTheDocument();
    expect(within(card).getByText("₹1,22,96,037")).toBeInTheDocument();
  });

  it("names the parties the payables gap sits with, for the accountant", async () => {
    vi.spyOn(accountsApi, "getOutstanding").mockResolvedValue(makeOutstandingData());
    renderWithQueryClient(<OutstandingContent />);

    expect(await screen.findByText("Payables — what we owe")).toBeInTheDocument();
    expect(await screen.findByText(PAYABLES_RECONCILIATION.reconciling_line)).toBeInTheDocument();
    // The gap is Rs 70.96L; it is useless to the accountant as one number.
    expect(await screen.findByText("Tlv India Private Limited")).toBeInTheDocument();
    expect(await screen.findByText("Berrio Logistics India Pvt Ltd")).toBeInTheDocument();
  });

  it("says Not available rather than substituting the other Tally figure", async () => {
    // The ledger balance has not synced, but the bill-wise total (Rs
    // 1,23,89,053.08) is sitting right there. Showing it under the
    // headline's own label would be a silent 0.76% lie on receivables and
    // a 402% one on payables — so the page must refuse instead.
    vi.spyOn(accountsApi, "getOutstanding").mockResolvedValue(
      makeOutstandingData({
        total_outstanding: null,
        od_pct: null,
        reason: "Balance Sheet group total has not been synced from Tally yet.",
        reconciliation: { comparable: false, reason: "ledger balance not synced" },
      }),
    );
    renderWithQueryClient(<OutstandingContent />);

    expect(await screen.findByText("Not available")).toBeInTheDocument();
    expect(screen.queryByText(/1,23,89,053/)).not.toBeInTheDocument();
    expect(screen.queryByText(/1.24 Cr/)).not.toBeInTheDocument();
  });
});
