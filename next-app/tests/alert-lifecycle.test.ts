import { describe, expect, it } from "vitest";
import {
  buildAlertHistorySpokenSummary,
  countReactivations,
  daysActive,
  longestActiveFirst,
  mostRepeatedFirst,
  recentlyReactivated,
  recentlyResolved,
  wasRecentlyReactivated,
} from "@/lib/domain/alert-lifecycle";
import type { AlertLifecycleRecord } from "@/types/alert-lifecycle";

// Smart Features Phase 9 — Alert Lifecycle Intelligence (Part C). Every
// function is a plain, literal computation over real persisted
// timestamps/counts — no invented scoring formula.

function makeRecord(overrides: Partial<AlertLifecycleRecord> = {}): AlertLifecycleRecord {
  return {
    alert_id: "outstanding:x:y",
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

describe("daysActive", () => {
  it("computes real elapsed days from first_seen_at to now", () => {
    const record = makeRecord({ first_seen_at: "2026-09-01T00:00:00Z" });
    const now = new Date("2026-09-06T00:00:00Z");
    expect(daysActive(record, now)).toBeCloseTo(5, 5);
  });

  it("never returns a negative value", () => {
    const record = makeRecord({ first_seen_at: "2026-09-10T00:00:00Z" });
    const now = new Date("2026-09-06T00:00:00Z");
    expect(daysActive(record, now)).toBe(0);
  });
});

describe("countReactivations", () => {
  it("counts only genuine 'reactivated' history events", () => {
    const record = makeRecord({
      history: [
        { event: "first_seen", timestamp: "t1" },
        { event: "resolved", timestamp: "t2" },
        { event: "reactivated", timestamp: "t3" },
        { event: "resolved", timestamp: "t4" },
        { event: "reactivated", timestamp: "t5" },
      ],
    });
    expect(countReactivations(record)).toBe(2);
  });

  it("returns 0 for a record that never reactivated", () => {
    expect(countReactivations(makeRecord())).toBe(0);
  });
});

describe("longestActiveFirst", () => {
  it("sorts only ACTIVE records, oldest first_seen_at first", () => {
    const a = makeRecord({ alert_id: "a", status: "ACTIVE", first_seen_at: "2026-09-03T00:00:00Z" });
    const b = makeRecord({ alert_id: "b", status: "ACTIVE", first_seen_at: "2026-09-01T00:00:00Z" });
    const resolved = makeRecord({ alert_id: "c", status: "RESOLVED", first_seen_at: "2026-08-01T00:00:00Z" });
    const sorted = longestActiveFirst([a, b, resolved]);
    expect(sorted.map((r) => r.alert_id)).toEqual(["b", "a"]);
  });

  it("returns an empty array when nothing is active", () => {
    expect(longestActiveFirst([makeRecord({ status: "RESOLVED" })])).toEqual([]);
  });
});

describe("mostRepeatedFirst", () => {
  it("only includes records with at least one genuine reactivation, most-repeated first", () => {
    const never = makeRecord({ alert_id: "never", history: [{ event: "first_seen", timestamp: "t1" }] });
    const once = makeRecord({ alert_id: "once", history: [{ event: "first_seen", timestamp: "t1" }, { event: "reactivated", timestamp: "t2" }] });
    const twice = makeRecord({
      alert_id: "twice",
      history: [
        { event: "first_seen", timestamp: "t1" },
        { event: "reactivated", timestamp: "t2" },
        { event: "reactivated", timestamp: "t3" },
      ],
    });
    const result = mostRepeatedFirst([never, once, twice]);
    expect(result.map((r) => r.record.alert_id)).toEqual(["twice", "once"]);
    expect(result[0].reactivations).toBe(2);
  });

  it("returns an empty array when nothing has ever reactivated — never a fabricated ranking", () => {
    expect(mostRepeatedFirst([makeRecord()])).toEqual([]);
  });
});

describe("recentlyResolved", () => {
  it("includes a RESOLVED record whose own resolved event falls within the window", () => {
    const record = makeRecord({
      status: "RESOLVED",
      history: [{ event: "first_seen", timestamp: "2026-09-01T00:00:00Z" }, { event: "resolved", timestamp: "2026-09-05T00:00:00Z" }],
    });
    const now = new Date("2026-09-06T00:00:00Z");
    expect(recentlyResolved([record], 48, now)).toHaveLength(1);
  });

  it("excludes a RESOLVED record whose resolution is outside the window", () => {
    const record = makeRecord({
      status: "RESOLVED",
      history: [{ event: "first_seen", timestamp: "2026-08-01T00:00:00Z" }, { event: "resolved", timestamp: "2026-08-02T00:00:00Z" }],
    });
    const now = new Date("2026-09-06T00:00:00Z");
    expect(recentlyResolved([record], 48, now)).toHaveLength(0);
  });

  it("never includes an ACTIVE record", () => {
    expect(recentlyResolved([makeRecord({ status: "ACTIVE" })], 24 * 365)).toHaveLength(0);
  });
});

describe("wasRecentlyReactivated / recentlyReactivated", () => {
  it("is true only when the MOST RECENT history event is 'reactivated'", () => {
    const reactivated = makeRecord({ history: [{ event: "first_seen", timestamp: "t1" }, { event: "resolved", timestamp: "t2" }, { event: "reactivated", timestamp: "t3" }] });
    const resolvedAfter = makeRecord({ history: [{ event: "reactivated", timestamp: "t1" }, { event: "resolved", timestamp: "t2" }] });
    expect(wasRecentlyReactivated(reactivated)).toBe(true);
    expect(wasRecentlyReactivated(resolvedAfter)).toBe(false);
    expect(recentlyReactivated([reactivated, resolvedAfter])).toEqual([reactivated]);
  });
});

describe("buildAlertHistorySpokenSummary", () => {
  it("speaks the honest 'still being collected' message before activation", () => {
    expect(buildAlertHistorySpokenSummary({ records: [], meta: { activation_date: null } })).toMatch(/still being collected/);
  });

  it("speaks real counts — active, longest-active, resolved-recently, reappearing", () => {
    const longest = makeRecord({ alert_id: "a", status: "ACTIVE", first_seen_at: "2026-08-01T00:00:00Z" });
    const resolved = makeRecord({
      alert_id: "b",
      status: "RESOLVED",
      history: [{ event: "first_seen", timestamp: "2026-09-01T00:00:00Z" }, { event: "resolved", timestamp: new Date().toISOString() }],
    });
    const summary = buildAlertHistorySpokenSummary({ records: [longest, resolved], meta: { activation_date: "2026-08-01T00:00:00Z" } });
    expect(summary).toContain("1 active alert");
    expect(summary).toContain("longest-active");
    expect(summary).toContain("resolved in the last 7 days");
  });

  it("never mentions reappearing alerts when none have genuinely reactivated", () => {
    const summary = buildAlertHistorySpokenSummary({ records: [makeRecord()], meta: { activation_date: "2026-08-01T00:00:00Z" } });
    expect(summary).not.toContain("reappeared");
  });
});
