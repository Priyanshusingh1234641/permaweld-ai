import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { SmartStockCalculatorCard } from "@/components/stock/smart-stock-calculator-card";
import * as smartStockApi from "@/lib/api/smart-stock";
import type { SmartStockItem, SmartStockPlan } from "@/types/smart-stock";

// MASTER TASK v3, Part 4 — Smart Stock Calculator frontend.

afterEach(() => {
  vi.restoreAllMocks();
});

function makeItem(overrides: Partial<SmartStockItem> = {}): SmartStockItem {
  return {
    product_name: "OMEGA 77",
    current_stock: 25,
    status: "CRITICAL",
    days_of_cover: 2.5,
    movement_classification: null,
    confidence: "HIGH",
    avg_daily_qty: 10,
    consumption_window_days: 90,
    distinct_sale_days_in_window: 10,
    lead_time_days: 14,
    lead_time_is_default: true,
    reorder_point: 140,
    reorder_qty: 415,
    pending_orders: { status: "DATA_NOT_AVAILABLE", reason: "Purchase/Sales Order vouchers are not ingested from Tally in this app." },
    seasonality: { status: "DATA_NOT_AVAILABLE", reason: "less than a year of real sales history for this item" },
    ...overrides,
  };
}

function makePlan(items: SmartStockItem[] = [makeItem()]): SmartStockPlan {
  return {
    status: "OK",
    data_as_of: "2026-10-09",
    service_item_count_excluded: 16,
    items,
    watch_count: items.filter((i) => i.status === "WATCH").length,
    critical_count: items.filter((i) => i.status === "CRITICAL").length,
    out_of_stock_count: items.filter((i) => i.status === "OUT_OF_STOCK").length,
  };
}

describe("SmartStockCalculatorCard", () => {
  it("shows an honest unavailable state when the plan has no data-as-of date", () => {
    renderWithQueryClient(<SmartStockCalculatorCard plan={{ status: "DATA_NOT_AVAILABLE", reason: "no Tally data-as-of date available", items: [] }} />);
    expect(screen.getByText("Smart Stock Calculator unavailable")).toBeInTheDocument();
    expect(screen.getByText("no Tally data-as-of date available")).toBeInTheDocument();
  });

  it("shows a healthy empty state when nothing needs attention", () => {
    renderWithQueryClient(<SmartStockCalculatorCard plan={makePlan([makeItem({ status: "OK" })])} />);
    expect(screen.getByText("No stock risk right now")).toBeInTheDocument();
  });

  it("renders a critical item's product, days of cover, and confidence", () => {
    renderWithQueryClient(<SmartStockCalculatorCard plan={makePlan()} />);
    expect(screen.getByText("OMEGA 77")).toBeInTheDocument();
    expect(screen.getByText("2.5")).toBeInTheDocument();
    expect(screen.getAllByText("HIGH").length).toBeGreaterThanOrEqual(1); // severity badge + confidence column
  });

  it("shows 'No recent movement' rather than a fabricated days-of-cover number", () => {
    const item = makeItem({ status: "WATCH", days_of_cover: null, avg_daily_qty: null, movement_classification: "NO RECENT MOVEMENT" });
    renderWithQueryClient(<SmartStockCalculatorCard plan={makePlan([item])} />);
    expect(screen.getByText("No recent movement")).toBeInTheDocument();
  });

  it("states the service-item exclusion and pending-order data limitation", () => {
    renderWithQueryClient(<SmartStockCalculatorCard plan={makePlan()} />);
    expect(screen.getByText(/16 service item\(s\) excluded/)).toBeInTheDocument();
    expect(screen.getByText(/not tracked in Tally by this app/)).toBeInTheDocument();
  });

  it("the alert-check button queues TEST MODE notifications and reports the result", async () => {
    const spy = vi.spyOn(smartStockApi, "triggerSmartStockAlertCheck").mockResolvedValue({
      status: "OK",
      data_as_of: "2026-10-09",
      queued: [{ dedupe_key: "OMEGA 77::CRITICAL", outbox_id: "abc", severity: "CRITICAL" }],
      skipped_duplicate: [],
    });
    renderWithQueryClient(<SmartStockCalculatorCard plan={makePlan()} />);

    await userEvent.click(screen.getByText("Run alert check now (TEST MODE)"));

    await waitFor(() => expect(spy).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(screen.getByText(/Queued 1 notification\(s\)/)).toBeInTheDocument());
  });
});
