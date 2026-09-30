import type { Role } from "@/types/auth";

// Single source of truth for each Batch 2 page's allowed roles — must
// match the corresponding Express route's requireRole(...) call exactly
// (see server/src/routes/*.routes.ts). Tested against in
// tests/role-permissions.test.ts so the frontend gate never silently
// drifts from backend authorization, which remains the real enforcement
// point regardless of what this array says.
export const DATA_ENTRY_ROLES: Role[] = ["md", "desk1", "desk2", "desk3", "desk4"];
export const TENDER_ROLES: Role[] = ["md", "desk2"];
export const SALES_ROLES: Role[] = ["md", "desk1"];
export const QUOTATION_ROLES: Role[] = ["md", "desk1", "desk2"];
export const INVOICES_ROLES: Role[] = ["md", "desk1"];
export const ACCOUNTS_ROLES: Role[] = ["md", "desk3"];
// Backend: no requireRole on /api/stock/* beyond requireAuth (open to
// every desk) — this frontend allow-list instead mirrors
// web/src/App.tsx's own RoleRoute for /stock (`['md','desk4']`), Stock
// Intelligence being desk4's (Stock & Inventory) domain page.
export const STOCK_ROLES: Role[] = ["md", "desk4"];
// requireRole("md") on tally.routes.ts / tallyConnect.routes.ts /
// liveSync.routes.ts / importPlanning.routes.ts — all 4, identically.
export const TALLY_ROLES: Role[] = ["md"];
// requireRole("md") identically on client.routes.ts, commandCenter.routes.ts,
// forecasting.routes.ts, predictions.routes.ts, analytics.routes.ts,
// quarterValidation.routes.ts, and reports.routes.ts.
export const INTELLIGENCE_ROLES: Role[] = ["md"];
// requireRole("md","desk1","desk2","desk3") on search.routes.ts — also
// reused as-is by Doc Reader (docReader.routes.ts) and Gmail
// (gmail.routes.ts), which gate identically.
export const RAG_SEARCH_ROLES: Role[] = ["md", "desk1", "desk2", "desk3"];
// Custom requireMd(...) checks (functionally identical to
// requireRole("md")) on admin.routes.ts, settings.routes.ts,
// scheduler.routes.ts, and requireRole("md") on backup.routes.ts —
// Admin Users/Login History/Backup and Settings all gate to md only.
export const ADMIN_ROLES: Role[] = ["md"];
