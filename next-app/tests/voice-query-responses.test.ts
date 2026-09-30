import { describe, expect, it } from "vitest";
import {
  buildDailySummaryResponse,
  buildFastMovingResponse,
  buildFollowUpPriorityResponse,
  buildNoMovementResponse,
  buildOutstandingResponse,
  buildQuotationIntelligenceResponse,
  buildSalesResponse,
  buildStockResponse,
  buildWhyPriorityResponse,
} from "@/lib/voice/query-responses";
import { toSpokenInr } from "@/lib/voice/speech-utils";
import type { OutstandingIntelligenceCurrent } from "@/types/outstanding-intelligence";
import type { StockIntelligenceCurrent } from "@/types/stock-intelligence";
import type { DailySummary, SalesResult } from "@/types/daily-summary";
import type { QuotationIntelligenceSummary } from "@/types/quotation";

// Smart Features Phase 6 — Data Authority Tests (Part 12 / Part 11). Every
// spoken response must be built ONLY from the real, already-authoritative
// API response shape — never a hardcoded figure, never a value pulled from
// a different (non-authoritative) source.
describe("voice query responses — data authority", () => {
  describe("buildOutstandingResponse (OutstandingAgent pipeline only)", () => {
    it("speaks the real total_outstanding from outstanding_agent_result.data.total_outstanding, never a hardcoded figure", () => {
      const data = {
        outstanding_agent_result: {
          data: { total_outstanding: { data_quality: "real", total_outstanding: 17534732.53 } },
        },
        alerts: [],
      } as unknown as OutstandingIntelligenceCurrent;
      const response = buildOutstandingResponse(data);
      expect(response).toContain(toSpokenInr(17534732.53));
      expect(response).not.toContain("2.45 crore");
      expect(response).not.toContain("17534732");
      expect(response).toMatch(/authoritative Outstanding Intelligence pipeline/i);
    });

    it("never fabricates a number when data_quality is not 'real'", () => {
      const data = {
        outstanding_agent_result: { data: { total_outstanding: { data_quality: undefined, total_outstanding: 999 } } },
        alerts: [],
      } as unknown as OutstandingIntelligenceCurrent;
      expect(buildOutstandingResponse(data)).toBe("Outstanding data is not available right now.");
    });

    it("never fabricates a number when total_outstanding is missing entirely", () => {
      const data = { outstanding_agent_result: { data: {} }, alerts: [] } as unknown as OutstandingIntelligenceCurrent;
      expect(buildOutstandingResponse(data)).toBe("Outstanding data is not available right now.");
    });

    it("mentions active alert count only when alerts exist, using real singular/plural grammar", () => {
      const base = { outstanding_agent_result: { data: { total_outstanding: { data_quality: "real", total_outstanding: 5_00_000 } } } };
      const withOneAlert = { ...base, alerts: [{ type: "x" }] } as unknown as OutstandingIntelligenceCurrent;
      const withNoAlerts = { ...base, alerts: [] } as unknown as OutstandingIntelligenceCurrent;
      expect(buildOutstandingResponse(withOneAlert)).toContain("1 active outstanding alert.");
      expect(buildOutstandingResponse(withNoAlerts)).not.toContain("alert");
    });
  });

  describe("buildStockResponse (Smart Stock Intelligence only)", () => {
    it("reports real health_summary counts, never a separately computed figure", () => {
      const data = {
        health_summary: { total_products: 40, healthy_products: 30, low_stock_products: 7, critical_stock_products: 3 },
        alerts: [{ type: "x" }, { type: "y" }],
      } as unknown as StockIntelligenceCurrent;
      const response = buildStockResponse(data);
      expect(response).toContain("Out of 40 products, 30 are healthy, 7 are low, and 3 are critical.");
      expect(response).toContain("2 stock alerts active.");
    });

    it("says no active alerts when the alert list is empty", () => {
      const data = {
        health_summary: { total_products: 10, healthy_products: 10, low_stock_products: 0, critical_stock_products: 0 },
        alerts: [],
      } as unknown as StockIntelligenceCurrent;
      expect(buildStockResponse(data)).toContain("No active stock alerts.");
    });

    it("reports data unavailable rather than fabricating stock health when total_products is 0", () => {
      const data = { health_summary: { total_products: 0 }, alerts: [] } as unknown as StockIntelligenceCurrent;
      expect(buildStockResponse(data)).toBe("Stock data is not available right now.");
    });
  });

  describe("buildDailySummaryResponse (reuses Phase 1's existing composed briefing, never a second calculation)", () => {
    it("joins the real briefing section lines verbatim, adding no new text", () => {
      const data = {
        briefing: {
          sections: {
            outstanding: ["Outstanding is stable at 1.75 crore."],
            stock: ["3 products are low on stock."],
            sales: ["Yesterday's revenue was 2.1 lakh."],
          },
        },
      } as unknown as DailySummary;
      expect(buildDailySummaryResponse(data)).toBe("Outstanding is stable at 1.75 crore. 3 products are low on stock. Yesterday's revenue was 2.1 lakh.");
    });

    it("reports unavailable when the briefing is missing entirely", () => {
      const data = {} as unknown as DailySummary;
      expect(buildDailySummaryResponse(data)).toBe("Today's business summary is not available right now.");
    });

    it("skips missing individual sections rather than inventing a placeholder line", () => {
      const data = { briefing: { sections: { outstanding: ["Outstanding ok."], stock: [], sales: undefined } } } as unknown as DailySummary;
      expect(buildDailySummaryResponse(data)).toBe("Outstanding ok.");
    });
  });

  describe("buildQuotationIntelligenceResponse (reuses Phase 5's existing counts, no invented discount/draft logic)", () => {
    it("reports the real total and duplicate count", () => {
      const data = {
        total_quotations: 128,
        possible_duplicates: { count: 2, groups: [] },
      } as unknown as QuotationIntelligenceSummary;
      expect(buildQuotationIntelligenceResponse(data)).toBe("There are 128 quotations on record. 2 possible duplicate quotations detected.");
    });

    it("uses correct singular grammar for exactly one duplicate", () => {
      const data = { total_quotations: 5, possible_duplicates: { count: 1, groups: [] } } as unknown as QuotationIntelligenceSummary;
      expect(buildQuotationIntelligenceResponse(data)).toBe("There are 5 quotations on record. 1 possible duplicate quotation detected.");
    });

    it("reports no duplicates honestly when count is 0", () => {
      const data = { total_quotations: 5, possible_duplicates: { count: 0, groups: [] } } as unknown as QuotationIntelligenceSummary;
      expect(buildQuotationIntelligenceResponse(data)).toBe("There are 5 quotations on record. No possible duplicate quotations detected.");
    });
  });

  describe("buildSalesResponse (Smart Features Phase 8 — reuses SalesIntelligenceAgent's real most_recent_day/findings, no new calculation)", () => {
    function makeSales(overrides: Partial<SalesResult> = {}): SalesResult {
      return {
        status: "success",
        summary: "ok",
        data: {},
        findings: [],
        recommendations: [],
        risk_level: "low",
        errors: [],
        most_recent_day: { data_quality: "real", date: "2026-09-04", is_today: false, revenue: 500000, transaction_count: 5, freshness_warning: null, note: null },
        ...overrides,
      };
    }

    it("speaks the real most_recent_day revenue, with the date rendered naturally (never a raw ISO string)", () => {
      expect(buildSalesResponse(makeSales())).toBe("Sales for 4 September 2026: approximately 5.00 lakh rupees.");
    });

    it("says 'Today's sales' when is_today is true", () => {
      expect(buildSalesResponse(makeSales({ most_recent_day: { ...makeSales().most_recent_day, is_today: true } }))).toMatch(/^Today's sales:/);
    });

    it("appends a real top finding message when one exists", () => {
      const sales = makeSales({ findings: [{ type: "monthly_revenue_drop", severity: "high", message: "Revenue dropped 22% month-over-month." }] });
      expect(buildSalesResponse(sales)).toContain("Revenue dropped 22% month-over-month.");
    });

    it("appends the real freshness warning when present", () => {
      const sales = makeSales({ most_recent_day: { ...makeSales().most_recent_day, freshness_warning: "No sales recorded in 45 days." } });
      expect(buildSalesResponse(sales)).toContain("No sales recorded in 45 days.");
    });

    it("returns an honest 'not available' message when data_quality is not real", () => {
      const sales = makeSales({ most_recent_day: { ...makeSales().most_recent_day, data_quality: undefined, revenue: undefined } });
      expect(buildSalesResponse(sales)).toBe("Sales data is not available right now.");
    });
  });
});

// Phase 12, Part 9 — Smart Voice Queries. Every response below is built
// only from fields the /stock-intelligence or /outstanding pages already
// fetch and render — no new calculation, no velocity_score, no invented
// risk ranking.
describe("buildFastMovingResponse / buildNoMovementResponse (reuse existing movement_classification)", () => {
  function makeProduct(overrides: Partial<StockIntelligenceCurrent["products"][number]> = {}): StockIntelligenceCurrent["products"][number] {
    return {
      product: "Omega 22",
      category: "OMEGA",
      unit: "5 KGS",
      current_stock: 65,
      opening_stock: 65,
      verified_dispatched_qty: 0,
      stock_status: "HEALTHY",
      movement_classification: "NORMAL",
      data_source: { current_stock: "REAL", opening_stock: "REAL", dispatched_qty: "REAL" },
      ...overrides,
    };
  }

  it("speaks real fast-moving product names, never a fabricated list", () => {
    const data = { products: [makeProduct({ product: "Omega 22", movement_classification: "FAST MOVING" }), makeProduct({ product: "CTRL Kit", movement_classification: "NORMAL" })] } as StockIntelligenceCurrent;
    const response = buildFastMovingResponse(data);
    expect(response).toContain("Omega 22");
    expect(response).not.toContain("CTRL Kit");
  });

  it("honestly reports none when no product is classified fast-moving", () => {
    const data = { products: [makeProduct({ movement_classification: "NORMAL" })] } as StockIntelligenceCurrent;
    expect(buildFastMovingResponse(data)).toBe("No products are currently classified as fast-moving.");
  });

  it("speaks real no-recent-movement product names with the existing coverage caveat", () => {
    const data = { products: [makeProduct({ product: "Omega 77", movement_classification: "NO RECENT MOVEMENT" })] } as StockIntelligenceCurrent;
    const response = buildNoMovementResponse(data);
    expect(response).toContain("Omega 77");
    expect(response).toMatch(/Dispatch Log/);
  });
});

describe("buildFollowUpPriorityResponse / buildWhyPriorityResponse (Voice Follow-Up Rule)", () => {
  function makeCustomer(overrides: Partial<OutstandingIntelligenceCurrent["customers"][number]> = {}): OutstandingIntelligenceCurrent["customers"][number] {
    return {
      collection_priority_rank: 1,
      client: "Acme Industries",
      total_outstanding: 500000,
      risk: "CRITICAL",
      risk_source: "test",
      aging: { "90-180 days": 500000 },
      overdue_days: 120,
      is_overdue: true,
      ...overrides,
    };
  }

  it("names the real top-priority customer and returns a matching context for follow-up", () => {
    const data = { customers: [makeCustomer({ client: "Acme Industries", collection_priority_rank: 1 }), makeCustomer({ client: "Beta Corp", risk: "LOW", collection_priority_rank: 2 })] } as OutstandingIntelligenceCurrent;
    const { text, context } = buildFollowUpPriorityResponse(data);
    expect(text).toContain("Acme Industries");
    expect(text).not.toContain("Beta Corp"); // LOW risk must not be surfaced as needing follow-up
    expect(context?.client).toBe("Acme Industries");
    expect(context?.risk).toBe("CRITICAL");
  });

  it("honestly reports no urgent customer when none are CRITICAL/HIGH", () => {
    const data = { customers: [makeCustomer({ risk: "LOW" })] } as OutstandingIntelligenceCurrent;
    const { text, context } = buildFollowUpPriorityResponse(data);
    expect(text).toBe("No customer currently needs urgent follow-up.");
    expect(context).toBeNull();
  });

  it("'why' explains using ONLY the already-fetched context — never fabricates", () => {
    const context = { client: "Acme Industries", risk: "CRITICAL", totalOutstanding: 500000, overdueDays: 120, aging: { "90-180 days": 500000 } };
    const response = buildWhyPriorityResponse(context);
    expect(response).toContain("Acme Industries");
    expect(response).toContain("CRITICAL");
    expect(response).toContain("120 days overdue");
  });

  it("'why' honestly declines to answer when no prior context exists", () => {
    expect(buildWhyPriorityResponse(null)).toMatch(/don't have a prior customer in context/);
  });
});

describe("toSpokenInr — Indian number formatting for voice", () => {
  it("formats crore-scale values as 'X.XX crore rupees'", () => {
    expect(toSpokenInr(17534732.53)).toBe("1.75 crore rupees");
  });

  it("formats lakh-scale values as 'X.XX lakh rupees'", () => {
    expect(toSpokenInr(250000)).toBe("2.50 lakh rupees");
  });

  it("formats small values as a plain rounded rupee count", () => {
    expect(toSpokenInr(4200)).toBe("4,200 rupees");
  });

  it("handles negative and non-finite values honestly", () => {
    expect(toSpokenInr(-100000)).toBe("negative 1.00 lakh rupees");
    expect(toSpokenInr(NaN)).toBe("an unknown amount");
  });
});
