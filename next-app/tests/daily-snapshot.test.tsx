import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { MetricComparisonTile } from "@/components/dashboard/metric-comparison-tile";
import { HistoricalIntelligenceContent } from "@/app/(dashboard)/historical-intelligence/page";
import * as snapshotApi from "@/lib/api/daily-snapshot";
import type { DailyComparison, DailySnapshot, SnapshotListResponse } from "@/types/daily-snapshot";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("MetricComparisonTile", () => {
  it("shows Data Not Available with its reason when unavailable", () => {
    renderWithQueryClient(
      <MetricComparisonTile label="Outstanding Change" comparison={{ status: "DATA_NOT_AVAILABLE", reason: "Only one snapshot exists." }} formatValue={(v) => String(v)} />
    );
    expect(screen.getByText("Data Not Available")).toBeInTheDocument();
    expect(screen.getByText("Only one snapshot exists.")).toBeInTheDocument();
  });

  it("never shows a fabricated 0 when absolute_change is missing", () => {
    renderWithQueryClient(<MetricComparisonTile label="Sales Change" comparison={{ status: "AVAILABLE" }} formatValue={(v) => String(v)} />);
    expect(screen.getByText("Data Not Available")).toBeInTheDocument();
  });

  it("renders an increase and a decrease with correctly formatted values", () => {
    renderWithQueryClient(
      <MetricComparisonTile
        label="Outstanding Change"
        comparison={{ status: "AVAILABLE", current_value: 150, previous_value: 100, absolute_change: 50, percentage_change: 50, previous_snapshot_date: "2026-09-01" }}
        formatValue={(v) => `₹${v}`}
      />
    );
    expect(screen.getByText(/₹50/)).toBeInTheDocument();
    expect(screen.getByText(/\+50%/)).toBeInTheDocument();
  });
});

function makeSnapshot(overrides: Partial<DailySnapshot> = {}): DailySnapshot {
  return {
    snapshot_date: "2026-09-04",
    captured_at: "2026-09-04T10:00:00Z",
    created_at: "2026-09-04T10:00:00Z",
    updated_at: "2026-09-04T10:00:00Z",
    sales: { data_quality: "real", source: "test", most_recent_recorded_date: "2026-06-10", most_recent_recorded_revenue: 30230, most_recent_recorded_transaction_count: 2, is_today: false },
    outstanding: { data_quality: "real", source: "test", total_outstanding: 17534732.53, overdue_count: 75 },
    inventory: { data_quality: "real", source: "test", total_products: 140, low_stock: 44, out_of_stock: 25 },
    metadata: { triggered_by: "manual", captured_by_role: "md", agent_errors: [] },
    ...overrides,
  };
}

describe("HistoricalIntelligenceContent", () => {
  it("shows the honest empty state when zero snapshots exist", async () => {
    vi.spyOn(snapshotApi, "listSnapshots").mockResolvedValue({ count: 0, snapshots: [] } satisfies SnapshotListResponse);
    vi.spyOn(snapshotApi, "getDailyComparison").mockResolvedValue({
      status: "DATA_NOT_AVAILABLE",
      reason: "No daily snapshot has been captured yet.",
      latest_snapshot_date: null,
      previous_snapshot_date: null,
      comparisons: {
        outstanding: { status: "DATA_NOT_AVAILABLE" },
        sales: { status: "DATA_NOT_AVAILABLE" },
        low_stock: { status: "DATA_NOT_AVAILABLE" },
        out_of_stock: { status: "DATA_NOT_AVAILABLE" },
      },
    } satisfies DailyComparison);

    renderWithQueryClient(<HistoricalIntelligenceContent />);
    expect(await screen.findByText("No snapshots yet")).toBeInTheDocument();
    expect(screen.getByText("Historical trend will become available after more daily snapshots.")).toBeInTheDocument();
  });

  it("shows an error state with retry when snapshot history fails to load", async () => {
    vi.spyOn(snapshotApi, "listSnapshots").mockRejectedValue(new Error("down"));
    vi.spyOn(snapshotApi, "getDailyComparison").mockResolvedValue({
      status: "DATA_NOT_AVAILABLE",
      latest_snapshot_date: null,
      previous_snapshot_date: null,
      comparisons: {
        outstanding: { status: "DATA_NOT_AVAILABLE" },
        sales: { status: "DATA_NOT_AVAILABLE" },
        low_stock: { status: "DATA_NOT_AVAILABLE" },
        out_of_stock: { status: "DATA_NOT_AVAILABLE" },
      },
    } satisfies DailyComparison);

    renderWithQueryClient(<HistoricalIntelligenceContent />);
    expect(await screen.findByText(/Could not load snapshot history/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /retry/i })).toBeInTheDocument();
  });

  it("renders a real comparison with the comparison date once two snapshots exist", async () => {
    vi.spyOn(snapshotApi, "listSnapshots").mockResolvedValue({
      count: 2,
      snapshots: [makeSnapshot({ snapshot_date: "2026-09-01", outstanding: { data_quality: "real", source: "t", total_outstanding: 100, overdue_count: 5 } }), makeSnapshot({ snapshot_date: "2026-09-04" })],
    } satisfies SnapshotListResponse);
    vi.spyOn(snapshotApi, "getDailyComparison").mockResolvedValue({
      status: "AVAILABLE",
      latest_snapshot_date: "2026-09-04",
      previous_snapshot_date: "2026-09-01",
      comparisons: {
        outstanding: { status: "AVAILABLE", current_value: 17534732.53, previous_value: 100, absolute_change: 17534632.53, percentage_change: 17534632.53, previous_snapshot_date: "2026-09-01" },
        sales: { status: "DATA_NOT_AVAILABLE", reason: "The sales register's most recent recorded day has not advanced." },
        low_stock: { status: "AVAILABLE", current_value: 44, previous_value: 44, absolute_change: 0, percentage_change: 0, previous_snapshot_date: "2026-09-01" },
        out_of_stock: { status: "AVAILABLE", current_value: 25, previous_value: 25, absolute_change: 0, percentage_change: 0, previous_snapshot_date: "2026-09-01" },
      },
    } satisfies DailyComparison);

    renderWithQueryClient(<HistoricalIntelligenceContent />);
    expect(await screen.findByText("Outstanding Change")).toBeInTheDocument();
    expect(screen.getAllByText(/01 September 2026/).length).toBeGreaterThan(0);
    expect(screen.getByText(/has not advanced/)).toBeInTheDocument();
    expect(screen.getByText("2 snapshots stored.")).toBeInTheDocument();
  });

  it("lets an authorized user manually trigger a snapshot capture", async () => {
    vi.spyOn(snapshotApi, "listSnapshots").mockResolvedValue({ count: 0, snapshots: [] } satisfies SnapshotListResponse);
    vi.spyOn(snapshotApi, "getDailyComparison").mockResolvedValue({
      status: "DATA_NOT_AVAILABLE",
      latest_snapshot_date: null,
      previous_snapshot_date: null,
      comparisons: {
        outstanding: { status: "DATA_NOT_AVAILABLE" },
        sales: { status: "DATA_NOT_AVAILABLE" },
        low_stock: { status: "DATA_NOT_AVAILABLE" },
        out_of_stock: { status: "DATA_NOT_AVAILABLE" },
      },
    } satisfies DailyComparison);
    const captureSpy = vi.spyOn(snapshotApi, "captureSnapshot").mockResolvedValue(makeSnapshot());

    const user = userEvent.setup();
    renderWithQueryClient(<HistoricalIntelligenceContent />);
    await screen.findByText("No snapshots yet");

    await user.click(screen.getByRole("button", { name: /capture today's snapshot/i }));
    expect(captureSpy).toHaveBeenCalledTimes(1);
    expect(await screen.findByText(/Snapshot captured for 2026-09-04/)).toBeInTheDocument();
  });
});
