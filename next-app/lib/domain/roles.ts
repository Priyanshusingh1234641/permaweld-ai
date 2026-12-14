import type { Role } from "@/types/auth";

// Single source of truth for each Batch 2 page's allowed roles — must
// match the corresponding Express route's requireRole(...) call exactly
// (see server/src/routes/*.routes.ts). Tested against in
// tests/role-permissions.test.ts so the frontend gate never silently
// drifts from backend authorization, which remains the real enforcement
// point regardless of what this array says.
export const DATA_ENTRY_ROLES: Role[] = ["md", "desk1", "desk2", "desk3", "desk4"];
export const SALES_ROLES: Role[] = ["md", "desk1"];
export const QUOTATION_ROLES: Role[] = ["md", "desk1", "desk2"];

// Contribution — the MD's brief, 2026-12-14. md-only, and the tightest
// gate in this file: the page shows what goods COST us and therefore the
// margin on every product, shipment and contract customer. Must match
// server/src/routes/contribution.routes.ts's requireRole("md"),
// fastapi_service/routers/contribution.py's ALLOWED_ROLES and
// TOOL_ROLE_REQUIREMENTS["get_contribution"] — a contract test fails if
// any of the four drift.
export const CONTRIBUTION_ROLES: Role[] = ["md"];

// --- THE FINAL ACCESS MATRIX (owner, urgent fix 2026-12-03) ---------------
//
// This is the one real source of truth for the frontend side of the
// matrix in agent_core/portal/permissions.py (mirrored at
// docs/permissions_matrix.json). Checked against both by
// tests/test_portal_permissions_contract.py (Python) and
// next-app/tests/role-permissions-contract.test.ts (here) — a change to
// either side without the other fails a test instead of shipping
// silently.
//
// Bug 1 (Mani blocked from saving an invoice) and Bug 2 (Lijo's sidebar
// "Awarded" link landing on /unavailable) were BOTH caused by the same
// root problem: a WRITE list and a READ/page-access list for the same
// feature were maintained as two separately-edited arrays that
// (predictably) drifted apart. The fix below is structural, not just a
// value change: AWARDED_ROLES and AWARDED_WRITE_ROLES are now literal
// ALIASES of TENDER_ROLES/TENDER_WRITE_ROLES (same array reference) —
// they cannot diverge again because editing one edits both.
//
// desk1 (Lijo) writes; desk2 (Mani) ALSO writes now — Bug 1's fix. desk3
// (Accounts) stays read-only.
export const INVOICES_ROLES: Role[] = ["md", "desk1", "desk2", "desk3"];
export const INVOICES_WRITE_ROLES: Role[] = ["md", "desk1", "desk2"];

// The /tender page hosts BOTH tender tracking (New Tender, Saved
// Tenders, Parser, GeM tabs) and the Awarded tab. desk1 gets READ on the
// whole page — Bug 2's fix: the sidebar's "Awarded" link already used a
// desk1-inclusive list, but the PAGE's own RequireRole did not, so
// clicking it always landed on /unavailable regardless of what the
// sidebar showed.
export const TENDER_ROLES: Role[] = ["md", "desk2", "desk1"];
// Only desk2/md may create/edit a tender entry, run the PDF parser, or
// manage GeM leads/keywords — these tabs are hidden entirely for desk1
// (no add/edit controls to hide piecemeal; the whole surface is a write
// feature with no desk1 UI path into it).
export const TENDER_WRITE_ROLES: Role[] = ["md", "desk2"];
// Same page, same access — an alias, not a second list, so this can
// never again drift from TENDER_ROLES/TENDER_WRITE_ROLES the way it did
// before Bug 2.
export const AWARDED_ROLES: Role[] = TENDER_ROLES;
export const AWARDED_WRITE_ROLES: Role[] = TENDER_WRITE_ROLES;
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
