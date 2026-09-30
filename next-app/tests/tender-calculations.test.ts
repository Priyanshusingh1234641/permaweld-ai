import { describe, expect, it } from "vitest";
import { calcTenderTotals } from "@/lib/domain/tender";

// Guards web/src/pages/Tender.tsx's NewTenderTab totals math: Service
// multiplies tender_value by no_audits, Product does not; GST is a flat
// 18% split CGST+SGST for Karnataka or IGST otherwise.
describe("calcTenderTotals", () => {
  it("Product: subtotal equals tender_value as-is", () => {
    const r = calcTenderTotals({ category: "Product", tender_value: 100000, state: "Karnataka" });
    expect(r.subtotal).toBe(100000);
    expect(r.gstAmount).toBe(18000);
    expect(r.grandTotal).toBe(118000);
    expect(r.gstType).toBe("CGST+SGST");
  });

  it("Service: subtotal multiplies tender_value by no_audits", () => {
    const r = calcTenderTotals({ category: "Service", tender_value: 10000, no_audits: "4", state: "Karnataka" });
    expect(r.subtotal).toBe(40000);
    expect(r.gstAmount).toBe(7200);
    expect(r.grandTotal).toBe(47200);
  });

  it("Service with no no_audits set defaults the multiplier to 1", () => {
    const r = calcTenderTotals({ category: "Service", tender_value: 5000, state: "Karnataka" });
    expect(r.subtotal).toBe(5000);
  });

  it("non-Karnataka state uses IGST, same total GST amount", () => {
    const r = calcTenderTotals({ category: "Product", tender_value: 100000, state: "Maharashtra" });
    expect(r.gstType).toBe("IGST");
    expect(r.gstAmount).toBe(18000);
    expect(r.grandTotal).toBe(118000);
  });

  it("is case/whitespace-insensitive when matching Karnataka", () => {
    const r = calcTenderTotals({ category: "Product", tender_value: 1000, state: "  karnataka  " });
    expect(r.gstType).toBe("CGST+SGST");
  });
});
