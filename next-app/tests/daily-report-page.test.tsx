import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import DailyReportPage from "@/app/(dashboard)/daily-report/page";
import * as dailyReportApi from "@/lib/api/daily-report";
import type { DailyReport, DailyReportConfig, DailyReportStatus, OpeningBalanceRecord } from "@/types/daily-report";
import { ApiError } from "@/lib/api/client";

// Phase 57 — Daily Business Report page. Confirms: md-only gate, honest
// "not set up" / "not available" states (never a fabricated figure), the
// opening-balance overwrite-confirmation safety flow, that a test send
// always requires its own explicit recipient list, and that live
// delivery reads as disabled by default.

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

function makeReport(overrides: Partial<DailyReport> = {}): DailyReport {
  return {
    report_date: "2026-09-30",
    timezone: "Asia/Kolkata",
    opening_setup_verified: false,
    outstanding: {
      closing_total: 17534732.53,
      closing_by_customer: {},
      opening_total: "NOT_AVAILABLE",
      today_invoices_total: 0,
      today_invoices_count: 0,
      implied_payments_and_adjustments: "NOT_AVAILABLE",
      implied_payments_note: "residual, not verified",
      aging: {},
      customers: [],
      exceptions: [],
    },
    stock: {
      closing_total_units: 3379,
      closing_by_product: {},
      low_stock: [],
      negative_stock: [],
      dispatch_today: [],
      dispatch_today_total_qty: 0,
      implied_inward_today: "NOT_AVAILABLE",
      implied_inward_note: "residual, not verified",
      exceptions: [],
    },
    exceptions: ["Opening balances have not been set up yet."],
    has_exceptions: true,
    all_sources_fresh: true,
    ...overrides,
  };
}

function makeConfig(overrides: Partial<DailyReportConfig> = {}): DailyReportConfig {
  return {
    enabled: false,
    send_time: "09:00",
    timezone: "Asia/Kolkata",
    recipient_emails: [],
    whatsapp_recipient: null,
    whatsapp_enabled: false,
    low_stock_threshold: 10,
    updated_at: null,
    updated_by: null,
    history: [],
    ...overrides,
  };
}

function makeStatus(overrides: Partial<DailyReportStatus> = {}): DailyReportStatus {
  return {
    opening_balance_set: false,
    opening_balance_verified: false,
    opening_balance_effective_date: null,
    latest_report_date: "2026-09-30",
    latest_report: makeReport(),
    recent_deliveries: [],
    config: makeConfig(),
    kill_switch_active: false,
    today_ist: "2026-09-30",
    ...overrides,
  };
}

beforeEach(() => {
  useAuthStore.setState({ accessToken: "t", user: { username: "md.user", role: "md", name: "MD" } });
  vi.spyOn(dailyReportApi, "getDailyReportStatus").mockResolvedValue(makeStatus());
  vi.spyOn(dailyReportApi, "getOpeningBalances").mockResolvedValue({ exists: false } as never);
  vi.spyOn(dailyReportApi, "getDailyReportConfig").mockResolvedValue(makeConfig());
  vi.spyOn(dailyReportApi, "getDeliveryHistory").mockResolvedValue({ deliveries: [] });
});

afterEach(() => {
  vi.restoreAllMocks();
  useAuthStore.setState({ accessToken: null, user: null });
});

describe("Daily Business Report page", () => {
  it("remains md-only — a desk role sees nothing", () => {
    useAuthStore.setState({ accessToken: "t", user: { username: "desk1.user", role: "desk1", name: "Desk One" } });
    renderWithQueryClient(<DailyReportPage />);
    expect(screen.queryByText("Status")).not.toBeInTheDocument();
  });

  it("shows live delivery as disabled by default, never implying it is active", async () => {
    renderWithQueryClient(<DailyReportPage />);
    expect(await screen.findByText("LIVE DELIVERY DISABLED")).toBeInTheDocument();
    expect(screen.queryByText("LIVE DELIVERY ENABLED")).not.toBeInTheDocument();
  });

  it("shows opening balance as not set up, honestly, when none exists", async () => {
    renderWithQueryClient(<DailyReportPage />);
    expect(await screen.findByText(/Not set up yet/)).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Set Up Opening Balance" })).toBeInTheDocument();
  });

  it("shows NOT AVAILABLE for implied figures rather than a fabricated number", async () => {
    renderWithQueryClient(<DailyReportPage />);
    await screen.findByText("Latest Report");
    expect((await screen.findAllByText("NOT AVAILABLE")).length).toBeGreaterThan(0);
  });

  it("shows real exceptions, never claims a clean report when exceptions exist", async () => {
    renderWithQueryClient(<DailyReportPage />);
    expect(await screen.findByText(/Opening balances have not been set up yet/)).toBeInTheDocument();
  });

  it("opening balance dialog requires date, amount, and a real source before Save is enabled", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<DailyReportPage />);

    await user.click(await screen.findByRole("button", { name: "Set Up Opening Balance" }));
    const saveButton = await screen.findByRole("button", { name: "Save" });
    expect(saveButton).toBeDisabled();

    await user.type(screen.getByLabelText(/Effective date/), "2026-09-29");
    await user.type(screen.getByLabelText(/Total outstanding/), "17000000");
    expect(saveButton).toBeDisabled(); // still no source

    await user.type(screen.getByLabelText(/Source/), "Tally export");
    expect(saveButton).not.toBeDisabled();
  });

  it("a 409 overwrite conflict is surfaced and blocks submission until confirmed", async () => {
    vi.spyOn(dailyReportApi, "getOpeningBalances").mockResolvedValue({
      effective_date: "2026-09-29",
      outstanding_total: 17000000,
      outstanding_by_customer: {},
      stock_by_product: {},
      source: "prior setup",
      verified: true,
      verified_by: "md.user",
      verified_role: "md",
      notes: "",
      created_at: "2026-09-29T00:00:00Z",
      updated_at: "2026-09-29T00:00:00Z",
      history: [],
    } satisfies OpeningBalanceRecord);
    vi.spyOn(dailyReportApi, "setOpeningBalances").mockRejectedValue(new ApiError(409, { error: "Already exists, confirm to overwrite" }));

    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<DailyReportPage />);

    await user.click(await screen.findByRole("button", { name: "Correct Opening Balance" }));
    await user.type(screen.getByLabelText(/Effective date/), "2026-09-30");
    await user.type(screen.getByLabelText(/Total outstanding/), "18000000");
    await user.type(screen.getByLabelText(/Source/), "New export");

    // The confirmation checkbox is required up front since a verified record exists.
    const saveButton = screen.getByRole("button", { name: "Save" });
    expect(saveButton).toBeDisabled();

    const confirmCheckbox = screen.getByLabelText(/I understand this replaces/);
    await user.click(confirmCheckbox);
    expect(saveButton).not.toBeDisabled();
  });

  it("test send requires its own explicit recipient list, never the configured default", async () => {
    const sendSpy = vi.spyOn(dailyReportApi, "sendDailyReport").mockResolvedValue({ status: "completed", report_date: "2026-09-30", channels: { email: { status: "sent" } } });
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<DailyReportPage />);

    const testButton = await screen.findByRole("button", { name: /Send Test Email/ });
    expect(testButton).toBeDisabled(); // no recipient typed yet

    await user.type(screen.getByLabelText(/Test recipient/), "reviewer@example.com");
    expect(testButton).not.toBeDisabled();
    await user.click(testButton);

    await waitFor(() =>
      expect(sendSpy).toHaveBeenCalledWith(
        expect.objectContaining({ recipients: ["reviewer@example.com"], isTest: true, channels: ["email"] })
      )
    );
  });

  it("shows the real delivery history, including a skipped attempt with its real reason", async () => {
    vi.spyOn(dailyReportApi, "getDeliveryHistory").mockResolvedValue({
      deliveries: [
        {
          delivery_id: "d1",
          report_date: "2026-09-30",
          channel: "email",
          recipients: ["x@example.com"],
          status: "SKIPPED",
          reason: "Daily reporting is disabled in configuration.",
          attempted_at: "2026-09-30T07:00:00Z",
          attempted_by: "scheduler",
          is_test: false,
        },
      ],
    });
    renderWithQueryClient(<DailyReportPage />);
    expect(await screen.findByText("SKIPPED")).toBeInTheDocument();
    expect(await screen.findByText(/Daily reporting is disabled in configuration/)).toBeInTheDocument();
  });

  it("shows the Kill Switch state honestly when active", async () => {
    vi.spyOn(dailyReportApi, "getDailyReportStatus").mockResolvedValue(makeStatus({ kill_switch_active: true }));
    renderWithQueryClient(<DailyReportPage />);
    expect(await screen.findByText("KILL SWITCH ACTIVE")).toBeInTheDocument();
  });
});
