import { describe, expect, it } from "vitest";
import { classifyStockTableFreshness, daysSince } from "@/lib/domain/import-planning";

// Guards the honesty labeling required by BATCH4_COMPLETION_REPORT.md's
// Data Authority section — the SQLite `stock` table (data/permaweld.db)
// was confirmed live this session to be ~108 days stale (a single
// bulk-import timestamp shared by all 120 rows).
describe("daysSince", () => {
  it("computes whole days between a SQLite-style timestamp and now", () => {
    const tenDaysAgo = new Date(Date.now() - 10 * 24 * 60 * 60 * 1000);
    const asSqlite = `${tenDaysAgo.toISOString().slice(0, 10)} 12:00`;
    expect(daysSince(asSqlite)).toBeGreaterThanOrEqual(9);
    expect(daysSince(asSqlite)).toBeLessThanOrEqual(10);
  });

  it("returns null for an unparseable timestamp rather than throwing", () => {
    expect(daysSince("not-a-date")).toBeNull();
  });
});

describe("classifyStockTableFreshness", () => {
  it("classifies a null timestamp as STALE rather than assuming REAL", () => {
    expect(classifyStockTableFreshness(null)).toBe("STALE");
  });

  it("classifies data older than 7 days as STALE", () => {
    const old = new Date(Date.now() - 30 * 24 * 60 * 60 * 1000);
    expect(classifyStockTableFreshness(`${old.toISOString().slice(0, 10)} 00:00`)).toBe("STALE");
  });

  it("classifies data within 7 days as REAL", () => {
    const recent = new Date(Date.now() - 1 * 24 * 60 * 60 * 1000);
    expect(classifyStockTableFreshness(`${recent.toISOString().slice(0, 10)} 00:00`)).toBe("REAL");
  });

  it("classifies the currently-known-stale value (2026-05-19) as STALE", () => {
    // The exact figure confirmed live against data/permaweld.db this
    // session — a regression guard, not a hardcoded assumption about
    // "today": if the table is ever refreshed, this specific string
    // stops appearing from the API and this test becomes moot, not wrong.
    expect(classifyStockTableFreshness("2026-05-19 12:32")).toBe("STALE");
  });
});
