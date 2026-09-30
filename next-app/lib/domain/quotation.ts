import type { QuotationClient, QuotationItem } from "@/types/quotation";

// Pure port of the subtotal/P&F math inside web/src/pages/Quotation.tsx's
// NewQuotationTab — kept separate for unit testing (see
// tests/quotation-calculations.test.ts). Service category uses a flat
// qty*rate; Product sums every line item; P&F (Packing & Forwarding) is a
// flat 2% surcharge, added only for Product quotations with the checkbox on.
export function calcQuotationTotals(input: {
  category: "Product" | "Service";
  items: QuotationItem[];
  svc: { qty: number; rate: number };
  addPf: boolean;
}) {
  const subtotal = input.category === "Service" ? input.svc.qty * input.svc.rate : input.items.reduce((s, i) => s + i.qty * i.rate, 0);
  const pfAmt = input.category === "Product" && input.addPf ? subtotal * 0.02 : 0;
  return { subtotal, pfAmt, subFinal: subtotal + pfAmt };
}

// The existing, unchanged 18% quotation GST rate — the exact number
// components/shared/gst-breakdown.tsx already hardcodes as its `gstPct`
// prop at every call site, and fastapi_service/routers/quotation.py's own
// POST /generate hardcodes as 0.18/0.09. Extracted to one named constant
// (Smart Features Phase 5) so nothing new ever needs to retype "18" — this
// does not change the rate, only names the existing one.
export const QUOTATION_GST_PCT = 18;

// Smart Features Phase 5 — extracted verbatim from
// components/shared/gst-breakdown.tsx's own inline arithmetic (that
// component now calls this function instead of inlining the math — same
// numbers, same Karnataka-vs-outside split, zero behavior change) so the
// computed grandTotal is also available to SmartQuotationPanel's
// duplicate-check and validation logic without a second calculation.
export function calcGst(value: number, state: string, gstPct: number = QUOTATION_GST_PCT) {
  const isKarnataka = state.trim().toLowerCase() === "karnataka";
  const halfPct = Math.round((gstPct / 2) * 10) / 10;

  if (isKarnataka) {
    const cgst = (value * halfPct) / 100;
    const sgst = (value * halfPct) / 100;
    const gstTotal = cgst + sgst;
    return { isKarnataka: true as const, cgst, sgst, igst: 0, gstTotal, grandTotal: value + gstTotal };
  }

  const igst = (value * gstPct) / 100;
  return { isKarnataka: false as const, cgst: 0, sgst: 0, igst, gstTotal: igst, grandTotal: value + igst };
}

export interface QuotationWarning {
  field: string;
  message: string;
}

// Smart Features Phase 5 — Live Calculation Validation / Smart Quotation
// Warnings. Only flags conditions the existing workflow can actually
// produce (invalid/negative/non-finite quantity or rate, a missing
// customer name, or zero total items) — it does not invent a
// "calculation mismatch" concept for fields this form has no way to make
// diverge (there is no separately-stored line total, subtotal, or grand
// total anywhere in this data model for qty*rate to disagree with — see
// QUOTATION_CALCULATION_RULES.md).
export function validateQuotationInputs(input: {
  category: "Product" | "Service";
  client: QuotationClient;
  items: QuotationItem[];
  svc: { qty: number; rate: number };
}): QuotationWarning[] {
  const warnings: QuotationWarning[] = [];

  if (!input.client.name.trim()) {
    warnings.push({ field: "client", message: "Missing Customer — enter a company name before generating." });
  }

  if (input.category === "Service") {
    if (!Number.isFinite(input.svc.qty) || input.svc.qty <= 0) {
      warnings.push({ field: "svc.qty", message: "Invalid Quantity — service quantity must be a positive number." });
    }
    if (!Number.isFinite(input.svc.rate) || input.svc.rate < 0) {
      warnings.push({ field: "svc.rate", message: "Invalid Rate — service rate cannot be negative." });
    }
  } else {
    input.items.forEach((item, idx) => {
      if (!Number.isFinite(item.qty) || item.qty <= 0) {
        warnings.push({ field: `items.${idx}.qty`, message: `Invalid Quantity on line ${idx + 1} (${item.product || "unnamed item"}).` });
      }
      if (!Number.isFinite(item.rate) || item.rate < 0) {
        warnings.push({ field: `items.${idx}.rate`, message: `Invalid Rate on line ${idx + 1} (${item.product || "unnamed item"}).` });
      }
    });
    const hasValidLine = input.items.some((i) => i.qty > 0 && i.rate > 0);
    if (!hasValidLine) {
      warnings.push({ field: "items", message: "Missing Product — add at least one item with a valid quantity and rate." });
    }
  }

  return warnings;
}
