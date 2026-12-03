import { describe, expect, it } from "vitest";
import {
  GST_RATES,
  amountInWords,
  computeTotals,
  isHomeState,
  lineTotal,
  money2,
  numberToIndianWords,
} from "@/lib/domain/portal-totals";

// lib/domain/portal-totals.ts is a deliberate mirror of
// agent_core/portal/{money,gst,states}.py — the backend recomputes
// everything on save, this only keeps the on-screen figures live. The two
// must never disagree, so the cases below are the SAME inputs and the SAME
// expected numbers as tests/test_portal_shared_rules.py.

describe("money2 — invoice rounding, not float rounding", () => {
  it("rounds half UP so an invoice shows 2.68, not 2.67", () => {
    // Math.round(2.675 * 100) / 100 is 2.67 in binary float.
    expect(money2(2.675)).toBe(2.68);
    expect(money2(0.125)).toBe(0.13);
    expect(money2(1.005)).toBe(1.01);
  });

  it("handles ordinary values, strings and blanks like the Python does", () => {
    expect(money2(1500)).toBe(1500);
    expect(money2("2500.456")).toBe(2500.46);
    expect(money2(null)).toBe(0);
    expect(money2(undefined)).toBe(0);
    expect(money2(0)).toBe(0);
    expect(money2(Number.NaN)).toBe(0);
  });

  it("rounds negatives away from zero, matching ROUND_HALF_UP", () => {
    expect(money2(-2.675)).toBe(-2.68);
  });
});

describe("amountInWords — Indian format", () => {
  it("matches the example from Mani's email", () => {
    expect(amountInWords(100000)).toBe("Rupees One Lakh Only");
  });

  it("groups in lakh and crore, never millions", () => {
    const cases: Record<number, string> = {
      0: "Rupees Zero Only",
      1: "Rupees One Only",
      19: "Rupees Nineteen Only",
      20: "Rupees Twenty Only",
      99: "Rupees Ninety Nine Only",
      100: "Rupees One Hundred Only",
      101: "Rupees One Hundred One Only",
      1000: "Rupees One Thousand Only",
      123456: "Rupees One Lakh Twenty Three Thousand Four Hundred Fifty Six Only",
      10000000: "Rupees One Crore Only",
      123456789:
        "Rupees Twelve Crore Thirty Four Lakh Fifty Six Thousand Seven Hundred Eighty Nine Only",
    };
    for (const [amount, expected] of Object.entries(cases)) {
      expect(amountInWords(Number(amount)), amount).toBe(expected);
    }
  });

  it("shows paise only when there are any", () => {
    expect(amountInWords(100)).toBe("Rupees One Hundred Only");
    expect(amountInWords(100.5)).toBe("Rupees One Hundred and Fifty Paise Only");
    expect(amountInWords(1180.05)).toBe("Rupees One Thousand One Hundred Eighty and Five Paise Only");
  });

  it("never disagrees with the rounded figure printed above it", () => {
    for (const raw of [2.675, 1234.567, 99999.994, 0.005]) {
      expect(amountInWords(raw), String(raw)).toBe(amountInWords(money2(raw)));
    }
  });

  it("labels a negative instead of silently dropping the sign", () => {
    expect(amountInWords(-500)).toMatch(/^Minus Rupees Five Hundred/);
  });

  it("numberToIndianWords is exported for reuse", () => {
    expect(numberToIndianWords(0)).toBe("Zero");
    expect(numberToIndianWords(100000)).toBe("One Lakh");
  });
});

describe("isHomeState", () => {
  it("is tolerant of case and spacing, like the Python", () => {
    expect(isHomeState("Karnataka")).toBe(true);
    expect(isHomeState("  karnataka ")).toBe(true);
    expect(isHomeState("Maharashtra")).toBe(false);
  });

  it("never treats an unknown state as home — that would under-collect tax", () => {
    for (const raw of ["", "Atlantis", "karnatka"]) {
      expect(isHomeState(raw), raw).toBe(false);
    }
  });
});

describe("computeTotals — the same numbers as the backend", () => {
  const ITEMS = [{ qty: 2, rate: 1000 }, { qty: 1, rate: 500 }]; // subtotal 2500

  it("Karnataka billing is CGST + SGST", () => {
    const t = computeTotals(ITEMS, { state: "Karnataka", gstRate: 18 });
    expect(t.gstType).toBe("CGST+SGST");
    expect([t.cgstRate, t.sgstRate]).toEqual([9, 9]);
    expect([t.cgstAmount, t.sgstAmount]).toEqual([225, 225]);
    expect(t.igstAmount).toBe(0);
    expect(t.gstAmount).toBe(450);
    expect(t.grandTotal).toBe(2950);
  });

  it("any other state is IGST", () => {
    const t = computeTotals(ITEMS, { state: "Maharashtra", gstRate: 18 });
    expect(t.gstType).toBe("IGST");
    expect(t.igstRate).toBe(18);
    expect(t.igstAmount).toBe(450);
    expect([t.cgstAmount, t.sgstAmount]).toEqual([0, 0]);
    expect(t.grandTotal).toBe(2950);
  });

  it("CGST + SGST always equals the GST amount, at every rate", () => {
    for (const rate of GST_RATES) {
      for (const items of [[{ qty: 1, rate: 333.33 }], [{ qty: 3, rate: 1.11 }], ITEMS]) {
        const t = computeTotals(items, { state: "Karnataka", gstRate: rate });
        expect(money2(t.cgstAmount + t.sgstAmount), `rate ${rate}`).toBe(t.gstAmount);
        expect(money2(t.subtotal + t.gstAmount), `rate ${rate}`).toBe(t.grandTotal);
      }
    }
  });

  it("the toggle off means no tax at all", () => {
    const t = computeTotals(ITEMS, { state: "Maharashtra", applyGst: false });
    expect(t.gstType).toBe("NONE");
    expect(t.gstAmount).toBe(0);
    expect(t.grandTotal).toBe(t.subtotal);
    expect(t.grandTotal).toBe(2500);
  });

  it("0% behaves like no tax but stays applied", () => {
    const t = computeTotals(ITEMS, { state: "Karnataka", gstRate: 0 });
    expect(t.gstAmount).toBe(0);
    expect(t.grandTotal).toBe(2500);
  });

  it("every rate in Mani's dropdown is accepted", () => {
    for (const rate of [0, 5, 12, 18, 28]) {
      expect(computeTotals(ITEMS, { state: "Karnataka", gstRate: rate }).gstRate).toBe(rate);
    }
  });

  it("per-line rounding sums to the subtotal", () => {
    const items = [{ qty: 3, rate: 33.333 }, { qty: 7, rate: 1.115 }];
    const t = computeTotals(items, { state: "Karnataka", gstRate: 18 });
    expect(money2(t.lineTotals.reduce((s, x) => s + x, 0))).toBe(t.subtotal);
  });

  it("no items is a clean zero, not NaN", () => {
    const t = computeTotals([], { state: "Karnataka", gstRate: 18 });
    expect([t.subtotal, t.gstAmount, t.grandTotal]).toEqual([0, 0, 0]);
    expect(t.grandTotalInWords).toBe("Rupees Zero Only");
  });

  it("blank quantities and rates do not poison the total", () => {
    const t = computeTotals([{ qty: null, rate: null }, { qty: 2, rate: 100 }], { state: "Karnataka", gstRate: 18 });
    expect(t.subtotal).toBe(200);
    expect(Number.isNaN(t.grandTotal)).toBe(false);
  });

  it("the words come back with the totals", () => {
    const t = computeTotals([{ qty: 1, rate: 100000 }], { state: "Karnataka", applyGst: false });
    expect(t.grandTotalInWords).toBe("Rupees One Lakh Only");
  });

  it("an unrecognised state falls to IGST, never to Karnataka", () => {
    expect(computeTotals(ITEMS, { state: "Atlantis", gstRate: 18 }).gstType).toBe("IGST");
  });

  it("lineTotal is exported and rounds like the rest", () => {
    expect(lineTotal(3, 33.333)).toBe(100);
    expect(lineTotal(null, 5)).toBe(0);
  });
});
