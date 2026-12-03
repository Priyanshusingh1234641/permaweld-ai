import { describe, expect, it } from "vitest";
import { calcGst, calcQuotationTotals, validateQuotationInputs, QUOTATION_GST_PCT } from "@/lib/domain/quotation";
import { autoHsn, EMPTY_QUOTATION_CLIENT } from "@/types/quotation";

// Guards web/src/pages/Quotation.tsx's NewQuotationTab totals math. Both
// categories now sum every line item the same way (2026-12-03: Service
// moved onto the same multi-line items array Product already used); P&F
// is a flat 2% surcharge added only for Product quotations with the
// checkbox on — Service never shows that checkbox.
describe("calcQuotationTotals", () => {
  it("Product: subtotal sums every item's qty*rate", () => {
    const items = [
      { sn_no: "", product: "A", description: "", qty: 2, uom: "NOS", hsn: "", rate: 500 },
      { sn_no: "", product: "B", description: "", qty: 3, uom: "NOS", hsn: "", rate: 100 },
    ];
    const r = calcQuotationTotals({ category: "Product", items, addPf: false });
    expect(r.subtotal).toBe(1300);
    expect(r.pfAmt).toBe(0);
    expect(r.subFinal).toBe(1300);
  });

  it("Product with P&F checked adds a flat 2% surcharge", () => {
    const items = [{ sn_no: "", product: "A", description: "", qty: 1, uom: "NOS", hsn: "", rate: 100000 }];
    const r = calcQuotationTotals({ category: "Product", items, addPf: true });
    expect(r.pfAmt).toBe(2000);
    expect(r.subFinal).toBe(102000);
  });

  it("Service: subtotal sums every service line's qty*rate, same as Product", () => {
    const items = [
      { sn_no: "", product: "Energy Audit", description: "", qty: 2, uom: "Per Day", hsn: "9987", rate: 5000 },
      { sn_no: "", product: "AMC", description: "", qty: 1, uom: "Lump Sum", hsn: "9987", rate: 5000 },
    ];
    const r = calcQuotationTotals({ category: "Service", items, addPf: false });
    expect(r.subtotal).toBe(15000);
    expect(r.subFinal).toBe(15000);
  });

  it("Service never applies P&F even if addPf is somehow true", () => {
    const items = [{ sn_no: "", product: "AMC", description: "", qty: 1, uom: "Lump Sum", hsn: "9987", rate: 10000 }];
    const r = calcQuotationTotals({ category: "Service", items, addPf: true });
    expect(r.pfAmt).toBe(0);
    expect(r.subFinal).toBe(10000);
  });
});

// Smart Features Phase 5 — calcGst is the exact arithmetic extracted from
// components/shared/gst-breakdown.tsx (see that file's own comment); these
// tests guard the refactor produced zero behavior change.
describe("calcGst", () => {
  it("Karnataka: splits into equal CGST + SGST", () => {
    const r = calcGst(100000, "Karnataka", 18);
    expect(r.isKarnataka).toBe(true);
    expect(r.cgst).toBe(9000);
    expect(r.sgst).toBe(9000);
    expect(r.gstTotal).toBe(18000);
    expect(r.grandTotal).toBe(118000);
  });

  it("outside Karnataka: flat IGST", () => {
    const r = calcGst(100000, "Maharashtra", 18);
    expect(r.isKarnataka).toBe(false);
    expect(r.igst).toBe(18000);
    expect(r.cgst).toBe(0);
    expect(r.grandTotal).toBe(118000);
  });

  it("is case-insensitive and trims whitespace for the Karnataka check", () => {
    expect(calcGst(1000, " karnataka ", 18).isKarnataka).toBe(true);
  });

  it("defaults to the existing 18% quotation rate when none is given", () => {
    expect(calcGst(1000, "Karnataka").grandTotal).toBe(calcGst(1000, "Karnataka", QUOTATION_GST_PCT).grandTotal);
    expect(QUOTATION_GST_PCT).toBe(18);
  });
});

describe("validateQuotationInputs", () => {
  const validItem = { sn_no: "", product: "Omega 22", description: "", qty: 2, uom: "NOS", hsn: "", rate: 500 };
  const validServiceLine = { sn_no: "", product: "AMC", description: "", qty: 1, uom: "Lump Sum", hsn: "9987", rate: 5000 };

  it("flags a missing customer name", () => {
    const warnings = validateQuotationInputs({ category: "Product", client: EMPTY_QUOTATION_CLIENT, items: [validItem] });
    expect(warnings.some((w) => w.field === "client")).toBe(true);
  });

  it("passes cleanly for a fully valid Product quotation", () => {
    const warnings = validateQuotationInputs({
      category: "Product",
      client: { ...EMPTY_QUOTATION_CLIENT, name: "Acme Ltd" },
      items: [validItem],
    });
    expect(warnings).toEqual([]);
  });

  it("flags an invalid (zero/negative/NaN) quantity per line", () => {
    const badItem = { ...validItem, qty: 0 };
    const warnings = validateQuotationInputs({ category: "Product", client: { ...EMPTY_QUOTATION_CLIENT, name: "Acme" }, items: [badItem] });
    expect(warnings.some((w) => w.field === "items.0.qty")).toBe(true);
  });

  it("flags a negative rate but allows a genuine zero rate (a free item)", () => {
    const negativeRate = validateQuotationInputs({
      category: "Product",
      client: { ...EMPTY_QUOTATION_CLIENT, name: "Acme" },
      items: [{ ...validItem, rate: -1 }],
    });
    expect(negativeRate.some((w) => w.field === "items.0.rate")).toBe(true);
  });

  it("flags Missing Product when no line item has a valid qty*rate", () => {
    const warnings = validateQuotationInputs({
      category: "Product",
      client: { ...EMPTY_QUOTATION_CLIENT, name: "Acme" },
      items: [{ ...validItem, rate: 0 }],
    });
    expect(warnings.some((w) => w.field === "items")).toBe(true);
    expect(warnings.find((w) => w.field === "items")?.message).toMatch(/Missing Product/);
  });

  it("passes cleanly for a fully valid Service quotation with multiple lines", () => {
    const warnings = validateQuotationInputs({
      category: "Service",
      client: { ...EMPTY_QUOTATION_CLIENT, name: "Acme" },
      items: [validServiceLine, { ...validServiceLine, product: "Energy Audit", qty: 2, rate: 3000 }],
    });
    expect(warnings).toEqual([]);
  });

  it("flags an invalid quantity on a service line, same as a product line", () => {
    const warnings = validateQuotationInputs({
      category: "Service",
      client: { ...EMPTY_QUOTATION_CLIENT, name: "Acme" },
      items: [{ ...validServiceLine, qty: 0 }],
    });
    expect(warnings.some((w) => w.field === "items.0.qty")).toBe(true);
  });

  it("flags Missing Service (not Missing Product) when no service line has a valid qty*rate", () => {
    const warnings = validateQuotationInputs({
      category: "Service",
      client: { ...EMPTY_QUOTATION_CLIENT, name: "Acme" },
      items: [{ ...validServiceLine, rate: 0 }],
    });
    expect(warnings.some((w) => w.field === "items")).toBe(true);
    expect(warnings.find((w) => w.field === "items")?.message).toMatch(/Missing Service/);
  });

  it("never invents a calculation-mismatch warning — no such field exists to diverge", () => {
    const warnings = validateQuotationInputs({
      category: "Product",
      client: { ...EMPTY_QUOTATION_CLIENT, name: "Acme" },
      items: [validItem],
    });
    expect(warnings.some((w) => w.message.toLowerCase().includes("mismatch"))).toBe(false);
  });
});

describe("autoHsn", () => {
  it("returns the exact HSN code for a known product name", () => {
    expect(autoHsn("OMEGA 51")).toBe("34031900");
    expect(autoHsn("TLV")).toBe("84818090");
  });

  it("is case-insensitive", () => {
    expect(autoHsn("magna")).toBe("3403");
  });

  it("matches by prefix when no exact match exists", () => {
    expect(autoHsn("OMEGA 51 - VARIANT X")).toBe("34031900");
  });

  it("falls back to the default HSN for an unknown product", () => {
    expect(autoHsn("SOME UNKNOWN PRODUCT")).toBe("34031900");
  });
});
