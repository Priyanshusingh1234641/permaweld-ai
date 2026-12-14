import {
  ACCOUNTS_ROLES,
  CONTRIBUTION_ROLES,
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
import type { Role } from "@/types/auth";
import type { VoiceIntent } from "@/types/voice";

// Smart Features Phase 6 — the Voice Command Matrix, as data. Every role
// array here is imported from lib/domain/roles.ts (the same source
// RequireRole and the existing test suite already verify against
// server-side requireRole() calls) — nothing here invents a permission.
// Every route is a real, live next-app page confirmed during the Phase 6
// audit (see VOICE_COMMAND_IMPLEMENTATION.md).
//
// Two pages share confusingly similar names and are deliberately NOT
// conflated:
//   - "/daily-intelligence" is the legacy-named AI Briefing/Dollar
//     Intelligence page (nav label "Daily Intelligence"; its "AI Briefing"
//     tab was renamed from "Daily Briefing" in Phase 17 to disambiguate it
//     from the deterministic "Daily Briefing" on Dashboard/Command Center).
//   - "/dashboard" is where Phase 1's real Daily Business Intelligence
//     feature (health summary, alerts, historical comparison) actually
//     lives.
// "Open Daily Intelligence" (a navigation phrase, matching the nav label
// literally) targets the former; "business summary"/"today's business"
// (a data-query phrase) targets the latter via the real Phase 1 endpoint.
// Their trigger phrases are deliberately disjoint so one can never be
// mistaken for the other.
export const VOICE_INTENTS: VoiceIntent[] = [
  // ------------------------------------------------------------------
  // Pure navigation
  // ------------------------------------------------------------------
  {
    id: "dashboard",
    kind: "navigation",
    label: "Dashboard",
    route: "/dashboard",
    roles: ["md"],
    triggers: ["open dashboard", "show dashboard", "go to dashboard", "dashboard",
      "dashboard kholo", "dashboard dikhao",
    ],
  },
  {
    id: "sales",
    kind: "navigation",
    label: "Sales",
    route: "/sales",
    roles: SALES_ROLES,
    triggers: ["open sales", "show sales", "take me to sales", "go to sales", "sales",
      "sales kholo", "sales dikhao",
    ],
  },
  {
    id: "quotations",
    kind: "navigation",
    label: "Quotations",
    route: "/quotations",
    roles: QUOTATION_ROLES,
    triggers: ["open quotations", "show quotations", "take me to quotations", "create quotation", "new quotation",
      "quotations kholo", "quotations dikhao",
    ],
  },
  {
    id: "tally",
    kind: "navigation",
    label: "Live Tally",
    route: "/tally",
    roles: TALLY_ROLES,
    // Deliberately does NOT include "open tally" as its own trigger: that
    // 10-character phrase is exactly as long as tally_sync's "tally sync"
    // trigger, which would tie (and therefore falsely flag as ambiguous)
    // against a perfectly clear "open tally sync". The bare "tally" trigger
    // below still matches "open tally" via substring containment — see
    // command-matcher.ts's longest-match-wins rule and
    // VOICE_COMMAND_IMPLEMENTATION.md's collision-avoidance notes.
    triggers: ["tally", "show tally", "go to tally", "live tally",
      "live tally kholo", "live tally dikhao",
    ],
  },
  {
    id: "tally_connect",
    kind: "navigation",
    label: "Tally Connect",
    route: "/tally-connect",
    roles: TALLY_ROLES,
    triggers: ["tally connect", "connect tally", "open tally connect",
      "tally connect kholo", "tally connect dikhao",
    ],
  },
  {
    id: "tally_sync",
    kind: "navigation",
    label: "Tally Sync",
    route: "/tally-sync",
    roles: TALLY_ROLES,
    triggers: ["tally sync", "sync tally", "open tally sync",
      "tally sync kholo", "tally sync dikhao",
    ],
  },
  {
    id: "reports",
    kind: "navigation",
    label: "Reports",
    route: "/reports",
    roles: INTELLIGENCE_ROLES,
    triggers: ["open reports", "show reports", "go to reports", "reports",
      "reports kholo", "reports dikhao",
    ],
  },
  {
    id: "forecasting",
    kind: "navigation",
    label: "Forecasting",
    route: "/forecasting",
    roles: INTELLIGENCE_ROLES,
    triggers: ["open forecasting", "show forecasting", "go to forecasting", "forecasting",
      "forecasting kholo", "forecasting dikhao",
    ],
  },
  {
    id: "daily_intelligence",
    kind: "navigation",
    label: "Daily Intelligence",
    route: "/daily-intelligence",
    roles: INTELLIGENCE_ROLES,
    triggers: ["open daily intelligence", "show daily intelligence", "daily intelligence", "dollar intelligence", "daily briefing",
      "daily intelligence kholo", "daily intelligence dikhao",
    ],
  },
  {
    id: "analytics",
    kind: "navigation",
    label: "Analytics",
    route: "/analytics",
    roles: INTELLIGENCE_ROLES,
    triggers: ["open analytics", "show analytics", "go to analytics", "analytics",
      "analytics kholo", "analytics dikhao",
    ],
  },
  {
    id: "ai_command_center",
    kind: "navigation",
    label: "AI Command Center",
    route: "/agents",
    roles: ["md"],
    triggers: ["open ai command center", "show ai command center", "show agents", "show agent status", "ai command center", "agent status",
      "ai command center kholo", "ai command center dikhao",
    ],
  },
  // Phase 71 — deliberately disjoint trigger phrases from "ai command
  // center" above (that intent is unchanged and still targets /agents):
  // "command deck" is this phase's own new page name, never confused with
  // the pre-existing agent-registry page.
  {
    id: "command_deck",
    kind: "navigation",
    label: "Command Deck",
    route: "/command-deck",
    roles: ["md"],
    triggers: ["open command deck", "show command deck", "command deck",
      "command deck kholo", "command deck dikhao",
    ],
  },
  {
    id: "admin_users",
    kind: "navigation",
    label: "Admin Users",
    route: "/admin/users",
    roles: ADMIN_ROLES,
    // "Open Admin" (generic, no sub-section named) decisively lands here —
    // Admin Users is the natural default landing page for the Admin area,
    // matching how the sidebar's "Admin" group is entered. A specific
    // phrase naming Settings goes to admin_settings instead (below); the
    // two trigger lists are disjoint by construction, so this never
    // produces a false ambiguity.
    triggers: ["admin users", "open admin users", "user management", "manage users", "open admin", "show admin", "admin",
      "admin users kholo", "admin users dikhao",
    ],
  },
  {
    id: "admin_settings",
    kind: "navigation",
    label: "Admin Settings",
    route: "/admin/settings",
    roles: ADMIN_ROLES,
    triggers: ["admin settings", "open admin settings", "open settings", "show settings",
      "admin settings kholo", "admin settings dikhao",
    ],
  },
  // Smart Features Phase 7 — MD Daily Command Center. md-only, matching
  // /agent-core-test/daily-summary's own role gate the page is built on.
  {
    id: "command_center",
    kind: "navigation",
    label: "Command Center",
    route: "/command-center",
    roles: ["md"],
    triggers: ["open command center", "show command center", "command center", "daily command center", "md command center",
      "command center kholo", "command center dikhao",
    ],
  },

  // ------------------------------------------------------------------
  // JARVIS Phase B — Universal Voice Navigation. The 34 real nav-config.ts
  // routes that had NO local voice-navigation coverage before this phase
  // (see NAV_GROUPS in components/layout/nav-config.ts — every roles
  // array below is copied verbatim from that file / lib/domain/roles.ts,
  // same convention as every intent above). Pure `kind: "navigation"`,
  // so the existing use-voice-commands.ts handler (role check via
  // checkVoicePermission, then router.push + an honest "Opening X"
  // response) applies unchanged — no new execution code anywhere.
  // ------------------------------------------------------------------
  {
    id: "data_entry",
    kind: "navigation",
    label: "Data Entry",
    route: "/data-entry",
    roles: DATA_ENTRY_ROLES,
    triggers: ["open data entry", "show data entry", "go to data entry", "data entry",
      "data entry kholo", "data entry dikhao",
    ],
  },
  // Deliberately does NOT include a bare "sales" trigger: that's already
  // the Sales nav intent's own bare trigger above. Every trigger here is
  // longer than "open sales"/"show sales"/"sales" so longest-match-wins
  // resolves "open sales intelligence" to this intent, not /sales — same
  // disambiguation pattern as ai_command_center vs command_deck above.
  {
    id: "sales_intelligence",
    kind: "navigation",
    label: "Sales Intelligence",
    route: "/sales-intelligence",
    roles: SALES_ROLES,
    triggers: ["open sales intelligence", "show sales intelligence", "go to sales intelligence", "sales intelligence",
      "sales intelligence kholo", "sales intelligence dikhao",
    ],
  },
  // "invoices" (plural) is a distinct whole word from blocked_invoice's
  // singular "invoice" triggers below — word-boundary matching means
  // "invoice" never matches inside "invoices", so this can never be
  // mistaken for the write-action refusal.
  {
    id: "invoices",
    kind: "navigation",
    label: "Invoices",
    route: "/invoices",
    roles: INVOICES_ROLES,
    triggers: ["open invoices", "show invoices", "go to invoices", "take me to invoices", "invoices",
      "invoices kholo", "invoices dikhao",
    ],
  },
  {
    id: "tender",
    kind: "navigation",
    label: "Tender",
    route: "/tender",
    roles: TENDER_ROLES,
    triggers: ["open tender", "show tender", "go to tender", "tender",
      "tender kholo", "tender dikhao",
    ],
  },
  {
    id: "visits",
    kind: "navigation",
    label: "Visits",
    route: "/visits",
    roles: SALES_ROLES,
    triggers: ["open visits", "show visits", "go to visits", "visits",
      "visits kholo", "visits dikhao",
    ],
  },
  {
    id: "pnl",
    kind: "navigation",
    label: "P&L",
    route: "/pnl",
    roles: ACCOUNTS_ROLES,
    triggers: ["open pnl", "show pnl", "open p and l", "show p and l", "profit and loss", "pnl", "pnl dikhao"],
  },
  {
    // Added with the Contribution page (2026-12-14). Its absence was a
    // real gap, not a cosmetic one: voice-command-matcher.test.ts
    // asserts every nav-config.ts route is reachable by voice, and that
    // test went red the moment the page shipped without this.
    //
    // md-only, matching CONTRIBUTION_ROLES and the two server-side
    // gates — this is landed cost and therefore margin.
    id: "contribution",
    kind: "navigation",
    label: "Contribution",
    route: "/contribution",
    roles: CONTRIBUTION_ROLES,
    // A 'kholo' AND a 'dikhao' trigger are required of every
    // navigation intent, and each must resolve back to THIS intent
    // unambiguously — voice-command-matcher.test.ts enforces both.
    triggers: [
      "open contribution", "show contribution", "go to contribution", "contribution",
      "contribution kholo", "contribution dikhao",
      "what each product earns", "product margin",
    ],
  },
  {
    id: "cash_flow",
    kind: "navigation",
    label: "Cash Flow",
    route: "/cash-flow",
    roles: ACCOUNTS_ROLES,
    triggers: ["open cash flow", "show cash flow", "go to cash flow", "cash flow",
      "cash flow kholo", "cash flow dikhao",
    ],
  },
  // Deliberately NOT a bare substring of the existing "reports" intent's
  // own triggers ("open reports"/"show reports"/"reports") — "gst
  // report" keeps the whole phrase distinct, never a false tie.
  {
    id: "gst",
    kind: "navigation",
    label: "GST",
    route: "/gst",
    roles: ACCOUNTS_ROLES,
    triggers: ["open gst", "show gst", "go to gst", "gst report", "show gst report", "gst", "gst dikhao", "gst batao"],
  },
  {
    id: "salary",
    kind: "navigation",
    label: "Salary",
    route: "/salary",
    roles: ACCOUNTS_ROLES,
    triggers: ["open salary", "show salary", "go to salary", "salary", "salary dikhao"],
  },
  {
    id: "working_capital",
    kind: "navigation",
    label: "Working Capital",
    route: "/working-capital",
    roles: ACCOUNTS_ROLES,
    triggers: ["open working capital", "show working capital", "go to working capital", "working capital",
      "working capital kholo", "working capital dikhao",
    ],
  },
  {
    id: "customer_lookup",
    kind: "navigation",
    label: "Customer Lookup",
    route: "/customer-lookup",
    roles: INTELLIGENCE_ROLES,
    triggers: ["open customer lookup", "show customer lookup", "go to customer lookup", "customer lookup", "find customer", "look up customer",
      "customer lookup kholo", "customer lookup dikhao",
    ],
  },
  {
    id: "customer_identity_review",
    kind: "navigation",
    label: "Customer Identity Review",
    route: "/customer-identity-review",
    roles: INTELLIGENCE_ROLES,
    triggers: ["open customer identity review", "show customer identity review", "customer identity review",
      "customer identity review kholo", "customer identity review dikhao",
    ],
  },
  {
    id: "pattern_intelligence",
    kind: "navigation",
    label: "Pattern Intelligence",
    route: "/pattern-intelligence",
    roles: INTELLIGENCE_ROLES,
    triggers: ["open pattern intelligence", "show pattern intelligence", "pattern intelligence",
      "pattern intelligence kholo", "pattern intelligence dikhao",
    ],
  },
  // Stock Overview (/stock) is a DIFFERENT page from the existing "stock"
  // QUERY intent below (/stock-intelligence). Deliberately no bare
  // "stock" trigger here — every phrase is "stock overview", longer than
  // the query intent's "open stock"/"show stock"/"current stock", so
  // "open stock overview" resolves here via longest-match-wins, never a
  // false tie with Stock Intelligence.
  {
    id: "stock_overview",
    kind: "navigation",
    label: "Stock Overview",
    route: "/stock",
    roles: STOCK_ROLES,
    triggers: ["stock overview", "open stock overview", "show stock overview", "go to stock overview",
      "stock page kholo", "stock page dikhao",
    ],
  },
  // Same reasoning as stock_overview above — "stock movement" is always
  // longer than any trigger on the existing "stock" query intent, so the
  // full phrase always wins over Stock Intelligence's own triggers.
  {
    id: "stock_movement",
    kind: "navigation",
    label: "Stock Movement",
    route: "/stock-movement",
    roles: STOCK_ROLES,
    triggers: ["stock movement", "open stock movement", "show stock movement", "go to stock movement",
      "stock movement kholo", "stock movement dikhao",
    ],
  },
  {
    id: "import_planning",
    kind: "navigation",
    label: "Import Planning",
    route: "/import-planning",
    roles: TALLY_ROLES,
    triggers: ["open import planning", "show import planning", "import planning",
      "import planning kholo", "import planning dikhao",
    ],
  },
  {
    id: "purchase_history",
    kind: "navigation",
    label: "Purchase History",
    route: "/purchase-history",
    roles: TALLY_ROLES,
    triggers: ["open purchase history", "show purchase history", "purchase history", "purchase history dikhao"],
  },
  {
    id: "historical_intelligence",
    kind: "navigation",
    label: "Historical Intelligence",
    route: "/historical-intelligence",
    roles: INTELLIGENCE_ROLES,
    triggers: ["open historical intelligence", "show historical intelligence", "historical intelligence",
      "historical intelligence kholo", "historical intelligence dikhao",
    ],
  },
  {
    id: "quarter_validation",
    kind: "navigation",
    label: "Quarter Validation",
    route: "/quarter-validation",
    roles: INTELLIGENCE_ROLES,
    triggers: ["open quarter validation", "show quarter validation", "quarter validation",
      "quarter validation kholo", "quarter validation dikhao",
    ],
  },
  {
    id: "predictions",
    kind: "navigation",
    label: "Predictions",
    route: "/predictions",
    roles: INTELLIGENCE_ROLES,
    triggers: ["open predictions", "show predictions", "go to predictions", "predictions",
      "predictions kholo", "predictions dikhao",
    ],
  },
  {
    id: "presentation_maker",
    kind: "navigation",
    label: "Presentation Maker",
    route: "/presentation",
    roles: INTELLIGENCE_ROLES,
    triggers: ["open presentation maker", "show presentation maker", "presentation maker", "open presentation", "make a presentation",
      "presentation maker kholo", "presentation maker dikhao",
    ],
  },
  {
    id: "doc_reader",
    kind: "navigation",
    label: "Doc Reader",
    route: "/doc-reader",
    roles: RAG_SEARCH_ROLES,
    triggers: ["open doc reader", "show doc reader", "go to doc reader", "doc reader", "document reader",
      "doc reader kholo", "doc reader dikhao",
    ],
  },
  {
    id: "rag_search",
    kind: "navigation",
    label: "RAG Search",
    route: "/rag-search",
    roles: RAG_SEARCH_ROLES,
    triggers: ["open rag search", "show rag search", "rag search", "search documents", "document search",
      "rag search kholo", "rag search dikhao",
    ],
  },
  {
    id: "agent_insights",
    kind: "navigation",
    label: "Agent Insights",
    route: "/insights",
    roles: ["md"],
    triggers: ["open agent insights", "show agent insights", "agent insights",
      "agent insights kholo", "agent insights dikhao",
    ],
  },
  {
    id: "recommendations",
    kind: "navigation",
    label: "Recommendations",
    route: "/recommendations",
    roles: INTELLIGENCE_ROLES,
    triggers: ["open recommendations", "show recommendations", "go to recommendations", "recommendations",
      "recommendations kholo", "recommendations dikhao",
    ],
  },
  // roles: [] means "every authenticated role" (checkVoicePermission's own
  // semantics, same idiom critical_issues/alert_history above already
  // use) — matches nav-config.ts's ALL_DESK_ROLES gate on this exact page.
  {
    id: "ai_memory",
    kind: "navigation",
    label: "AI Memory & Privacy",
    route: "/ai-memory",
    roles: [],
    triggers: ["open ai memory", "show ai memory", "ai memory", "ai memory and privacy", "open privacy settings",
      "ai memory kholo", "ai memory dikhao",
    ],
  },
  {
    id: "learning_intelligence",
    kind: "navigation",
    label: "Learning Intelligence",
    route: "/learning-intelligence",
    roles: ["md"],
    triggers: ["open learning intelligence", "show learning intelligence", "learning intelligence",
      "learning intelligence kholo", "learning intelligence dikhao",
    ],
  },
  {
    id: "learning_review",
    kind: "navigation",
    label: "Learning Data Review",
    route: "/learning-review",
    roles: ["md"],
    triggers: ["open learning review", "show learning review", "learning data review", "open learning data review",
      "learning data review kholo", "learning data review dikhao",
    ],
  },
  // Deliberately disjoint from daily_summary/daily_intelligence's own
  // triggers below ("daily business summary", "daily intelligence",
  // "daily briefing") — "report" vs "summary"/"intelligence"/"briefing"
  // are different whole words, so none can ever be mistaken for another.
  {
    id: "daily_report",
    kind: "navigation",
    label: "Daily Business Report",
    route: "/daily-report",
    roles: ["md"],
    triggers: ["open daily business report", "show daily business report", "daily business report", "daily report",
      "daily business report kholo", "daily business report dikhao",
    ],
  },
  {
    id: "quotation_followup",
    kind: "navigation",
    label: "Customer Follow-up",
    route: "/quotation-followup",
    roles: ["md", "desk1", "desk2"],
    triggers: ["open customer follow up", "show customer follow up", "customer follow up", "quotation follow up",
      "customer follow up kholo", "customer follow up dikhao",
    ],
  },
  {
    id: "automation_center",
    kind: "navigation",
    label: "Automation Center",
    route: "/automation",
    roles: ["md"],
    triggers: ["open automation center", "show automation center", "automation center", "open automation",
      "automation center kholo", "automation center dikhao",
    ],
  },
  {
    id: "approval_center",
    kind: "navigation",
    label: "Approval Center",
    route: "/approvals",
    roles: ["md"],
    triggers: ["open approval center", "show approval center", "approval center", "open approvals", "show approvals",
      "approvals kholo", "approvals dikhao",
    ],
  },
  {
    id: "action_center",
    kind: "navigation",
    label: "Action Center",
    route: "/action-center",
    roles: ["md"],
    triggers: ["open action center", "show action center", "action center",
      "action center kholo", "action center dikhao",
    ],
  },
  // "check email"/"check my email" are deliberately disjoint from
  // blocked_email's own "send email"/"send an email" triggers below —
  // different leading verb, so opening Gmail can never be mistaken for
  // the blocked send-email action.
  {
    id: "gmail",
    kind: "navigation",
    label: "Gmail",
    route: "/gmail",
    roles: RAG_SEARCH_ROLES,
    triggers: ["open gmail", "show gmail", "go to gmail", "gmail", "check email", "check my email",
      "gmail kholo", "gmail dikhao",
    ],
  },

  // ------------------------------------------------------------------
  // Hybrid: speak a real, concise result AND navigate to the detail page.
  // Reuses Phases 1/3/4/5's existing composed endpoints — no new
  // calculation anywhere in this file or its intent handlers.
  // ------------------------------------------------------------------
  {
    id: "stock",
    kind: "query",
    label: "Stock Intelligence",
    route: "/stock-intelligence",
    roles: STOCK_ROLES,
    triggers: [
      "open stock", "show stock", "stock status", "take me to stock", "open inventory", "show inventory",
      "how is the stock", "how is stock", "any stock alerts", "stock alerts", "current stock",
      "show low stock items", "low stock items",
      // Phase 27 — high-confidence Hinglish/Indian-English variants.
      "stock kitna hai", "which stock is low",
    ],
  },
  {
    id: "outstanding",
    kind: "query",
    label: "Outstanding Intelligence",
    route: "/outstanding",
    roles: ACCOUNTS_ROLES,
    triggers: [
      "open outstanding", "show outstanding", "outstanding status", "take me to outstanding",
      "what is today's outstanding", "what is the outstanding", "tell me the outstanding amount",
      "show current outstanding", "current outstanding", "outstanding summary",
      // Phase 27 — high-confidence Hinglish/Indian-English variants for the
      // same real intent, not a new command: same route, same permission,
      // same response builder.
      "what's the outstanding", "what's our outstanding", "kitna outstanding hai", "outstanding kitna hai",
    ],
  },
  {
    id: "daily_summary",
    kind: "query",
    label: "Daily Business Summary",
    route: "/dashboard",
    // The underlying endpoint (POST /agent-core-test/daily-summary) is
    // md-only server-side (see fastapi_service/routers/agent_core_test.py's
    // own _require_md check) — this intent mirrors that exactly, not a
    // separately-invented restriction.
    roles: ["md"],
    triggers: [
      "today's business summary", "give me today's business summary", "today's business status",
      "business summary", "daily business summary", "show today's business status",
      "how is business today", "how is business",
    ],
  },
  // Smart Features Phase 8 Part 7 — sourced from the SAME md-only
  // ["daily-summary"] response the Command Center's Sales Attention
  // Summary card already renders (SalesIntelligenceAgent's real findings +
  // real freshness_warning) — no new calculation. Trigger phrases are all
  // longer than the existing bare "sales" navigation trigger, so
  // longest-match-wins resolves "how are sales" to this intent, never the
  // Sales nav page, without any invented ambiguity.
  {
    id: "sales_summary",
    kind: "query",
    label: "Sales Attention Summary",
    route: "/command-center",
    roles: ["md"],
    triggers: ["how are sales", "how is sales", "sales summary", "how are sales doing"],
  },
  {
    id: "quotation_intelligence",
    kind: "query",
    label: "Quotation Intelligence",
    route: "/quotations",
    roles: QUOTATION_ROLES,
    triggers: [
      "show quotation intelligence", "quotation intelligence", "any duplicate quotations",
      "duplicate quotations", "quotation status",
      // Phase 27 — high-confidence Hinglish variant.
      "quotation ka status kya hai",
    ],
  },
  // Smart Features Phase 7 — Smart Alert Center. roles: [] means "every
  // authenticated role" (checkVoicePermission's own semantics — see
  // voice-permissions.ts), not "unrestricted": the Alert Center page itself
  // (app/(dashboard)/alert-center/page.tsx) internally shows each role only
  // the categories its OWN existing role already permits (ACCOUNTS_ROLES,
  // STOCK_ROLES, QUOTATION_ROLES, md-only for automation/data-quality) — the
  // same real gates, never a new permission. See VOICE_PERMISSION_MATRIX.md.
  {
    id: "critical_issues",
    kind: "query",
    label: "Alert Center",
    route: "/alert-center",
    roles: [],
    triggers: [
      "show critical issues", "critical issues", "show alerts", "alert center", "any alerts", "show critical alerts",
      "what needs my attention", "what needs attention",
      // Phase 12, Part 6/9 — same real alert union, phrased as "risks"
      // rather than "issues"/"attention". Same route, same data, no new logic.
      "what are today's biggest risks", "today's biggest risks", "biggest risks today", "top business risks",
    ],
  },
  // Phase 12, Part 9 — reuses the exact per-product movement_classification
  // already computed for /stock-intelligence's Products tab (no new
  // calculation, no velocity_score).
  {
    id: "fast_moving_products",
    kind: "query",
    label: "Fast-Moving Products",
    route: "/stock-intelligence",
    roles: STOCK_ROLES,
    // Triggers are written already-normalized (no hyphen) since
    // normalizeTranscript strips punctuation including hyphens before
    // matching — a literal "-" in a trigger would never match.
    triggers: ["show fast moving products", "fast moving products", "which products are fast moving", "what is selling fast"],
  },
  {
    id: "no_movement_products",
    kind: "query",
    label: "No Recent Movement Products",
    route: "/stock-intelligence",
    roles: STOCK_ROLES,
    triggers: [
      "which products have no recent movement", "no recent movement products", "no movement products",
      "which products have not moved recently",
    ],
  },
  // Phase 12, Part 9 — reuses OutstandingAgent's existing collection-
  // priority ranking (the same customers[] the /outstanding page already
  // shows) — no new ranking. "why_priority" is a Voice Follow-Up Rule
  // intent: it only answers using the context this intent's own most
  // recent real fetch already produced — see use-voice-commands.ts.
  {
    id: "follow_up_priority",
    kind: "query",
    label: "Collection Follow-Up Priority",
    route: "/outstanding",
    roles: ACCOUNTS_ROLES,
    triggers: ["who should i follow up with today", "who should i follow up with", "follow up priority", "collection priority today"],
  },
  {
    id: "why_priority",
    kind: "query",
    label: "Why This Customer Is A Priority",
    route: "/outstanding",
    roles: ACCOUNTS_ROLES,
    // Deliberately no bare "why" trigger: a 3-character word-boundary match
    // would also fire inside unrelated sentences containing "why" (e.g. "why
    // is stock low") and could win by default if nothing else matches
    // longer — every trigger here is a full, specific phrase instead.
    triggers: ["why is this customer a priority", "why is this a priority", "why them", "why this one"],
  },
  // Smart Features Phase 9 Part G — Alert History. roles: [] for the same
  // reason as critical_issues above: the /alert-history page and its
  // backing endpoint (agent_core/alerts/alert_lifecycle_service.py) each
  // already filter every record to only the categories the speaker's real
  // role is authorized for — voice never bypasses or duplicates that
  // check, it just triggers the same authorized fetch. `data_quality` is
  // not part of persisted lifecycle history at all (Phase 9 Decision 2),
  // so it is never spoken about here either.
  {
    id: "alert_history",
    kind: "query",
    label: "Alert History",
    route: "/alert-history",
    roles: [],
    triggers: [
      "show alert history", "alert history", "what issues are still active",
      "which alerts have been active the longest", "show resolved issues",
      "which problems came back", "any problem coming back repeatedly", "any recurring problems",
    ],
  },
  // MASTER TASK v3, Part 6 — Business Report Digest preview + TEST MODE
  // outbox (/business-report-digest). Deliberately NOT labeled/triggered
  // as "Daily Business Report" — that exact label/route already belongs
  // to the pre-existing Phase 57 /daily-report config page (id
  // "daily_report" below), a completely different feature. md-only,
  // matches this page's own RequireRole(["md"]) gate.
  {
    id: "business_report_digest",
    kind: "navigation",
    label: "Business Report Digest",
    route: "/business-report-digest",
    roles: ["md"],
    triggers: [
      "open report digest", "show report digest", "report digest",
      "open business report digest", "show business report digest", "business report digest",
      "show test mode outbox", "open test mode outbox",
      "business report digest kholo", "business report digest dikhao",
    ],
  },
  // MASTER TASK v3, Part 2 built this page but never added a voice
  // intent for it — found and fixed alongside the real gap above (same
  // "every real nav-config.ts route reachable" test caught both).
  {
    id: "data_accuracy",
    kind: "navigation",
    label: "Data Accuracy",
    route: "/data-accuracy",
    roles: ["md"],
    triggers: ["open data accuracy", "show data accuracy", "data accuracy", "check data accuracy",
      "data accuracy kholo", "data accuracy dikhao",
    ],
  },

  // ------------------------------------------------------------------
  // Structurally blocked — recognized on purpose so the user gets an
  // honest "not supported" instead of a generic "I didn't understand."
  // None of these routes anywhere: they exist only so the matcher can
  // name the refusal.
  // ------------------------------------------------------------------
  {
    id: "blocked_payment",
    kind: "blocked",
    label: "Payment",
    roles: [],
    triggers: ["pay", "make a payment", "transfer money", "send money", "process payment"],
    blockedReason: "Voice cannot make payments or financial transfers. This must be done through the existing, authorized workflow.",
  },
  {
    id: "blocked_invoice",
    kind: "blocked",
    label: "Invoice modification",
    roles: [],
    triggers: ["create an invoice", "create invoice", "modify invoice", "change invoice", "delete invoice"],
    blockedReason: "Voice cannot create or modify invoices. Use the existing Invoices page.",
  },
  {
    id: "blocked_tally_write",
    kind: "blocked",
    label: "Tally write",
    roles: [],
    triggers: ["modify tally", "write to tally", "update tally", "change tally"],
    blockedReason: "Voice cannot write to Tally. This must be done through the existing, authorized workflow.",
  },
  {
    id: "blocked_balance",
    kind: "blocked",
    label: "Balance modification",
    roles: [],
    triggers: ["modify balance", "change balance", "adjust balance", "modify outstanding", "change outstanding amount"],
    blockedReason: "Voice cannot modify outstanding or balance figures — these are read-only through voice.",
  },
  {
    id: "blocked_purchase",
    kind: "blocked",
    label: "Purchase execution",
    roles: [],
    triggers: ["create a purchase order", "create purchase order", "place an order", "buy stock", "order stock"],
    blockedReason: "Voice cannot create purchase orders or execute purchases.",
  },
  {
    id: "blocked_whatsapp",
    kind: "blocked",
    label: "WhatsApp message",
    roles: [],
    triggers: ["send whatsapp", "send a whatsapp message", "whatsapp the customer", "whatsapp customer"],
    blockedReason: "Voice cannot send WhatsApp messages.",
  },
  {
    id: "blocked_email",
    kind: "blocked",
    label: "Email",
    roles: [],
    triggers: ["send email", "send an email", "email the customer", "email customer"],
    blockedReason: "Voice cannot send emails.",
  },
];

// Phase 15 — Voice Discoverability Audit. The existing "unknown command"
// suggestion list (a static array in command-matcher.ts, removed in Phase
// 17 once role-aware — see PHASE16/17's voice reports) was only shown
// reactively, after a failed match. This helper answers "what
// can THIS role actually say" proactively, straight from the same
// VOICE_INTENTS/roles data every match and permission check already uses
// — no new intents, no new permissions, nothing invented. "blocked" kind
// intents are excluded: they are demonstrations of an intentionally
// unsupported action, not something to suggest as usable.
export function getAvailableVoiceIntents(role: Role | undefined): VoiceIntent[] {
  if (!role) return [];
  return VOICE_INTENTS.filter(
    (intent) => intent.kind !== "blocked" && (intent.roles.length === 0 || intent.roles.includes(role))
  );
}
