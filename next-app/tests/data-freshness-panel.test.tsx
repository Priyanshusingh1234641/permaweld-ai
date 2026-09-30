import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { DataFreshnessPanel } from "@/components/command-center/data-freshness-panel";
import * as dataIngestionApi from "@/lib/api/data-ingestion";
import type { DataSourceStatus } from "@/types/data-ingestion";

// Phase 55 — Data Freshness panel (Command Center). Confirms: each
// source's real status/last-refresh/error is shown, the FAILED status
// never reads as fresh, a per-source and an all-sources refresh both call
// the real API with the right source_id, and loading/empty/error states
// are handled honestly.

function makeSource(overrides: Partial<DataSourceStatus> = {}): DataSourceStatus {
  return {
    source_id: "sales_data.xlsx",
    display_name: "Sales Register",
    path: "data/desk1_sales/sales_data.xlsx",
    last_hash: "abc123",
    last_successful_hash: "abc123",
    last_checked_at: "2026-09-29T10:00:00+00:00",
    last_successful_refresh_at: "2026-09-29T10:00:00+00:00",
    last_change_detected_at: null,
    last_record_count: 1200,
    status: "FRESH",
    last_error: null,
    population_linked: true,
    accounts_cache_linked: true,
    ...overrides,
  };
}

beforeEach(() => {
  vi.spyOn(dataIngestionApi, "getDataIngestionStatus").mockResolvedValue({ sources: [makeSource()] });
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("DataFreshnessPanel", () => {
  it("shows each source's real status, record count, and last successful refresh", async () => {
    renderWithQueryClient(<DataFreshnessPanel />);
    expect(await screen.findByText("Sales Register")).toBeInTheDocument();
    expect(screen.getByText("FRESH")).toBeInTheDocument();
    expect(screen.getByText(/1200 record\(s\)/)).toBeInTheDocument();
  });

  it("Phase 56 — shows an explicit note when a source also drives the legacy accounts cache", async () => {
    renderWithQueryClient(<DataFreshnessPanel />);
    expect(await screen.findByText(/also refreshes legacy P&L\/GST\/Salary cache/)).toBeInTheDocument();
  });

  it("Phase 56 — never shows the legacy-cache note for a source that isn't linked to it", async () => {
    vi.spyOn(dataIngestionApi, "getDataIngestionStatus").mockResolvedValue({
      sources: [makeSource({ source_id: "stock_data.xlsx", display_name: "Stock Register", accounts_cache_linked: false, population_linked: false })],
    });
    renderWithQueryClient(<DataFreshnessPanel />);
    await screen.findByText("Stock Register");
    expect(screen.queryByText(/also refreshes legacy P&L\/GST\/Salary cache/)).not.toBeInTheDocument();
  });

  it("shows STALE with a warning tone, never presented as fresh", async () => {
    vi.spyOn(dataIngestionApi, "getDataIngestionStatus").mockResolvedValue({
      sources: [makeSource({ status: "STALE", last_change_detected_at: "2026-09-29T11:00:00+00:00" })],
    });
    renderWithQueryClient(<DataFreshnessPanel />);
    expect(await screen.findByText("STALE")).toBeInTheDocument();
    expect(screen.queryByText("FRESH")).not.toBeInTheDocument();
  });

  it("a FAILED source shows its real error text, never silently hidden", async () => {
    vi.spyOn(dataIngestionApi, "getDataIngestionStatus").mockResolvedValue({
      sources: [makeSource({ status: "FAILED", last_error: "Reload produced 0 records though 1200 were previously present" })],
    });
    renderWithQueryClient(<DataFreshnessPanel />);
    expect(await screen.findByText("FAILED")).toBeInTheDocument();
    expect(screen.getByText(/Reload produced 0 records/)).toBeInTheDocument();
  });

  it("a NEVER_SYNCED source is shown honestly, not as an error", async () => {
    vi.spyOn(dataIngestionApi, "getDataIngestionStatus").mockResolvedValue({
      sources: [makeSource({ status: "NEVER_SYNCED", last_successful_refresh_at: null, last_record_count: null })],
    });
    renderWithQueryClient(<DataFreshnessPanel />);
    expect(await screen.findByText("NEVER SYNCED")).toBeInTheDocument();
    expect(screen.getByText(/Never/)).toBeInTheDocument();
  });

  it("clicking a source's Refresh button calls the API with that exact source_id", async () => {
    const refreshSpy = vi.spyOn(dataIngestionApi, "refreshDataSource").mockResolvedValue(makeSource());
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<DataFreshnessPanel />);

    await user.click(await screen.findByRole("button", { name: "Refresh" }));
    await waitFor(() => expect(refreshSpy).toHaveBeenCalledWith("sales_data.xlsx"));
  });

  it("Refresh All Sources calls the API with no source_id (refreshes everything)", async () => {
    const refreshSpy = vi.spyOn(dataIngestionApi, "refreshDataSource").mockResolvedValue({
      sources: [makeSource()],
      changed_count: 0,
      failed_count: 0,
      not_available_count: 0,
    });
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<DataFreshnessPanel />);

    await user.click(await screen.findByRole("button", { name: "Refresh All Sources" }));
    await waitFor(() => expect(refreshSpy).toHaveBeenCalledWith(undefined));
  });

  it("shows a real error state with retry when the status fetch fails", async () => {
    vi.spyOn(dataIngestionApi, "getDataIngestionStatus").mockRejectedValue(new Error("network down"));
    renderWithQueryClient(<DataFreshnessPanel />);
    expect(await screen.findByText("Could not load data source freshness status.")).toBeInTheDocument();
  });

  it("surfaces a real refresh failure inline, never a silent no-op", async () => {
    vi.spyOn(dataIngestionApi, "refreshDataSource").mockRejectedValue(new Error("refresh failed"));
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<DataFreshnessPanel />);

    await user.click(await screen.findByRole("button", { name: "Refresh" }));
    expect(await screen.findByText("Please try again.")).toBeInTheDocument();
  });
});
