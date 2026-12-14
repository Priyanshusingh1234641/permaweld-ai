import type { LucideIcon } from "lucide-react";
import type { Role } from "@/types/auth";
import {
  DATA_ENTRY_ROLES,
  TENDER_ROLES,
  SALES_ROLES,
  QUOTATION_ROLES,
  INVOICES_ROLES,
  AWARDED_ROLES,
  ACCOUNTS_ROLES,
  CONTRIBUTION_ROLES,
  STOCK_ROLES,
  TALLY_ROLES,
  INTELLIGENCE_ROLES,
  RAG_SEARCH_ROLES,
  ADMIN_ROLES,
} from "@/lib/domain/roles";
import {
  LayoutDashboard,
  Newspaper,
  FileSpreadsheet,
  TrendingUp,
  FileText,
  Receipt,
  ClipboardList,
  Award,
  MapPin,
  Wallet,
  Landmark,
  FileBarChart,
  UserSearch,
  UserCheck,
  Users,
  Package,
  PackageSearch,
  BarChart3,
  RefreshCw,
  CalendarCheck,
  Sparkles,
  Presentation,
  FileScan,
  BrainCircuit,
  LineChart,
  Search,
  HeartPulse,
  ShieldCheck,
  Mail,
  Settings,
  Plug,
  PiggyBank,
  History,
  Boxes,
  Brain,
  Radar,
  BellRing,
  ScrollText,
  Lightbulb,
  ListChecks,
  ClipboardCheck,
} from "lucide-react";

// Phase 15, Part 10 — every real desk role (used by Alert Center/History,
// the only pages open to all 5 roles) — copied verbatim from those pages'
// own real RequireRole allow={...} array, not a new permission concept.
const ALL_DESK_ROLES: Role[] = ["md", "desk1", "desk2", "desk3", "desk4"];

export interface NavItem {
  label: string;
  href: string;
  icon: LucideIcon;
  /** false = built and wired to a real API; true = a real, audited feature
   * from web/ not yet migrated — clicking shows an honest "not migrated
   * yet" state, never fake data. Never used for a feature that doesn't
   * actually exist anywhere (see FULL_MIGRATION_AUDIT.md's Reconciliation/
   * Roles decisions — those have no nav entry at all, not a Soon one). */
  comingSoon?: boolean;
  /** Phase 15, Part 1/10 — the exact same role array as this item's own
   * destination page's `RequireRole allow={...}` (verified 1:1 against
   * every page file this phase, never invented or approximated). Used only
   * to decide whether to RENDER this link for the current user — the real
   * enforcement remains each page's own RequireRole plus the backend
   * requireRole(...) it mirrors, exactly as before. Before this field
   * existed, every nav item was shown to every authenticated role
   * regardless of permission (Phase 15 Role Journey Audit finding) — this
   * closes that discoverability gap without changing what was already,
   * correctly, blocked underneath. */
  roles: Role[];
}

export interface NavGroup {
  label: string;
  items: NavItem[];
}

// Full real-functionality structure approved for the web/ → next-app
// migration (see NEXTAPP_MIGRATION_PLAN.md and the user's approved
// decisions on DECIDE items). Every item here corresponds to a real,
// audited page/feature in web/ (FULL_MIGRATION_AUDIT.md) — nothing
// invented. "Reconciliation" and a "Roles" management page are
// deliberately absent (not even comingSoon) — they do not exist anywhere
// in this codebase and inventing a placeholder for them was explicitly
// ruled out. "Tally Connect" was added in Batch 4 — a real, working page
// (web/src/pages/TallyConnect.tsx) the originally-approved tree omitted;
// found and added per the user's explicit "any other real Inventory or
// Tally functionality identified in the migration audit" instruction.
// "CA Chat" was added in Batch 5 — deferred at Batch 3 pending a home
// decision, placed here (AI & Automation) per the user's explicit
// instruction to group it with Intelligence/AI work rather than
// Financial Operations. "Working Capital" was added in Batch 6 —
// deferred at Batch 3, explicitly scheduled since
// (NEXTAPP_MIGRATION_BACKLOG.md), completing the Accounts domain.
export const NAV_GROUPS: NavGroup[] = [
  {
    label: "Overview",
    items: [
      { label: "Dashboard", href: "/dashboard", icon: LayoutDashboard, roles: ["md"] },
      { label: "Command Center", href: "/command-center", icon: Radar, roles: ["md"] },
      { label: "Daily Intelligence", href: "/daily-intelligence", icon: Newspaper, roles: INTELLIGENCE_ROLES },
    ],
  },
  {
    label: "Operations",
    items: [
      { label: "Data Entry", href: "/data-entry", icon: FileSpreadsheet, roles: DATA_ENTRY_ROLES },
      { label: "Sales", href: "/sales", icon: TrendingUp, roles: SALES_ROLES },
      { label: "Sales Intelligence", href: "/sales-intelligence", icon: LineChart, roles: SALES_ROLES },
      { label: "Visits", href: "/visits", icon: MapPin, roles: SALES_ROLES },
    ],
  },
  {
    // Mani's 21 May email asks for these three under one group instead of
    // scattered through Operations. "Awarded" and "Sales Invoices" live on
    // the /tender and /invoices pages respectively; the labels are what the
    // desks actually call them.
    label: "Tenders & Sales",
    items: [
      { label: "Quotations", href: "/quotations", icon: FileText, roles: QUOTATION_ROLES },
      { label: "Awarded", href: "/tender", icon: Award, roles: AWARDED_ROLES },
      { label: "Sales Invoices", href: "/invoices", icon: Receipt, roles: INVOICES_ROLES },
    ],
  },
  {
    label: "Accounts",
    items: [
      { label: "P&L", href: "/pnl", icon: Wallet, roles: ACCOUNTS_ROLES },
      // Contribution — the MD's brief, 2026-12-14. Filed under Accounts
      // for topical grouping, but gated CONTRIBUTION_ROLES (md-only),
      // not ACCOUNTS_ROLES — same pattern Customer Lookup below already
      // uses, so the link never appears for a desk3 user who could not
      // load the page anyway.
      { label: "Contribution", href: "/contribution", icon: TrendingUp, roles: CONTRIBUTION_ROLES },
      { label: "Cash Flow", href: "/cash-flow", icon: Landmark, roles: ACCOUNTS_ROLES },
      { label: "GST", href: "/gst", icon: FileBarChart, roles: ACCOUNTS_ROLES },
      { label: "Outstanding", href: "/outstanding", icon: ClipboardList, roles: ACCOUNTS_ROLES },
      { label: "Salary", href: "/salary", icon: Users, roles: ACCOUNTS_ROLES },
      { label: "Working Capital", href: "/working-capital", icon: PiggyBank, roles: ACCOUNTS_ROLES },
      // Customer Lookup is gated INTELLIGENCE_ROLES (md-only) at the page
      // level, not ACCOUNTS_ROLES — kept in this nav group for topical
      // grouping (it lives beside Outstanding), but its role here matches
      // its real page gate exactly, not the group it's filed under.
      { label: "Customer Lookup", href: "/customer-lookup", icon: UserSearch, roles: INTELLIGENCE_ROLES },
      // Phase 30 — same real page gate (RequireRole allow={INTELLIGENCE_ROLES},
      // backend requireRole("md")) as Customer Lookup, filed alongside it.
      { label: "Customer Identity Review", href: "/customer-identity-review", icon: UserCheck, roles: INTELLIGENCE_ROLES },
      // Phase 32 — same real page gate (RequireRole allow={INTELLIGENCE_ROLES},
      // backend requireRole("md")) as Customer Identity Review, filed alongside it.
      { label: "Pattern Intelligence", href: "/pattern-intelligence", icon: BarChart3, roles: INTELLIGENCE_ROLES },
    ],
  },
  {
    label: "Inventory",
    items: [
      { label: "Stock Overview", href: "/stock", icon: Package, roles: STOCK_ROLES },
      { label: "Stock Movement", href: "/stock-movement", icon: PackageSearch, roles: STOCK_ROLES },
      { label: "Stock Intelligence", href: "/stock-intelligence", icon: Boxes, roles: STOCK_ROLES },
      // Import Planning is gated TALLY_ROLES (md-only) at the page level,
      // despite living in the Inventory nav group topically.
      { label: "Import Planning", href: "/import-planning", icon: BarChart3, roles: TALLY_ROLES },
    ],
  },
  {
    label: "Tally",
    items: [
      { label: "Live Tally", href: "/tally", icon: Landmark, roles: TALLY_ROLES },
      { label: "Tally Connect", href: "/tally-connect", icon: Plug, roles: TALLY_ROLES },
      { label: "Sync", href: "/tally-sync", icon: RefreshCw, roles: TALLY_ROLES },
      // Fix 4, 2026-11-12 — hidden from navigation: /purchase-history's
      // backend route is unmounted on both Express and FastAPI (dead
      // end-to-end, pre-existing — see reference/SYSTEM_TEST_PROGRESS.md).
      // The page itself still exists and shows an honest "coming soon"
      // placeholder for anyone who reaches it by URL; re-add this entry
      // once the backend is actually wired up.
      // { label: "Purchase History", href: "/purchase-history", icon: ShoppingCart, roles: TALLY_ROLES },
    ],
  },
  {
    label: "Intelligence",
    items: [
      // MASTER TASK v3, Part 2 — same page gate (RequireRole
      // allow={INTELLIGENCE_ROLES}) as every other entry in this group.
      { label: "Data Accuracy", href: "/data-accuracy", icon: ShieldCheck, roles: INTELLIGENCE_ROLES },
      { label: "Historical Intelligence", href: "/historical-intelligence", icon: History, roles: INTELLIGENCE_ROLES },
      { label: "Analytics", href: "/analytics", icon: BarChart3, roles: INTELLIGENCE_ROLES },
      { label: "Quarter Validation", href: "/quarter-validation", icon: CalendarCheck, roles: INTELLIGENCE_ROLES },
      { label: "Predictions", href: "/predictions", icon: Sparkles, roles: INTELLIGENCE_ROLES },
      { label: "Reports", href: "/reports", icon: FileBarChart, roles: INTELLIGENCE_ROLES },
      { label: "Presentation Maker", href: "/presentation", icon: Presentation, roles: INTELLIGENCE_ROLES },
      // RBAC audit fix (2026-11-19, Fix 4) — the page's own RequireRole
      // (app/(dashboard)/doc-reader/page.tsx) already widened to
      // DATA_ENTRY_ROLES back in MASTER TASK v4 Phase 3, specifically so
      // desk4 (Stock & Inventory) could reach the Challan Vision OCR
      // tab it added — the page itself already shows desk4 ONLY that
      // tab (Invoice/PO stays gated to RAG_SEARCH_ROLES internally,
      // enforced server-side regardless of which tabs render). This nav
      // entry's own `roles` was never updated to match, so desk4 could
      // never discover/open the page from the sidebar at all despite
      // the API (and the page, if reached directly by URL) already
      // supporting them. Widened here to match the page's real gate
      // exactly, same convention as every other item in this file.
      { label: "Doc Reader", href: "/doc-reader", icon: FileScan, roles: DATA_ENTRY_ROLES },
    ],
  },
  {
    label: "AI & Automation",
    items: [
      // Phase 71 — the new voice-first JARVIS-style hub (orb, persistent
      // chat/voice/actions/memory panel, business shortcuts). Distinct
      // from "AI Command Center" below (the pre-existing agent-registry
      // health page at /agents) and from "Command Center" in Overview
      // (the financial daily briefing) — three different pages, none
      // renamed or removed, per the explicit "preserve existing
      // functionality" instruction. md-only this phase (see the page's
      // own RequireRole and PHASE71 report's Known Limitations).
      { label: "Command Deck", href: "/command-deck", icon: Sparkles, roles: ["md"] },
      { label: "AI Command Center", href: "/agents", icon: BrainCircuit, roles: ["md"] },
      { label: "Forecasting", href: "/forecasting", icon: LineChart, roles: INTELLIGENCE_ROLES },
      { label: "RAG Search", href: "/rag-search", icon: Search, roles: RAG_SEARCH_ROLES },
      // Phase 81 — "CA Chat" (/ca-chat) retired here. Its one unique
      // capability (P&L/GST/Salary/Working-Capital/OD Q&A) was migrated
      // to the main /api/ai/chat path in Phase 79 (get_financial_summary
      // tool, same md/desk3 access policy) — see Phase 78's read-only
      // audit and Phase 80's retirement-safety matrix for the full
      // evidence trail. The backend /api/accounts/ask route,
      // ask_ca_agent(), and smart_accounts.py are deliberately left
      // untouched (still referenced by login_dashboard.py and web/,
      // pending your separate confirmation on those legacy apps).
      { label: "Agent Insights", href: "/insights", icon: Sparkles, roles: ["md"] },
      { label: "Alert Center", href: "/alert-center", icon: BellRing, roles: ALL_DESK_ROLES },
      { label: "Alert History", href: "/alert-history", icon: ScrollText, roles: ALL_DESK_ROLES },
      // MASTER TASK v3, Part 6 — Business Report Digest preview + TEST
      // MODE outbox (local outbox, never a real send). Deliberately not
      // labeled "Daily Business Report" — that name/route already belongs
      // to the pre-existing Phase 57 /daily-report config page, further
      // down this same group.
      { label: "Business Report Digest", href: "/business-report-digest", icon: Mail, roles: ["md"] },
      { label: "Recommendations", href: "/recommendations", icon: Lightbulb, roles: INTELLIGENCE_ROLES },
      // Phase 66 — AI Memory & Continuous Learning Foundation. Every role
      // sees this (ALL_DESK_ROLES, not md-only) — consent, conversation
      // memory, and preferences are per-INDIVIDUAL-USER, not per-role, so
      // every authenticated user manages their own, never another user's.
      { label: "AI Memory & Privacy", href: "/ai-memory", icon: Brain, roles: ALL_DESK_ROLES },
      // Phase 23 — Continuous Learning Foundation. md-only, matching the
      // same INTELLIGENCE_ROLES-equivalent gate the page's own
      // RequireRole uses (kept as a literal ["md"] here since the page
      // itself uses RequireRole allow={["md"]}, not the INTELLIGENCE_ROLES
      // constant, to stay independent of any future change to that
      // shared array).
      { label: "Learning Intelligence", href: "/learning-intelligence", icon: Brain, roles: ["md"] },
      // Phase 67 — the previously-deferred Phase 66 Part 5 frontend
      // (training-example proposal review, dataset snapshots, model
      // versions). md-only, matching the page's own RequireRole
      // allow={["md"]} and every one of its backend endpoints' own gate.
      // Distinct page from Learning Intelligence above (Phase 23-36A's
      // evidence/outcome/readiness feature) — different backend, filed
      // alongside it only because both are learning-domain.
      { label: "Learning Data Review", href: "/learning-review", icon: ClipboardCheck, roles: ["md"] },
      // Phase 57 — Daily Business Intelligence & Automated PDF Reporting.
      // md-only, matching the page's own RequireRole allow={["md"]}.
      { label: "Daily Business Report", href: "/daily-report", icon: FileText, roles: ["md"] },
      // Phase 58 — Customer Follow-up & Quotation-to-Order Automation.
      // md/desk1/desk2, matching the page's own RequireRole and the
      // existing quotation feature's own RBAC gate.
      { label: "Customer Follow-up", href: "/quotation-followup", icon: ClipboardList, roles: ["md", "desk1", "desk2"] },
      { label: "Automation Center", href: "/automation", icon: HeartPulse, roles: ["md"] },
      { label: "Approval Center", href: "/approvals", icon: ShieldCheck, roles: ["md"] },
      // Phase 38 — Management Action Center. md-only, matching the page's
      // own RequireRole allow={["md"]} (same literal-array convention as
      // Learning Intelligence/Agent Insights above, not INTELLIGENCE_ROLES).
      { label: "Action Center", href: "/action-center", icon: ListChecks, roles: ["md"] },
    ],
  },
  {
    label: "Communication",
    items: [{ label: "Gmail", href: "/gmail", icon: Mail, roles: RAG_SEARCH_ROLES }],
  },
  {
    label: "Admin",
    items: [
      { label: "Users", href: "/admin/users", icon: Users, roles: ADMIN_ROLES },
      { label: "Settings", href: "/admin/settings", icon: Settings, roles: ADMIN_ROLES },
    ],
  },
];

export const ALL_NAV_ITEMS: NavItem[] = NAV_GROUPS.flatMap((g) => g.items);

// Phase 15, Part 10 — filters the nav tree down to what the given role can
// actually open, using each item's own `roles` (copied verbatim from its
// destination page's real RequireRole gate — see the NavItem doc comment
// above). A group with zero visible items is dropped entirely rather than
// shown empty. `role: undefined` (not yet authenticated) sees nothing —
// callers should not render nav at all in that case regardless.
export function getVisibleNavGroups(role: Role | undefined): NavGroup[] {
  if (!role) return [];
  return NAV_GROUPS.map((group) => ({
    ...group,
    items: group.items.filter((item) => item.roles.includes(role)),
  })).filter((group) => group.items.length > 0);
}
