import type { InvoiceItem } from "@/types/invoices";

// Pure port of the low-stock check inline in web/src/pages/Invoices.tsx's
// NewInvoiceTab item rows — separated for unit testing (see
// tests/invoice-stock-warning.test.ts). Only flags a warning once a real
// stock figure has been looked up (stock !== undefined) and is a positive,
// known quantity — matches the legacy `item.stock > 0 && item.qty > item.stock`.
export function isLowStock(item: Pick<InvoiceItem, "qty" | "stock">): boolean {
  return item.stock !== undefined && item.stock > 0 && item.qty > item.stock;
}
