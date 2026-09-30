import { toSpokenDate, toSpokenInr } from "./speech-utils";
import type { OutstandingIntelligenceCurrent } from "@/types/outstanding-intelligence";
import type { StockIntelligenceCurrent } from "@/types/stock-intelligence";
import type { DailySummary, SalesResult, TotalOutstanding } from "@/types/daily-summary";
import type { QuotationIntelligenceSummary } from "@/types/quotation";

// Smart Features Phase 6 — turns an already-fetched, already-authoritative
// API response into ONE short spoken/displayed sentence. Nothing here
// recomputes a business figure: every number is read directly off the
// response returned by the exact same endpoints Phases 1/3/4/5 already
// built and the existing pages already render. If the expected field is
// missing or not `data_quality: "real"`, the response says so honestly —
// it never falls back to a fabricated number.

export function buildOutstandingResponse(data: OutstandingIntelligenceCurrent): string {
  const total = data.outstanding_agent_result.data.total_outstanding as TotalOutstanding | undefined;
  if (!total || total.data_quality !== "real" || typeof total.total_outstanding !== "number") {
    return "Outstanding data is not available right now.";
  }
  const spoken = toSpokenInr(total.total_outstanding);
  const alertCount = data.alerts.length;
  const alertNote = alertCount > 0 ? ` There ${alertCount === 1 ? "is" : "are"} ${alertCount} active outstanding alert${alertCount === 1 ? "" : "s"}.` : "";
  return `The current outstanding amount is approximately ${spoken}, from the authoritative Outstanding Intelligence pipeline.${alertNote}`;
}

export function buildStockResponse(data: StockIntelligenceCurrent): string {
  const h = data.health_summary;
  if (!h || h.total_products === 0) {
    return "Stock data is not available right now.";
  }
  const alertCount = data.alerts.length;
  const alertNote = alertCount > 0 ? ` ${alertCount} stock alert${alertCount === 1 ? "" : "s"} active.` : " No active stock alerts.";
  return `Out of ${h.total_products} products, ${h.healthy_products} are healthy, ${h.low_stock_products} are low, and ${h.critical_stock_products} are critical.${alertNote}`;
}

// Reuses fastapi_service/services/daily_summary.py::build_daily_briefing()'s
// own already-composed lines (the exact deterministic text Phase 1 built
// and the Daily Business Intelligence card on /dashboard already shows) —
// this does not write a second summary sentence from raw fields.
export function buildDailySummaryResponse(data: DailySummary): string {
  const sections = data.briefing?.sections;
  if (!sections) return "Today's business summary is not available right now.";
  const parts = [sections.outstanding?.[0], sections.stock?.[0], sections.sales?.[0]].filter((line): line is string => Boolean(line));
  if (parts.length === 0) return "Today's business summary is not available right now.";
  return parts.join(" ");
}

// Smart Features Phase 8 Part 7 — "How are sales?" Speaks the real
// most_recent_day figure plus, if present, the single highest-priority
// SalesIntelligenceAgent finding — never a new sales calculation (see
// SALES_ALERT_RULES.md; the same findings/thresholds
// lib/domain/alert-center.ts::salesAlertsToUnified already reshapes for
// the Alert Center).
export function buildSalesResponse(sales: SalesResult): string {
  const day = sales.most_recent_day;
  if (day.data_quality !== "real" || typeof day.revenue !== "number") {
    return "Sales data is not available right now.";
  }
  const label = day.is_today ? "Today's sales" : `Sales for ${day.date ? toSpokenDate(day.date) : "the most recent recorded day"}`;
  const spoken = toSpokenInr(day.revenue);
  const topFinding = sales.findings[0]?.message;
  const freshnessNote = day.freshness_warning ? ` ${day.freshness_warning}` : "";
  const findingNote = topFinding ? ` ${topFinding}` : "";
  return `${label}: approximately ${spoken}.${findingNote}${freshnessNote}`;
}

// Phase 12, Part 9 — "Show fast-moving products" / "Which products have no
// recent movement?" Reuses the exact per-product movement_classification
// InventoryAgent/product_intelligence.py already computed for the
// /stock-intelligence page's Products tab — no new calculation, no
// velocity_score, nothing recomputed here.
export function buildFastMovingResponse(data: StockIntelligenceCurrent): string {
  const names = (data.products ?? []).filter((p) => p.movement_classification === "FAST MOVING").map((p) => p.product);
  if (names.length === 0) return "No products are currently classified as fast-moving.";
  const shown = names.slice(0, 5);
  const more = names.length > shown.length ? `, and ${names.length - shown.length} more` : "";
  return `${names.length} product${names.length === 1 ? " is" : "s are"} fast-moving: ${shown.join(", ")}${more}.`;
}

export function buildNoMovementResponse(data: StockIntelligenceCurrent): string {
  const names = (data.products ?? []).filter((p) => p.movement_classification === "NO RECENT MOVEMENT").map((p) => p.product);
  if (names.length === 0) return "No products are currently flagged with no recent movement.";
  const shown = names.slice(0, 5);
  const more = names.length > shown.length ? `, and ${names.length - shown.length} more` : "";
  return `${names.length} product${names.length === 1 ? " has" : "s have"} no recent recorded movement: ${shown.join(", ")}${more}. This reflects the Dispatch Log's own limited coverage window, not proof of zero real-world demand.`;
}

// Phase 12, Part 9 — "Who should I follow up with today?" / Voice
// Follow-Up Rule's "Why?" example. Reuses OutstandingAgent's existing
// collection-priority ranking (customers[], already sorted by
// collection_priority_rank) — no new ranking or risk score. Returns both
// the spoken text and the structured top customer, so a following "why"
// question can answer using ONLY these already-fetched real fields
// (never re-fetched, never invented).
export interface FollowUpPriorityContext {
  client: string;
  risk: string;
  totalOutstanding: number;
  overdueDays: number | null;
  aging: Record<string, number>;
}

export function buildFollowUpPriorityResponse(data: OutstandingIntelligenceCurrent): { text: string; context: FollowUpPriorityContext | null } {
  const priority = [...(data.customers ?? [])]
    .filter((c) => c.risk === "CRITICAL" || c.risk === "HIGH")
    .sort((a, b) => a.collection_priority_rank - b.collection_priority_rank);

  if (priority.length === 0) {
    return { text: "No customer currently needs urgent follow-up.", context: null };
  }
  const top = priority[0];
  const spokenAmount = toSpokenInr(top.total_outstanding);
  const names = priority.slice(0, 3).map((c) => c.client);
  return {
    text: `Follow up with ${names.join(", ")} first — ${top.client} is the highest priority, classified ${top.risk} risk with ${spokenAmount} outstanding.`,
    context: { client: top.client, risk: top.risk, totalOutstanding: top.total_outstanding, overdueDays: top.overdue_days, aging: top.aging },
  };
}

// Voice Follow-Up Rule — "Why?" may ONLY explain using the already-fetched
// context above (overdue amount, ageing, risk classification, existing
// priority rule) from the immediately preceding follow_up_priority query.
// Never fabricates, never re-fetches, never answers if no context exists.
export function buildWhyPriorityResponse(context: FollowUpPriorityContext | null): string {
  if (!context) return "I don't have a prior customer in context. Ask \"who should I follow up with today\" first.";
  const spokenAmount = toSpokenInr(context.totalOutstanding);
  const overdueNote = context.overdueDays != null ? ` and is ${context.overdueDays} days overdue` : "";
  const agingEntries = Object.entries(context.aging).filter(([, v]) => v > 0);
  const agingNote = agingEntries.length > 0 ? ` Aging breakdown: ${agingEntries.map(([bucket, v]) => `${bucket}: ${toSpokenInr(v)}`).join(", ")}.` : "";
  return `${context.client} is classified ${context.risk} risk with ${spokenAmount} outstanding${overdueNote}, per OutstandingAgent's existing aging-bucket and amount-threshold rule.${agingNote}`;
}

export function buildQuotationIntelligenceResponse(data: QuotationIntelligenceSummary): string {
  const duplicateCount = data.possible_duplicates.count;
  const duplicateNote =
    duplicateCount > 0
      ? `${duplicateCount} possible duplicate quotation${duplicateCount === 1 ? "" : "s"} detected.`
      : "No possible duplicate quotations detected.";
  return `There are ${data.total_quotations} quotations on record. ${duplicateNote}`;
}
