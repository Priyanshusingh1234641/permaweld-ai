// Global period selector — pure date math, no backend round-trip needed
// to resolve a quick pick into explicit from/to dates. Fiscal year
// convention throughout this app: April-March (e.g. "2026-27" means
// 2026-04-01 to 2027-03-31) — same convention already used server-side
// (agent_core/analytics_store/query_metric.py's fiscal_year_bounds(),
// agent_core/analytics_store/business_overview.py's _current_fy_bounds()).

export type QuickPick = "this_month" | "last_month" | "this_fy" | "last_fy" | "custom";

export interface PeriodRange {
  from: string; // YYYY-MM-DD
  to: string; // YYYY-MM-DD
}

export interface PeriodSelection {
  quickPick: QuickPick;
  fiscalYear: string; // e.g. "2026-27" — the FY containing `range.to`
  range: PeriodRange;
  // Partial-period-safe comparison range — "same days last month" for
  // this_month, "same period last FY" for this_fy; null for last_month/
  // last_fy (already-complete periods compare to the FULL prior period)
  // is instead returned via `comparisonRange` populated with that whole
  // prior period, and null only for "custom" (no single well-defined
  // comparison for an arbitrary range).
  comparisonRange: PeriodRange | null;
  // True when `range` is still in progress (e.g. "this month" selected
  // on the 4th — only 4 days have actually elapsed) — the caller must
  // never compare a partial current period to a FULL prior one without
  // accounting for this.
  isPartialPeriod: boolean;
}

function pad2(n: number): string {
  return n < 10 ? `0${n}` : `${n}`;
}

export function toIsoDate(d: Date): string {
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
}

function startOfMonth(year: number, monthIndex0: number): Date {
  return new Date(year, monthIndex0, 1);
}

function endOfMonth(year: number, monthIndex0: number): Date {
  return new Date(year, monthIndex0 + 1, 0); // day 0 of next month = last day of this one
}

/** "2026-27" for any date in Apr 2026 - Mar 2027. */
export function getFiscalYearString(date: Date): string {
  const y = date.getFullYear();
  const startYear = date.getMonth() >= 3 ? y : y - 1; // getMonth() is 0-indexed; 3 = April
  return `${startYear}-${String((startYear + 1) % 100).padStart(2, "0")}`;
}

/** "2026-27" -> {from: "2026-04-01", to: "2027-03-31"}. */
export function getFiscalYearBounds(fiscalYear: string): PeriodRange {
  const startYear = Number(fiscalYear.split("-")[0]);
  return { from: `${startYear}-04-01`, to: `${startYear + 1}-03-31` };
}

function fiscalYearStartDate(fiscalYear: string): Date {
  const startYear = Number(fiscalYear.split("-")[0]);
  return new Date(startYear, 3, 1); // April 1
}

function previousFiscalYearString(fiscalYear: string): string {
  const startYear = Number(fiscalYear.split("-")[0]) - 1;
  return `${startYear}-${String((startYear + 1) % 100).padStart(2, "0")}`;
}

/** Days strictly between two dates (inclusive of both ends), e.g. same
 * day -> 1, consecutive days -> 2. */
function daysBetweenInclusive(from: Date, to: Date): number {
  const ms = to.getTime() - from.getTime();
  return Math.round(ms / (24 * 60 * 60 * 1000)) + 1;
}

function addDays(d: Date, days: number): Date {
  const copy = new Date(d);
  copy.setDate(copy.getDate() + days);
  return copy;
}

export function computeQuickPickRange(pick: QuickPick, today: Date, custom?: PeriodRange): PeriodSelection {
  if (pick === "custom") {
    if (!custom) throw new Error('computeQuickPickRange("custom", ...) requires a custom range');
    return {
      quickPick: "custom",
      fiscalYear: getFiscalYearString(new Date(custom.to)),
      range: custom,
      comparisonRange: null,
      isPartialPeriod: false,
    };
  }

  if (pick === "this_month") {
    const from = startOfMonth(today.getFullYear(), today.getMonth());
    const to = today; // MTD
    const naturalEnd = endOfMonth(today.getFullYear(), today.getMonth());
    const isPartial = toIsoDate(to) < toIsoDate(naturalEnd);

    // "Same days last month" — the same NUMBER of elapsed days, starting
    // from the 1st of the previous month, never the full previous month.
    const daysElapsed = daysBetweenInclusive(from, to);
    const prevMonthStart = startOfMonth(today.getFullYear(), today.getMonth() - 1);
    const comparisonTo = addDays(prevMonthStart, daysElapsed - 1);

    return {
      quickPick: "this_month",
      fiscalYear: getFiscalYearString(today),
      range: { from: toIsoDate(from), to: toIsoDate(to) },
      comparisonRange: { from: toIsoDate(prevMonthStart), to: toIsoDate(comparisonTo) },
      isPartialPeriod: isPartial,
    };
  }

  if (pick === "last_month") {
    const from = startOfMonth(today.getFullYear(), today.getMonth() - 1);
    const to = endOfMonth(today.getFullYear(), today.getMonth() - 1);
    // Comparison: the FULL month before that — both periods are
    // complete, so no partial-period adjustment is needed here.
    const comparisonFrom = startOfMonth(today.getFullYear(), today.getMonth() - 2);
    const comparisonTo = endOfMonth(today.getFullYear(), today.getMonth() - 2);

    return {
      quickPick: "last_month",
      fiscalYear: getFiscalYearString(from),
      range: { from: toIsoDate(from), to: toIsoDate(to) },
      comparisonRange: { from: toIsoDate(comparisonFrom), to: toIsoDate(comparisonTo) },
      isPartialPeriod: false,
    };
  }

  if (pick === "this_fy") {
    const fy = getFiscalYearString(today);
    const fyStart = fiscalYearStartDate(fy);
    const to = today; // FYTD
    const naturalEnd = new Date(getFiscalYearBounds(fy).to);
    const isPartial = toIsoDate(to) < toIsoDate(naturalEnd);

    // "Same period last FY" — same number of elapsed days from the
    // start of the previous FY, never the full previous FY.
    const daysElapsed = daysBetweenInclusive(fyStart, to);
    const prevFy = previousFiscalYearString(fy);
    const prevFyStart = fiscalYearStartDate(prevFy);
    const comparisonTo = addDays(prevFyStart, daysElapsed - 1);

    return {
      quickPick: "this_fy",
      fiscalYear: fy,
      range: { from: toIsoDate(fyStart), to: toIsoDate(to) },
      comparisonRange: { from: toIsoDate(prevFyStart), to: toIsoDate(comparisonTo) },
      isPartialPeriod: isPartial,
    };
  }

  // last_fy
  const currentFy = getFiscalYearString(today);
  const fy = previousFiscalYearString(currentFy);
  const bounds = getFiscalYearBounds(fy);
  const comparisonFy = previousFiscalYearString(fy);
  const comparisonBounds = getFiscalYearBounds(comparisonFy);

  return {
    quickPick: "last_fy",
    fiscalYear: fy,
    range: bounds,
    comparisonRange: comparisonBounds,
    isPartialPeriod: false,
  };
}

export const QUICK_PICK_LABELS: Record<QuickPick, string> = {
  this_month: "This month",
  last_month: "Last month",
  this_fy: "This FY",
  last_fy: "Last FY",
  custom: "Custom",
};
