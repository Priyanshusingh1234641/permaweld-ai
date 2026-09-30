import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import TallyConnectPage from "@/app/(dashboard)/tally-connect/page";
import * as tallyApi from "@/lib/api/tally-connect";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

// Tally AI Agent — confirms the new Tally Intelligence section stays
// md-only, shows real (never fabricated) status, and the AI query box
// only ever renders what the backend actually returned.

beforeEach(() => {
  useAuthStore.setState({ accessToken: "t", user: { username: "md.user", role: "md", name: "MD" } });
  vi.spyOn(tallyApi, "getTallyConnectStatus").mockResolvedValue({ connected: false, config: { host: "localhost", port: 9000 }, company_name: null });
  vi.spyOn(tallyApi, "getTallyIngestionStatus").mockResolvedValue({
    schedule: "30 5 * * *",
    status: { lastRun: null, lastSuccess: null, lastFailure: null, lastResult: null },
  });
  vi.spyOn(tallyApi, "getTallyDataQuality").mockResolvedValue({
    categories: {
      sales: { label: "Sales", status: "LIMITED", real_record_count: 0, reason: "Connector implemented, not yet live-verified." },
      customer_master: { label: "Customer Master", status: "NOT_AVAILABLE", real_record_count: 0, reason: "No dedicated master report exists." },
    },
    counts_by_status: { AVAILABLE: 0, LIMITED: 1, NOT_AVAILABLE: 1 },
  });
  vi.spyOn(tallyApi, "getTallyBusinessSummary").mockResolvedValue({
    status: "NOT_AVAILABLE",
    record_counts: { sales: 0, purchase: 0 },
    total_records: 0,
    last_sync_at: null,
    sync_run_count: 0,
    observed_canonical_customers: 0,
    earliest_transaction_date: null,
    latest_transaction_date: null,
  });
});

afterEach(() => {
  vi.restoreAllMocks();
  useAuthStore.setState({ accessToken: null, user: null });
});

describe("Tally Connect page — Tally AI Agent section", () => {
  it("is md-only — a desk role sees nothing", () => {
    useAuthStore.setState({ accessToken: "t", user: { username: "desk1.user", role: "desk1", name: "Desk One" } });
    renderWithQueryClient(<TallyConnectPage />);
    expect(screen.queryByText("Tally AI Agent")).not.toBeInTheDocument();
  });

  it("shows real per-category data quality — never AVAILABLE for a category with no real records", async () => {
    renderWithQueryClient(<TallyConnectPage />);
    expect(await screen.findByText("Data Quality by Category")).toBeInTheDocument();
    expect(await screen.findByText("LIMITED")).toBeInTheDocument();
    expect(await screen.findByText("NOT AVAILABLE")).toBeInTheDocument();
    expect(screen.queryByText("AVAILABLE")).not.toBeInTheDocument();
  });

  it("shows an honest NOT_AVAILABLE business summary when no real Tally data exists", async () => {
    renderWithQueryClient(<TallyConnectPage />);
    expect(await screen.findByText("Business Summary")).toBeInTheDocument();
    expect(await screen.findByText("NOT_AVAILABLE")).toBeInTheDocument();
  });

  it("asking a sample question renders only the real, grounded backend result — never a fabricated answer", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    const querySpy = vi.spyOn(tallyApi, "queryTallyAgent").mockResolvedValue({
      question: "Which customers purchased the most?",
      intent: "TOP_CUSTOMERS",
      role: "md",
      canonical_customer_id: null,
      answer: "No real Tally sales records have been ingested yet in this environment.",
      result: { status: "NOT_AVAILABLE", reason: "No real Tally sales records have been ingested yet in this environment.", customers: [] },
    });

    renderWithQueryClient(<TallyConnectPage />);
    await user.click(await screen.findByRole("button", { name: "Which customers purchased the most?" }));

    // The reason appears both as a plain-language line and inside the raw
    // JSON result dump — both are the real backend text, never invented.
    expect((await screen.findAllByText(/No real Tally sales records have been ingested yet/)).length).toBeGreaterThan(0);
    expect(querySpy).toHaveBeenCalledWith("Which customers purchased the most?", undefined);
  });

  it("never renders a churn/risk/probability label anywhere in the section", async () => {
    renderWithQueryClient(<TallyConnectPage />);
    await screen.findByText("Tally AI Agent");
    expect(screen.queryByText(/churn/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/risk score/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/probability/i)).not.toBeInTheDocument();
  });

  it("shows the real historical transaction date range once real Tally data exists", async () => {
    vi.spyOn(tallyApi, "getTallyBusinessSummary").mockResolvedValue({
      status: "OBSERVED",
      record_counts: { sales: 5, purchase: 0 },
      total_records: 5,
      last_sync_at: "2026-09-18T06:00:00Z",
      sync_run_count: 1,
      observed_canonical_customers: 2,
      earliest_transaction_date: "2026-01-01",
      latest_transaction_date: "2026-06-15",
    });
    renderWithQueryClient(<TallyConnectPage />);
    expect(await screen.findByText(/2026-01-01/)).toBeInTheDocument();
    expect(await screen.findByText(/2026-06-15/)).toBeInTheDocument();
    expect(screen.getByText(/latest available transaction date/)).toBeInTheDocument();
  });

  it("shows the concise natural-language answer prominently, built only from the real result", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    vi.spyOn(tallyApi, "queryTallyAgent").mockResolvedValue({
      question: "Give me a business summary.",
      intent: "BUSINESS_SUMMARY",
      role: "md",
      canonical_customer_id: null,
      answer: "11 real Tally record(s) across 3 categor(y/ies); last sync never.",
      result: { status: "OBSERVED", total_records: 11, record_counts: { sales: 11 }, last_sync_at: null },
    });

    renderWithQueryClient(<TallyConnectPage />);
    await user.click(await screen.findByRole("button", { name: "Give me a business summary." }));

    expect(await screen.findByText("11 real Tally record(s) across 3 categor(y/ies); last sync never.")).toBeInTheDocument();
  });
});
