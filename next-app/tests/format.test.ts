import { describe, expect, it } from "vitest";
import { formatCompactInr, formatDateTime, formatInr, formatNumber, formatRelativeTime } from "@/lib/utils/format";

describe("formatInr", () => {
  it("formats a whole rupee amount", () => {
    expect(formatInr(175000)).toMatch(/1,75,000/);
  });
  it("returns an em dash for null/undefined/NaN", () => {
    expect(formatInr(null)).toBe("—");
    expect(formatInr(undefined)).toBe("—");
    expect(formatInr(NaN)).toBe("—");
  });
});

describe("formatCompactInr", () => {
  it("formats crores", () => {
    expect(formatCompactInr(17534732.53)).toBe("₹1.75Cr");
  });
  it("formats lakhs", () => {
    expect(formatCompactInr(245000)).toBe("₹2.45L");
  });
  it("falls back to formatInr below a lakh", () => {
    expect(formatCompactInr(5000)).toMatch(/5,000/);
  });
});

describe("formatNumber", () => {
  it("formats with Indian grouping", () => {
    expect(formatNumber(1234567)).toBe("12,34,567");
  });
});

describe("formatDateTime / formatRelativeTime", () => {
  it("returns an em dash for missing input", () => {
    expect(formatDateTime(null)).toBe("—");
    expect(formatRelativeTime(undefined)).toBe("—");
  });
  it("returns an em dash for an invalid date string", () => {
    expect(formatDateTime("not-a-date")).toBe("—");
  });
  it("formats a recent timestamp as relative", () => {
    const now = new Date().toISOString();
    expect(formatRelativeTime(now)).toBe("just now");
  });
});
