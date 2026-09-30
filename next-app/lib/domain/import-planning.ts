// Pure helpers for labeling the Import Planning page's SQLite-backed data
// honestly — see BATCH4_COMPLETION_REPORT.md's Data Authority section.
// The `stock` table (data/permaweld.db) was confirmed live this session
// to be a single bulk import (all rows share one `last_updated`
// timestamp), currently ~108 days old. A 7-day threshold is used to call
// data "STALE" rather than "REAL" — a deliberate, disclosed judgment call
// for what counts as current for inventory value data; the exact cutoff
// barely matters here since the real gap is over 100 days either way.
export function daysSince(timestamp: string): number | null {
  const parsed = new Date(timestamp.replace(" ", "T"));
  if (Number.isNaN(parsed.getTime())) return null;
  return Math.floor((Date.now() - parsed.getTime()) / (1000 * 60 * 60 * 24));
}

export function classifyStockTableFreshness(lastUpdated: string | null): "REAL" | "STALE" {
  if (!lastUpdated) return "STALE";
  const days = daysSince(lastUpdated);
  if (days === null) return "STALE";
  return days > 7 ? "STALE" : "REAL";
}
