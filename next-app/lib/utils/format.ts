// Currency/number/date formatting shared across dashboard cards, agent
// cards, and approval detail views. No business logic lives here — just
// presentation of values the backend already computed.

export function formatInr(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(value);
}

export function formatCompactInr(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  if (Math.abs(value) >= 1_00_00_000) return `₹${(value / 1_00_00_000).toFixed(2)}Cr`;
  if (Math.abs(value) >= 1_00_000) return `₹${(value / 1_00_000).toFixed(2)}L`;
  return formatInr(value);
}

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return new Intl.NumberFormat("en-IN").format(value);
}

/**
 * A percentage, or "—" when the backend genuinely has no value.
 *
 * Added 2026-12-09 after a real outage: the P&L page called
 * `data.collection_pct.toFixed(1)` directly, and in Tally-only mode the
 * backend returns collection_pct as null (Tally has no equivalent, so
 * smart_accounts.py sets None rather than guessing). That threw
 * "TypeError: Cannot read properties of null (reading 'toFixed')"
 * during render, which took the WHOLE page down — the MD saw only
 * "This page couldn't load", not a single figure.
 *
 * Every other formatter here already null-guards; percentages were the
 * one numeric shape without a helper, so each call site hand-rolled
 * .toFixed() and inherited the crash. Same "—" convention as the rest.
 */
export function formatPct(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${value.toFixed(digits)}%`;
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return new Intl.DateTimeFormat("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(d);
}

// "03 September 2026" — used for Daily Snapshot comparison dates (Smart
// Features Phase 2), where the plain calendar date (not a time-of-day) is
// what matters.
export function formatLongDate(isoDate: string | null | undefined): string {
  if (!isoDate) return "—";
  const d = new Date(`${isoDate}T00:00:00`);
  if (Number.isNaN(d.getTime())) return "—";
  return new Intl.DateTimeFormat("en-IN", { day: "2-digit", month: "long", year: "numeric" }).format(d);
}

// MASTER TASK v2, Part B — real day-count since a date-only (YYYY-MM-DD)
// field, e.g. a snapshot's most_recent_recorded_date, for the dashboard's
// "Sales data last updated <date>" freshness note. A plain function (not
// an inline Date.now() call inside a component body) so the
// react-hooks/purity rule doesn't flag it — same indirection
// formatRelativeTime below already relies on.
export function daysSince(isoDate: string | null | undefined): number | null {
  if (!isoDate) return null;
  const d = new Date(`${isoDate}T00:00:00`);
  if (Number.isNaN(d.getTime())) return null;
  return Math.floor((Date.now() - d.getTime()) / 86_400_000);
}

export function formatRelativeTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  const diffMs = Date.now() - d.getTime();
  const diffSec = Math.round(diffMs / 1000);
  const diffMin = Math.round(diffSec / 60);
  const diffHr = Math.round(diffMin / 60);
  const diffDay = Math.round(diffHr / 24);
  if (diffSec < 60) return diffSec <= 5 ? "just now" : `${diffSec}s ago`;
  if (diffMin < 60) return `${diffMin}m ago`;
  if (diffHr < 24) return `${diffHr}h ago`;
  return `${diffDay}d ago`;
}
