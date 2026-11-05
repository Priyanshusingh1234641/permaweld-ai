import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { AlertHistoryContent } from "@/app/(dashboard)/alert-history/page";
import * as alertHistoryApi from "@/lib/api/alert-history";
import type { AlertHistoryResponse, AlertLifecycleRecord } from "@/types/alert-lifecycle";

// Smart Features Phase 9 — Alert History page tests (Part 12). Every
// mocked response mirrors the real shape
// agent_core/alerts/alert_lifecycle_service.py::list_lifecycle_for_role()
// returns — this page renders it, it never computes anything itself.

function makeRecord(overrides: Partial<AlertLifecycleRecord> = {}): AlertLifecycleRecord {
  return {
    alert_id: "outstanding:clients_at_critical_risk:outstandingagent.findings",
    category: "outstanding",
    type: "clients_at_critical_risk",
    source: "OutstandingAgent.findings",
    severity: "HIGH",
    explanation: "2 client(s) classified CRITICAL risk.",
    first_seen_at: "2026-09-01T00:00:00Z",
    last_seen_at: "2026-09-05T00:00:00Z",
    status: "ACTIVE",
    history: [{ event: "first_seen", timestamp: "2026-09-01T00:00:00Z" }],
    acknowledgement_status: "ACTIVE",
    acknowledgement: null,
    ...overrides,
  };
}

function makeResponse(overrides: Partial<AlertHistoryResponse> = {}): AlertHistoryResponse {
  return {
    records: [makeRecord()],
    meta: { activation_date: "2026-09-01T00:00:00Z", last_run_at: "2026-09-05T07:00:00Z", run_count: 5 },
    observation_gaps: [],
    ...overrides,
  };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("AlertHistoryContent", () => {
  beforeEach(() => {
    vi.spyOn(alertHistoryApi, "getAlertHistory").mockResolvedValue(makeResponse());
  });

  it("shows a loading state before data resolves", () => {
    vi.spyOn(alertHistoryApi, "getAlertHistory").mockReturnValue(new Promise(() => {}));
    renderWithQueryClient(<AlertHistoryContent />);
    expect(screen.queryByText(/History Started On/)).not.toBeInTheDocument();
  });

  it("shows an error state with retry on failure", async () => {
    vi.spyOn(alertHistoryApi, "getAlertHistory").mockRejectedValue(new Error("down"));
    renderWithQueryClient(<AlertHistoryContent />);
    expect(await screen.findByText(/Could not load alert history/)).toBeInTheDocument();
  });

  it("shows the honest 'currently being collected' state on day one (activation_date null) — never fabricated prior history", async () => {
    vi.spyOn(alertHistoryApi, "getAlertHistory").mockResolvedValue(makeResponse({ meta: { activation_date: null, last_run_at: null, run_count: 0 } }));
    renderWithQueryClient(<AlertHistoryContent />);
    expect(await screen.findByText("History is currently being collected")).toBeInTheDocument();
  });

  it("shows the real activation date once history exists", async () => {
    renderWithQueryClient(<AlertHistoryContent />);
    expect(await screen.findByText(/History Started On/)).toBeInTheDocument();
  });

  it("shows an honest empty state when no records exist for the role's categories", async () => {
    vi.spyOn(alertHistoryApi, "getAlertHistory").mockResolvedValue(makeResponse({ records: [] }));
    renderWithQueryClient(<AlertHistoryContent />);
    expect(await screen.findByText("No alerts observed for your role's categories yet")).toBeInTheDocument();
  });

  it("renders an ACTIVE record under the Active section", async () => {
    renderWithQueryClient(<AlertHistoryContent />);
    expect(await screen.findByText("Active (1)")).toBeInTheDocument();
    expect(screen.getByText("2 client(s) classified CRITICAL risk.")).toBeInTheDocument();
  });

  it("renders a RESOLVED record under the Resolved section, not Active", async () => {
    vi.spyOn(alertHistoryApi, "getAlertHistory").mockResolvedValue(
      makeResponse({ records: [makeRecord({ status: "RESOLVED", history: [{ event: "first_seen", timestamp: "t1" }, { event: "resolved", timestamp: "t2" }] })] })
    );
    renderWithQueryClient(<AlertHistoryContent />);
    expect(await screen.findByText("Resolved (1)")).toBeInTheDocument();
    expect(screen.queryByText("Active (1)")).not.toBeInTheDocument();
  });

  it("renders an ACKNOWLEDGED record under Acknowledged, not Active", async () => {
    vi.spyOn(alertHistoryApi, "getAlertHistory").mockResolvedValue(
      makeResponse({
        records: [
          makeRecord({
            acknowledgement_status: "ACKNOWLEDGED",
            acknowledgement: { acknowledged_by: "priyanshu", role: "md", acknowledged_at: "2026-09-05T00:00:00Z" },
          }),
        ],
      })
    );
    renderWithQueryClient(<AlertHistoryContent />);
    expect(await screen.findByText("Acknowledged (1)")).toBeInTheDocument();
    expect(screen.getByText(/Acknowledged by priyanshu/)).toBeInTheDocument();
  });

  it("renders a genuinely reactivated record under Recently Reactivated", async () => {
    vi.spyOn(alertHistoryApi, "getAlertHistory").mockResolvedValue(
      makeResponse({
        records: [
          makeRecord({ history: [{ event: "first_seen", timestamp: "t1" }, { event: "resolved", timestamp: "t2" }, { event: "reactivated", timestamp: "t3" }] }),
        ],
      })
    );
    renderWithQueryClient(<AlertHistoryContent />);
    expect(await screen.findByText("Recently Reactivated (1)")).toBeInTheDocument();
  });

  it("shows an honest observation-gap notice when the backend reports one, never silently hiding it", async () => {
    vi.spyOn(alertHistoryApi, "getAlertHistory").mockResolvedValue(
      makeResponse({ observation_gaps: [{ gap_start: "2026-09-01T07:00:00Z", gap_end: "2026-09-02T20:00:00Z", missed_minutes: 2220 }] })
    );
    renderWithQueryClient(<AlertHistoryContent />);
    expect(await screen.findByText("Observation data incomplete")).toBeInTheDocument();
  });

  it("shows no gap notice when there are no real gaps", async () => {
    renderWithQueryClient(<AlertHistoryContent />);
    await screen.findByText(/History Started On/);
    expect(screen.queryByText("Observation data incomplete")).not.toBeInTheDocument();
  });

  it("category filter only exposes categories genuinely present in the data", async () => {
    renderWithQueryClient(<AlertHistoryContent />);
    await screen.findByText(/History Started On/);
    expect(screen.getByLabelText("Outstanding")).toBeInTheDocument();
    expect(screen.queryByLabelText("Stock")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Sales")).not.toBeInTheDocument();
  });

  it("unchecking a severity hides matching records", async () => {
    renderWithQueryClient(<AlertHistoryContent />);
    await screen.findByText("2 client(s) classified CRITICAL risk.");
    const user = userEvent.setup();
    await user.click(screen.getByRole("checkbox", { name: "HIGH" }));
    expect(screen.queryByText("2 client(s) classified CRITICAL risk.")).not.toBeInTheDocument();
    expect(screen.getByText("No records match these filters")).toBeInTheDocument();
  });

  it("the acknowledgement filter can isolate unacknowledged records", async () => {
    renderWithQueryClient(<AlertHistoryContent />);
    await screen.findByText("2 client(s) classified CRITICAL risk.");
    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText("Acknowledgement"), "acknowledged");
    expect(screen.queryByText("2 client(s) classified CRITICAL risk.")).not.toBeInTheDocument(); // it's unacknowledged
  });

  // MASTER TASK v3, Part 5 — real bug found and fixed: a persisted
  // data_accuracy lifecycle record (backend observer added in Part 2) was
  // silently dropped by this page's own category filter, since
  // LifecycleCategory/ALL_CATEGORIES never included it.
  it("a real data_accuracy record is shown, not silently dropped by the category filter", async () => {
    vi.spyOn(alertHistoryApi, "getAlertHistory").mockResolvedValue(
      makeResponse({
        records: [
          makeRecord({
            alert_id: "data_accuracy:sales_month_mismatch:2026-06",
            category: "data_accuracy",
            type: "sales_month_mismatch",
            source: "Data Accuracy Agent",
            explanation: "2026-06: app vs Tally mismatch.",
          }),
        ],
      })
    );
    renderWithQueryClient(<AlertHistoryContent />);
    expect(await screen.findByText("2026-06: app vs Tally mismatch.")).toBeInTheDocument();
    expect(screen.getAllByText("Data Accuracy").length).toBeGreaterThanOrEqual(1); // category filter label + record badge
  });
});
