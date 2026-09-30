import { describe, expect, it } from "vitest";
import { isLowStock } from "@/lib/domain/invoices";

// Guards web/src/pages/Invoices.tsx's inline low-stock check:
// `item.stock > 0 && item.qty > item.stock`, only evaluated once a real
// stock figure has been looked up.
describe("isLowStock", () => {
  it("is false when stock has not been looked up yet (undefined)", () => {
    expect(isLowStock({ qty: 100, stock: undefined })).toBe(false);
  });

  it("is false when requested qty is within available stock", () => {
    expect(isLowStock({ qty: 5, stock: 10 })).toBe(false);
  });

  it("is true when requested qty exceeds available stock", () => {
    expect(isLowStock({ qty: 15, stock: 10 })).toBe(true);
  });

  it("is false when stock is exactly zero (never flags an always-out-of-stock catalog entry as a new warning)", () => {
    expect(isLowStock({ qty: 1, stock: 0 })).toBe(false);
  });

  it("is false when qty exactly equals available stock", () => {
    expect(isLowStock({ qty: 10, stock: 10 })).toBe(false);
  });
});
