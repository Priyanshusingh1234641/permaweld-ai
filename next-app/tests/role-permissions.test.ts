import { describe, expect, it } from "vitest";
import {
  ACCOUNTS_ROLES,
  ADMIN_ROLES,
  DATA_ENTRY_ROLES,
  INTELLIGENCE_ROLES,
  INVOICES_ROLES,
  QUOTATION_ROLES,
  RAG_SEARCH_ROLES,
  SALES_ROLES,
  STOCK_ROLES,
  TALLY_ROLES,
  TENDER_ROLES,
} from "@/lib/domain/roles";

// Guards Batch 2's role gates against silent drift from the backend's own
// requireRole(...) calls (server/src/routes/*.routes.ts) — the frontend
// RequireRole allow-lists must match exactly, since the backend remains
// the real authorization boundary regardless of what the UI shows.
describe("role-permissions — frontend allow-lists match backend requireRole()", () => {
  it("Data Entry: every role (no requireRole beyond requireAuth on dataEntry.routes.ts)", () => {
    expect(DATA_ENTRY_ROLES.sort()).toEqual(["desk1", "desk2", "desk3", "desk4", "md"]);
  });

  it("Tender: requireRole(\"md\",\"desk2\") on tender.routes.ts", () => {
    expect(TENDER_ROLES.sort()).toEqual(["desk2", "md"]);
  });

  it("Sales: requireRole(\"md\",\"desk1\") on sales.routes.ts", () => {
    expect(SALES_ROLES.sort()).toEqual(["desk1", "md"]);
  });

  it("Quotation: requireRole(\"md\",\"desk1\",\"desk2\") on quotation.routes.ts", () => {
    expect(QUOTATION_ROLES.sort()).toEqual(["desk1", "desk2", "md"]);
  });

  it("Invoices: requireRole(\"md\",\"desk1\") on invoices.routes.ts", () => {
    expect(INVOICES_ROLES.sort()).toEqual(["desk1", "md"]);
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
