import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { SalesImportPanel } from "@/components/stock/sales-import-panel";
import * as salesImportApi from "@/lib/api/sales-import";
import { ApiError } from "@/lib/api/client";
import type { SalesImportPreview, SalesImportCommitResult } from "@/types/sales-import";

// Phase 98 — Stock module -> Sales tab -> "Import Sales/Dispatch Excel".
// lib/api/sales-import.ts is mocked here exactly like
// tests/voice-conversation-panel-ui-actions.test.tsx mocks lib/api/ai-chat.ts
// — no real network call, no real file I/O; this only exercises the
// component's own rendering/state logic against the real, typed response
// shapes fastapi_service/services/sales_excel_import.py actually returns.

function makePreview(overrides: Partial<SalesImportPreview> = {}): SalesImportPreview {
  return {
    sheets: [
      {
        sheet_name: "Import",
        headers: ["Date", "Client Name", "Product", "Qty", "Rate", "Invoice No"],
        mapping_ok: true,
        mapping: { date: "Date", client_name: "Client Name", product: "Product", quantity: "Qty", rate: "Rate", voucher_no: "Invoice No" },
        rows: [
          {
            row_number: 1,
            status: "new",
            reasons: [],
            data: { date: "2026-02-01", client_name: "New Client A", product: "Omega 77", quantity: 10, rate: 500, voucher_no: "NEW-001", state: "Karnataka", salesperson: "", narration: "" },
          },
        ],
        row_count: 1,
      },
    ],
    totals: { total_rows: 1, new: 1, duplicate: 0, conflict: 0, rejected: 0 },
    ...overrides,
  };
}

function makeCommitResult(overrides: Partial<SalesImportCommitResult> = {}): SalesImportCommitResult {
  return {
    summary: { total_rows: 1, new_inserted: 1, duplicates_skipped: 0, conflicts: 0, rejected: 0, dispatch_candidates_created: 1 },
    sheets: makePreview().sheets,
    ...overrides,
  };
}

function aFile(name = "sales.xlsx") {
  return new File(["dummy content"], name, { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("SalesImportPanel", () => {
  it("disables Preview until a file is selected", () => {
    renderWithQueryClient(<SalesImportPanel />);
    expect(screen.getByRole("button", { name: "Preview" })).toBeDisabled();
  });

  it("selecting a file and clicking Preview shows the real totals and row table", async () => {
    vi.spyOn(salesImportApi, "previewSalesImport").mockResolvedValue(makePreview());
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<SalesImportPanel />);

    const input = screen.getByLabelText("Sales/Dispatch Excel file") as HTMLInputElement;
    await user.upload(input, aFile());
    await user.click(screen.getByRole("button", { name: "Preview" }));

    expect(await screen.findByText("1 new")).toBeInTheDocument();
    expect(screen.getByText("New Client A")).toBeInTheDocument();
    expect(screen.getByText("Omega 77")).toBeInTheDocument();
  });

  it("shows the real server error message, not a generic failure, when preview fails", async () => {
    // A corrupted/unreadable workbook — still passes the input's own
    // accept=".xlsx,.xls" filter (an unreachable-via-the-UI case like a
    // mismatched extension is a separate, server-side-only concern), so
    // this exercises the REAL path: server rejects it, UI shows why.
    vi.spyOn(salesImportApi, "previewSalesImport").mockRejectedValue(
      new ApiError(400, { detail: "Could not read this workbook — it may be corrupted or password-protected" })
    );
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<SalesImportPanel />);

    const input = screen.getByLabelText("Sales/Dispatch Excel file") as HTMLInputElement;
    await user.upload(input, aFile("corrupted.xlsx"));
    await user.click(screen.getByRole("button", { name: "Preview" }));

    expect(await screen.findByText(/Could not read this workbook/)).toBeInTheDocument();
  });

  it("shows a useful message with the real HTTP status, not the bare generic fallback, when the server returns a non-JSON error body (e.g. a 404 the route proxy itself produced)", async () => {
    // Reproduces the exact real-world failure this regression guards:
    // the proxy route returning Express's own default HTML 404 page
    // (not this feature's JSON error contract) — ApiError.body ends up
    // null because res.json() can't parse HTML. The UI must still show
    // the real status code, not just "The server rejected this request."
    vi.spyOn(salesImportApi, "previewSalesImport").mockRejectedValue(new ApiError(404, null));
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<SalesImportPanel />);

    const input = screen.getByLabelText("Sales/Dispatch Excel file") as HTMLInputElement;
    await user.upload(input, aFile());
    await user.click(screen.getByRole("button", { name: "Preview" }));

    expect(await screen.findByText(/404/)).toBeInTheDocument();
  });

  it("an ambiguous/missing column mapping is shown as a clear error, never a guessed row table", async () => {
    vi.spyOn(salesImportApi, "previewSalesImport").mockResolvedValue(
      makePreview({
        sheets: [
          {
            sheet_name: "Import",
            headers: ["Date", "Client", "Customer", "Product", "Qty", "Rate"],
            mapping_ok: false,
            ambiguous: { client_name: ["Client", "Customer"] },
            rows: [],
          },
        ],
        totals: { total_rows: 0, new: 0, duplicate: 0, conflict: 0, rejected: 0 },
      })
    );
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<SalesImportPanel />);

    const input = screen.getByLabelText("Sales/Dispatch Excel file") as HTMLInputElement;
    await user.upload(input, aFile());
    await user.click(screen.getByRole("button", { name: "Preview" }));

    expect(await screen.findByText(/column mapping could not be determined/)).toBeInTheDocument();
    expect(screen.getByText(/Client \/ Customer/)).toBeInTheDocument();
    // The confirm action stays disabled — never silently proceeds with an
    // unmapped sheet (0 new rows possible).
    expect(screen.getByRole("button", { name: /Confirm Import/ })).toBeDisabled();
  });

  it("confirming the import calls commit and shows the real final summary from the server", async () => {
    vi.spyOn(salesImportApi, "previewSalesImport").mockResolvedValue(makePreview());
    vi.spyOn(salesImportApi, "commitSalesImport").mockResolvedValue(makeCommitResult());
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<SalesImportPanel />);

    const input = screen.getByLabelText("Sales/Dispatch Excel file") as HTMLInputElement;
    await user.upload(input, aFile());
    await user.click(screen.getByRole("button", { name: "Preview" }));
    await screen.findByText("1 new");

    await user.click(screen.getByRole("button", { name: /Confirm Import/ }));

    expect(await screen.findByText("Import complete")).toBeInTheDocument();
    const newImportedLabel = screen.getByText("New imported");
    expect(newImportedLabel.nextElementSibling).toHaveTextContent("1");
    await waitFor(() => expect(salesImportApi.commitSalesImport).toHaveBeenCalledTimes(1));
  });

  it("does not offer Confirm Import when there are zero new rows (all duplicates)", async () => {
    vi.spyOn(salesImportApi, "previewSalesImport").mockResolvedValue(
      makePreview({ totals: { total_rows: 1, new: 0, duplicate: 1, conflict: 0, rejected: 0 } })
    );
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<SalesImportPanel />);

    const input = screen.getByLabelText("Sales/Dispatch Excel file") as HTMLInputElement;
    await user.upload(input, aFile());
    await user.click(screen.getByRole("button", { name: "Preview" }));

    await screen.findByText("No genuinely new rows to import.");
    const confirmButton = screen.queryByRole("button", { name: /Confirm Import/ });
    if (confirmButton) expect(confirmButton).toBeDisabled();
  });
});
