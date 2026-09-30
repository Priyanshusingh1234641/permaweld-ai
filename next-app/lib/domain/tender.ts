// Pure port of the totals math inside web/src/pages/Tender.tsx's
// NewTenderTab — kept separate from the component so the calculation is
// unit-testable without rendering (see tests/tender-calculations.test.ts).
// Service category multiplies tender_value by no_audits; Product does not.
// GST is always a flat 18%, split CGST+SGST for Karnataka or IGST otherwise
// — same rule GstBreakdown uses everywhere else, never re-derived.
export function calcTenderTotals(form: { category: string; tender_value: number; no_audits?: string; state: string }) {
  const noAuditsNum = Number(form.no_audits) || 1;
  const subtotal = form.category === "Service" ? form.tender_value * noAuditsNum : form.tender_value;
  const isKarnataka = form.state.trim().toLowerCase() === "karnataka";
  const gstAmount = subtotal * 0.18;
  const grandTotal = subtotal + gstAmount;
  const gstType = isKarnataka ? "CGST+SGST" : "IGST";
  return { subtotal, gstAmount, grandTotal, gstType };
}
