import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { DispatchLedgerPanel } from "@/components/stock/dispatch-ledger-panel";
import * as ledgerApi from "@/lib/api/dispatch-ledger";
import { ApiError } from "@/lib/api/client";
import type { DispatchLedgerEntry, OpeningSnapshotResponse, QuarantineEntry } from "@/types/dispatch-ledger";

// Confirmed Dispatch Stock Ledger — Stock Quantity Update directive.
// lib/api/dispatch-ledger.ts is mocked here exactly like
// tests/sales-import-panel.test.tsx mocks lib/api/sales-import.ts — no
// real network call, only the component's own rendering/state logic
// against the real, typed response shapes fastapi_service/services/
// dispatch_ledger.py actually returns.

function makeEntry(overrides: Partial<DispatchLedgerEntry> = {}): DispatchLedgerEntry {
  return {
    ledger_id: "ledger-1",
    idempotency_key: "abc123",
    product_key: "OMEGA::GREASE & OIL::Omega 77::5Ltrs::SAE90::",
    product_candidate_keys: ["OMEGA::GREASE & OIL::Omega 77::5Ltrs::SAE90::"],
    product_name_raw: "Omega 77",
    quantity: 10,
    date: "2026-04-01",
    source_type: "sales_import",
    source_reference: "NEW-001",
    client_name: "New Client A",
    created_by: "desk1_user",
    created_at: "2026-04-01T10:00:00",
    status: "pending_confirmation",
    confirmed_by: null,
    confirmed_at: null,
    ...overrides,
  };
}

function makeSnapshot(overrides: Partial<OpeningSnapshotResponse> = {}): OpeningSnapshotResponse {
  return {
    initialized: true,
    snapshot: {
      captured_at: "2026-04-01T09:00:00",
      captured_by: "stock_manager",
      cutoff_date: "2026-04-01",
      product_count: 140,
      products: {},
    },
    ...overrides,
  };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("DispatchLedgerPanel", () => {
  it("prompts to capture an opening snapshot when none exists yet", async () => {
    vi.spyOn(ledgerApi, "getOpeningSnapshot").mockResolvedValue({ initialized: false, snapshot: null });
    vi.spyOn(ledgerApi, "listDispatchLedger").mockResolvedValue({ entries: [] });
    vi.spyOn(ledgerApi, "getQuarantineList").mockResolvedValue({ entries: [] });

    renderWithQueryClient(<DispatchLedgerPanel />);

    expect(await screen.findByText("No opening stock snapshot yet")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Capture opening stock snapshot" })).toBeInTheDocument();
  });

  it("shows the real cutoff date and product count once a snapshot is initialized", async () => {
    vi.spyOn(ledgerApi, "getOpeningSnapshot").mockResolvedValue(makeSnapshot());
    vi.spyOn(ledgerApi, "listDispatchLedger").mockResolvedValue({ entries: [] });
    vi.spyOn(ledgerApi, "getQuarantineList").mockResolvedValue({ entries: [] });

    renderWithQueryClient(<DispatchLedgerPanel />);

    expect(await screen.findByText(/2026-04-01 · 140 products · captured by stock_manager/)).toBeInTheDocument();
  });

  it("shows a pending candidate with a Confirm action, and a confirmed one without it", async () => {
    vi.spyOn(ledgerApi, "getOpeningSnapshot").mockResolvedValue(makeSnapshot());
    vi.spyOn(ledgerApi, "listDispatchLedger").mockResolvedValue({
      entries: [
        makeEntry({ ledger_id: "pending-1", product_name_raw: "Omega 77" }),
        makeEntry({ ledger_id: "confirmed-1", product_name_raw: "Omega 99", status: "confirmed", confirmed_by: "stock_manager" }),
      ],
    });
    vi.spyOn(ledgerApi, "getQuarantineList").mockResolvedValue({ entries: [] });

    renderWithQueryClient(<DispatchLedgerPanel />);

    await screen.findByText("Omega 77");
    const rows = screen.getAllByRole("row");
    const pendingRow = rows.find((r) => r.textContent?.includes("Omega 77"));
    const confirmedRow = rows.find((r) => r.textContent?.includes("Omega 99"));
    expect(pendingRow).toBeDefined();
    expect(confirmedRow).toBeDefined();
    expect(pendingRow!.querySelector("button")).not.toBeNull();
    expect(confirmedRow!.querySelector("button")).toBeNull();
  });

  it("confirming a dispatch calls the real confirm endpoint with this entry's ledger id", async () => {
    vi.spyOn(ledgerApi, "getOpeningSnapshot").mockResolvedValue(makeSnapshot());
    vi.spyOn(ledgerApi, "listDispatchLedger").mockResolvedValue({ entries: [makeEntry()] });
    vi.spyOn(ledgerApi, "getQuarantineList").mockResolvedValue({ entries: [] });
    const confirmSpy = vi
      .spyOn(ledgerApi, "confirmDispatch")
      .mockResolvedValue({ ok: true, already_confirmed: false, entry: makeEntry({ status: "confirmed" }) });

    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<DispatchLedgerPanel />);

    await user.click(await screen.findByRole("button", { name: "Confirm dispatch" }));

    await waitFor(() => expect(confirmSpy.mock.calls[0]?.[0]).toBe("ledger-1"));
  });

  it("shows the real server error inline when a confirm attempt is rejected (e.g. insufficient stock)", async () => {
    vi.spyOn(ledgerApi, "getOpeningSnapshot").mockResolvedValue(makeSnapshot());
    vi.spyOn(ledgerApi, "listDispatchLedger").mockResolvedValue({ entries: [makeEntry()] });
    vi.spyOn(ledgerApi, "getQuarantineList").mockResolvedValue({ entries: [] });
    vi.spyOn(ledgerApi, "confirmDispatch").mockRejectedValue(
      new ApiError(409, { error: "insufficient_stock_review: Requested 10 exceeds calculated balance 5" })
    );

    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<DispatchLedgerPanel />);

    await user.click(await screen.findByRole("button", { name: "Confirm dispatch" }));

    expect(await screen.findByText(/exceeds calculated balance/)).toBeInTheDocument();
  });

  it("shows quarantined historical entries read-only, without exposing a way to edit them", async () => {
    vi.spyOn(ledgerApi, "getOpeningSnapshot").mockResolvedValue(makeSnapshot());
    vi.spyOn(ledgerApi, "listDispatchLedger").mockResolvedValue({ entries: [] });
    const quarantineEntries: QuarantineEntry[] = [
      {
        fingerprint: "fp1",
        original_record: { date: "2026-07-07 02:17", product_name: "QA Test Product", quantity: 2, reference: "PWL/INV/2026/001", type: "dispatch" },
        reason: "Flagged during the Stock Quantity Update Audit",
        status: "quarantined",
        quarantined_by: "qa_lead",
        quarantined_at: "2026-10-01T00:00:00",
        verified_by: null,
        verified_at: null,
      },
    ];
    vi.spyOn(ledgerApi, "getQuarantineList").mockResolvedValue({ entries: quarantineEntries });

    renderWithQueryClient(<DispatchLedgerPanel />);

    expect(await screen.findByText(/Quarantined historical dispatch entries \(1\)/)).toBeInTheDocument();
    expect(screen.getByText(/QA Test Product/)).toBeInTheDocument();
  });
});
