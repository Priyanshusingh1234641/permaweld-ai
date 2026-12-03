import { describe, expect, it } from "vitest";
import {
  ACCOUNTS_ROLES,
  ADMIN_ROLES,
  DATA_ENTRY_ROLES,
  INTELLIGENCE_ROLES,
  INVOICES_ROLES,
  INVOICES_WRITE_ROLES,
  AWARDED_ROLES,
  AWARDED_WRITE_ROLES,
  QUOTATION_ROLES,
  RAG_SEARCH_ROLES,
  SALES_ROLES,
  STOCK_ROLES,
  TALLY_ROLES,
  TENDER_ROLES,
  TENDER_WRITE_ROLES,
} from "@/lib/domain/roles";

// Guards Batch 2's role gates against silent drift from the backend's own
// requireRole(...) calls (server/src/routes/*.routes.ts) — the frontend
// RequireRole allow-lists must match exactly, since the backend remains
// the real authorization boundary regardless of what the UI shows.
describe("role-permissions — frontend allow-lists match backend requireRole()", () => {
  it("Data Entry: every role (no requireRole beyond requireAuth on dataEntry.routes.ts)", () => {
    expect(DATA_ENTRY_ROLES.sort()).toEqual(["desk1", "desk2", "desk3", "desk4", "md"]);
  });

  // Widened 2026-12-03 (Bug 2, urgent fix): desk1 (Lijo) can now READ the
  // /tender page — the sidebar's own "Awarded" link already allowed
  // desk1, but this page-level gate did not, so clicking it landed on
  // /unavailable. `deskReaders` on tender.routes.ts is md/desk2/desk1;
  // writes stay desk2+md via TENDER_WRITE_ROLES.
  it("Tender: deskReaders on tender.routes.ts is md/desk2/desk1 (read); writes stay md/desk2", () => {
    expect([...TENDER_ROLES].sort()).toEqual(["desk1", "desk2", "md"]);
    expect([...TENDER_WRITE_ROLES].sort()).toEqual(["desk2", "md"]);
  });

  it("Sales: requireRole(\"md\",\"desk1\") on sales.routes.ts", () => {
    expect(SALES_ROLES.sort()).toEqual(["desk1", "md"]);
  });

  it("Quotation: requireRole(\"md\",\"desk1\",\"desk2\") on quotation.routes.ts", () => {
    expect(QUOTATION_ROLES.sort()).toEqual(["desk1", "desk2", "md"]);
  });

  // Widened 2026-12-03 (owner's desk clarification): desk2 (Tender) and
  // desk3 (Accounts) can now READ invoices — desk2 scoped by FastAPI to
  // the ones chaining back to their own quotations. Writes stay desk1+md,
  // which is what INVOICES_WRITE_ROLES is for. See
  // server/tests/routes.invoices.permissions.test.ts.
  it("Sales Invoices: salesReaders on invoices.routes.ts is md/desk1/desk2/desk3", () => {
    expect([...INVOICES_ROLES].sort()).toEqual(["desk1", "desk2", "desk3", "md"]);
  });

  // Widened 2026-12-03 (Bug 1, urgent fix): desk2 (Mani) now writes Sales
  // Invoices too — `salesWriters` on invoices.routes.ts is
  // md/desk1/desk2. Previously md/desk1 only, which is why Mani's own
  // "Save Invoice" 403'd.
  it("Sales Invoices writes are md/desk1/desk2", () => {
    expect([...INVOICES_WRITE_ROLES].sort()).toEqual(["desk1", "desk2", "md"]);
  });

  // Awarded is read by both desks on purpose: Lijo must open Mani's
  // Awarded entry to raise the invoice from it.
  it("Awarded: awardedReaders on tender.routes.ts is md/desk1/desk2, writes md/desk2", () => {
    expect([...AWARDED_ROLES].sort()).toEqual(["desk1", "desk2", "md"]);
    expect([...AWARDED_WRITE_ROLES].sort()).toEqual(["desk2", "md"]);
  });

  it("Accounts (P&L, Cash Flow, GST, Outstanding, Salary): requireRole(\"md\",\"desk3\") on accounts.routes.ts", () => {
    expect(ACCOUNTS_ROLES.sort()).toEqual(["desk3", "md"]);
  });

  it("Stock Overview / Stock Movement: no backend requireRole beyond requireAuth on stock.routes.ts — frontend mirrors legacy web/src/App.tsx's RoleRoute (['md','desk4'])", () => {
    expect(STOCK_ROLES.sort()).toEqual(["desk4", "md"]);
  });

  it("Import Planning / Live Tally / Tally Connect / Sync: requireRole(\"md\") identically on all 4 route files", () => {
    expect(TALLY_ROLES.sort()).toEqual(["md"]);
  });

  it("Visit Tracker: requireRole(\"md\",\"desk1\") on visitTracker.routes.ts — identical to Sales, SALES_ROLES reused", () => {
    expect(SALES_ROLES.sort()).toEqual(["desk1", "md"]);
  });

  it("Customer Lookup / Daily Intelligence / Forecasting / Predictions / Analytics / Quarter Validation / Reports: requireRole(\"md\") identically on all 7 route files", () => {
    expect(INTELLIGENCE_ROLES.sort()).toEqual(["md"]);
  });

  it("RAG Search: requireRole(\"md\",\"desk1\",\"desk2\",\"desk3\") on search.routes.ts", () => {
    expect(RAG_SEARCH_ROLES.sort()).toEqual(["desk1", "desk2", "desk3", "md"]);
  });

  it("CA Chat: requireRole(\"md\",\"desk3\") on accounts.routes.ts — identical to Accounts, ACCOUNTS_ROLES reused", () => {
    expect(ACCOUNTS_ROLES.sort()).toEqual(["desk3", "md"]);
  });

  it("Working Capital: requireRole(\"md\",\"desk3\") on accounts.routes.ts — identical to Accounts, ACCOUNTS_ROLES reused", () => {
    expect(ACCOUNTS_ROLES.sort()).toEqual(["desk3", "md"]);
  });

  it("Presentation Maker: requireRole(\"md\") on presentation.routes.ts — identical to Intelligence pages, INTELLIGENCE_ROLES reused", () => {
    expect(INTELLIGENCE_ROLES.sort()).toEqual(["md"]);
  });

  it("Doc Reader / Gmail: requireRole(\"md\",\"desk1\",\"desk2\",\"desk3\") on docReader.routes.ts / gmail.routes.ts — identical to RAG Search, RAG_SEARCH_ROLES reused", () => {
    expect(RAG_SEARCH_ROLES.sort()).toEqual(["desk1", "desk2", "desk3", "md"]);
  });

  it("Admin (Users, Login History, Backup) / Settings (WhatsApp, Email, Scheduler): custom requireMd() / requireRole(\"md\") identically across all 4 route files", () => {
    expect(ADMIN_ROLES.sort()).toEqual(["md"]);
  });

  it("Historical Intelligence: requireRole(\"md\") on dailySnapshot.routes.ts — identical to Intelligence pages, INTELLIGENCE_ROLES reused", () => {
    expect(INTELLIGENCE_ROLES.sort()).toEqual(["md"]);
  });

  it("Stock Intelligence: requireRole(\"md\",\"desk4\") on stockIntelligence.routes.ts — identical to Stock pages, STOCK_ROLES reused", () => {
    expect(STOCK_ROLES.sort()).toEqual(["desk4", "md"]);
  });

  it("Dispatch Ledger (confirm/opening-snapshot/quarantine/raw log): requireRole(\"md\",\"desk4\") on stock.routes.ts — same STOCK_ROLES as the pre-existing POST /dispatch, not SALES_ROLES (a desk1 Sales user can create dispatch candidates via import but cannot confirm them)", () => {
    expect(STOCK_ROLES.sort()).toEqual(["desk4", "md"]);
  });
});
