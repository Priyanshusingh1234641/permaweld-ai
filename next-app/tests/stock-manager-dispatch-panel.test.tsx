import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { StockManagerDispatchPanel } from "@/components/stock/stock-manager-dispatch-panel";
import * as api from "@/lib/api/stock-manager-reports";
import type { StockManagerDispatchRow } from "@/types/stock-manager-reports";

// MASTER TASK v3, Stock Manager Excel ingestion STEP 2 — the "dispatch
// view" + "upload page" named explicitly in the task.

function makeRow(overrides: Partial<StockManagerDispatchRow> = {}): StockManagerDispatchRow {
  return {
    inv_date: "2026-11-09",
    inv_no: "1234",
    customer: "ABC Corp",
    destination: "Mumbai",
    product_raw: "OMEGA 77 5KG",
    qty_raw: "10",
    line_items: [],
    needs_review: false,
    transporter: "XYZ Transport",
    lr_no: null,
    dkt_date: null,
    delivery_date: null,
    remarks: null,
    tally_voucher_no: "PMB/2026-27/1234",
    tally_link_confirmed: true,
    ...overrides,
  };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("StockManagerDispatchPanel", () => {
  it("shows the freshness badge and real dispatch rows", async () => {
    vi.spyOn(api, "getLatestStockManagerReport").mockResolvedValue({
      available: true,
      report: { report_date: "2026-11-09", source_file_name: "report.xlsx", uploaded_by: "demo_person04_desk4", ingested_at: "2026-11-09T08:00:00+00:00", item_count: 146 },
      freshness: { report_date: "2026-11-09", ingested_at: "2026-11-09T08:00:00+00:00", age_hours: 2, status: "ok", label: "Stock report: 2026-11-09" },
    });
    vi.spyOn(api, "getStockManagerDispatch").mockResolvedValue({ rows: [makeRow()], count: 1 });

    renderWithQueryClient(<StockManagerDispatchPanel />);

    expect(await screen.findByText("Stock report: 2026-11-09")).toBeInTheDocument();
    expect(await screen.findByText("ABC Corp")).toBeInTheDocument();
    expect(screen.getByText("PMB/2026-27/1234")).toBeInTheDocument();
  });

  it("shows a 'Not linked' badge when the Tally link is not confirmed", async () => {
    vi.spyOn(api, "getLatestStockManagerReport").mockResolvedValue({
      available: false, report: null,
      freshness: { report_date: null, ingested_at: null, age_hours: null, status: "unavailable", label: "Stock report: not yet received" },
    });
    vi.spyOn(api, "getStockManagerDispatch").mockResolvedValue({
      rows: [makeRow({ tally_link_confirmed: false, inv_no: "9999", tally_voucher_no: "PMB/2026-27/9999" })],
      count: 1,
    });

    renderWithQueryClient(<StockManagerDispatchPanel />);

    expect(await screen.findByText("Not linked")).toBeInTheDocument();
    expect(screen.queryByText("PMB/2026-27/9999")).not.toBeInTheDocument();
  });

  it("flags a row needing review", async () => {
    vi.spyOn(api, "getLatestStockManagerReport").mockResolvedValue({
      available: false, report: null,
      freshness: { report_date: null, ingested_at: null, age_hours: null, status: "unavailable", label: "Stock report: not yet received" },
    });
    vi.spyOn(api, "getStockManagerDispatch").mockResolvedValue({ rows: [makeRow({ needs_review: true })], count: 1 });

    renderWithQueryClient(<StockManagerDispatchPanel />);

    expect(await screen.findByText("Review")).toBeInTheDocument();
  });

  it("uploads a file and shows the real ingestion result", async () => {
    vi.spyOn(api, "getLatestStockManagerReport").mockResolvedValue({
      available: false, report: null,
      freshness: { report_date: null, ingested_at: null, age_hours: null, status: "unavailable", label: "Stock report: not yet received" },
    });
    vi.spyOn(api, "getStockManagerDispatch").mockResolvedValue({ rows: [], count: 0 });
    const uploadSpy = vi.spyOn(api, "uploadStockManagerReport").mockResolvedValue({
      status: "OK", report_date: "2026-11-09", source_file_name: "report.xlsx",
      stock_item_count: 146, stock_unresolved_count: 22, dispatch_rows_in_report: 285,
      dispatch_new: 275, dispatch_updated: 10, dispatch_unchanged: 0, dispatch_needs_review: 15,
      ingested_at: "2026-11-10T08:00:00+00:00",
    });

    renderWithQueryClient(<StockManagerDispatchPanel />);

    const fileInput = (await screen.findByText("Upload today's report")).closest("div")!.parentElement!.querySelector("input[type=file]") as HTMLInputElement;
    const file = new File(["fake"], "report.xlsx", { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
    await import("@testing-library/user-event").then(({ default: userEvent }) => userEvent.upload(fileInput, file));

    await waitFor(() => expect(uploadSpy).toHaveBeenCalledTimes(1));
    expect(uploadSpy.mock.calls[0][0].name).toBe("report.xlsx");
    expect(await screen.findByText(/Ingested 2026-11-09/)).toBeInTheDocument();
  });
});
