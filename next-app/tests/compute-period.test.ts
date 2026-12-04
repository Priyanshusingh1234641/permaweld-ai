import { describe, expect, it } from "vitest";
import {
  computeQuickPickRange,
  getFiscalYearBounds,
  getFiscalYearString,
  toIsoDate,
} from "@/lib/period/compute-period";

describe("getFiscalYearString", () => {
  it("April onward belongs to the FY starting that same year", () => {
    expect(getFiscalYearString(new Date(2026, 3, 1))).toBe("2026-27"); // Apr 1 2026
    expect(getFiscalYearString(new Date(2026, 11, 4))).toBe("2026-27"); // Dec 4 2026
  });

  it("Jan-March belongs to the FY that started the PREVIOUS calendar year", () => {
    expect(getFiscalYearString(new Date(2027, 0, 15))).toBe("2026-27"); // Jan 15 2027
    expect(getFiscalYearString(new Date(2027, 2, 31))).toBe("2026-27"); // Mar 31 2027
  });
});

describe("getFiscalYearBounds", () => {
  it('"2026-27" -> 2026-04-01 .. 2027-03-31', () => {
    expect(getFiscalYearBounds("2026-27")).toEqual({ from: "2026-04-01", to: "2027-03-31" });
  });
});

describe("computeQuickPickRange — this_month", () => {
  it("MTD range is the 1st of the month through today, flagged partial mid-month", () => {
    const today = new Date(2026, 11, 4); // Dec 4 2026
    const result = computeQuickPickRange("this_month", today);
    expect(result.range).toEqual({ from: "2026-12-01", to: "2026-12-04" });
    expect(result.isPartialPeriod).toBe(true);
    expect(result.fiscalYear).toBe("2026-27");
  });

  it("comparison is the SAME number of elapsed days last month, never the full prior month", () => {
    const today = new Date(2026, 11, 4); // Dec 4 2026 — 4 days elapsed
    const result = computeQuickPickRange("this_month", today);
    expect(result.comparisonRange).toEqual({ from: "2026-11-01", to: "2026-11-04" });
  });

  it("not flagged partial when today is the last day of the month", () => {
    const today = new Date(2026, 10, 30); // Nov 30 2026 (30 days in Nov)
    const result = computeQuickPickRange("this_month", today);
    expect(result.isPartialPeriod).toBe(false);
  });

  it("rolls back across a year boundary (January compares to December)", () => {
    const today = new Date(2027, 0, 5); // Jan 5 2027
    const result = computeQuickPickRange("this_month", today);
    expect(result.range).toEqual({ from: "2027-01-01", to: "2027-01-05" });
    expect(result.comparisonRange).toEqual({ from: "2026-12-01", to: "2026-12-05" });
  });
});

describe("computeQuickPickRange — last_month", () => {
  it("is the FULL previous calendar month, never partial", () => {
    const today = new Date(2026, 11, 4); // Dec 4 2026
    const result = computeQuickPickRange("last_month", today);
    expect(result.range).toEqual({ from: "2026-11-01", to: "2026-11-30" });
    expect(result.isPartialPeriod).toBe(false);
  });

  it("compares to the FULL month before that (both complete, no day-limiting)", () => {
    const today = new Date(2026, 11, 4); // Dec 4 2026 -> last_month = Nov, comparison = Oct
    const result = computeQuickPickRange("last_month", today);
    expect(result.comparisonRange).toEqual({ from: "2026-10-01", to: "2026-10-31" });
  });
});

describe("computeQuickPickRange — this_fy", () => {
  it("FYTD range is FY-start through today, flagged partial", () => {
    const today = new Date(2026, 11, 4); // Dec 4 2026, FY 2026-27 started Apr 1
    const result = computeQuickPickRange("this_fy", today);
    expect(result.range).toEqual({ from: "2026-04-01", to: "2026-12-04" });
    expect(result.isPartialPeriod).toBe(true);
    expect(result.fiscalYear).toBe("2026-27");
  });

  it("comparison is the SAME elapsed days into last FY, never the full prior FY", () => {
    const today = new Date(2026, 11, 4); // 248 days into FY 2026-27 (Apr 1 - Dec 4 inclusive)
    const result = computeQuickPickRange("this_fy", today);
    const expectedDays = Math.round((today.getTime() - new Date(2026, 3, 1).getTime()) / 86_400_000) + 1;
    const expectedComparisonTo = new Date(2025, 3, 1);
    expectedComparisonTo.setDate(expectedComparisonTo.getDate() + expectedDays - 1);
    expect(result.comparisonRange?.from).toBe("2025-04-01");
    expect(result.comparisonRange?.to).toBe(toIsoDate(expectedComparisonTo));
  });

  it("not flagged partial on the very last day of the FY", () => {
    const today = new Date(2027, 2, 31); // Mar 31 2027 — last day of FY 2026-27
    const result = computeQuickPickRange("this_fy", today);
    expect(result.isPartialPeriod).toBe(false);
  });
});

describe("computeQuickPickRange — last_fy", () => {
  it("is the FULL previous fiscal year, never partial", () => {
    const today = new Date(2026, 11, 4); // currently in FY 2026-27
    const result = computeQuickPickRange("last_fy", today);
    expect(result.range).toEqual({ from: "2025-04-01", to: "2026-03-31" });
    expect(result.fiscalYear).toBe("2025-26");
    expect(result.isPartialPeriod).toBe(false);
  });

  it("compares to the FULL fiscal year before that", () => {
    const today = new Date(2026, 11, 4);
    const result = computeQuickPickRange("last_fy", today);
    expect(result.comparisonRange).toEqual({ from: "2024-04-01", to: "2025-03-31" });
  });
});

describe("computeQuickPickRange — custom", () => {
  it("passes the given range through unchanged with no comparison range", () => {
    const custom = { from: "2026-06-01", to: "2026-06-15" };
    const result = computeQuickPickRange("custom", new Date(2026, 11, 4), custom);
    expect(result.range).toEqual(custom);
    expect(result.comparisonRange).toBeNull();
    expect(result.isPartialPeriod).toBe(false);
  });

  it("throws if custom is requested without a range — never silently falls back", () => {
    expect(() => computeQuickPickRange("custom", new Date(2026, 11, 4))).toThrow();
  });
});
