import { describe, expect, it } from "vitest";
import { sortedAgingEntries, sortedMonthEntries } from "@/lib/domain/accounts";

// Guards the display-ordering helpers used by the P&L/GST/Outstanding
// pages — the backend's `aging`/`monthly_*` dicts are plain objects with
// no guaranteed key order, and month labels are fiscal-month names
// ("April".."March"), not sortable alphabetically.
describe("sortedAgingEntries", () => {
  it("orders buckets by ascending day-range regardless of input key order", () => {
    const aging = { "180-360": 1, "0-30": 2, "60-90": 3, "30-60": 4 };
    expect(sortedAgingEntries(aging).map((e) => e.label)).toEqual(["0-30", "30-60", "60-90", "180-360"]);
  });

  it("omits buckets the backend did not return, rather than inventing a zero", () => {
    const aging = { "0-30": 100 };
    expect(sortedAgingEntries(aging)).toEqual([{ label: "0-30", value: 100 }]);
  });

  it("includes the 360+ critical bucket when present", () => {
    const aging = { "360+": 500, "0-30": 100 };
    expect(sortedAgingEntries(aging).map((e) => e.label)).toEqual(["0-30", "360+"]);
  });
});

describe("sortedMonthEntries", () => {
  it("orders fiscal months April-first, not alphabetically", () => {
    const monthly = { August: 3, April: 1, January: 4, June: 2 };
    expect(sortedMonthEntries(monthly).map((e) => e.month)).toEqual(["April", "June", "August", "January"]);
  });

  it("puts an unrecognized month label after all known months rather than dropping it", () => {
    const monthly = { April: 1, "Unknown Month": 99 };
    expect(sortedMonthEntries(monthly).map((e) => e.month)).toEqual(["April", "Unknown Month"]);
  });
});
