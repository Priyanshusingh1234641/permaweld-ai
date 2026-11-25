import type { UiAction } from "@/types/ai-chat";

// Phase 72 — the frontend's own independent allowlist gate. Mirrors
// agent_core/llm/actions.py's ACTION_PARAM_SCHEMA exactly (see that
// module's docstring for the full three-gate chain of trust: build on the
// backend, re-validate in agent_core/llm/client.py, re-validate again
// here). There is no code path in this file — or anywhere else in the
// frontend — that takes a free-form string from Claude's answer text and
// turns it into a route change or a fetch: every action must already be
// one of the exact shapes below, constructed server-side from data a
// trusted tool already resolved.
//
// isValidUiAction() duplicates the shape check at runtime (never trusts
// that "the backend already validated it") because this is the LAST gate
// before a route change or a file download actually happens in the
// browser — defense in depth, not a redundant no-op.
const ACTION_PARAM_KEYS: Record<UiAction["type"], readonly string[]> = {
  OPEN_CUSTOMER: ["canonical_customer_id", "display_name"],
  OPEN_QUOTATION: ["quote_no"],
  OPEN_INVOICE: ["invoice_no"],
  GENERATE_QUOTATION_PDF: ["quote_no", "download_url"],
  GENERATE_CUSTOMER_HISTORY_PDF: ["canonical_customer_id", "display_name", "download_url"],
  GENERATE_SALES_REPORT_PDF: ["month", "year", "download_url"],
  // Phase 83A
  GENERATE_STOCK_REPORT_PDF: ["download_url"],
  // Phase 75 — flat navigation, no parameters.
  OPEN_OUTSTANDING: [],
  OPEN_SALES: [],
  OPEN_STOCK: [],
  OPEN_AUTOMATION_CENTER: [],
  // Phase 77
  OPEN_PURCHASE_HISTORY: ["canonical_customer_id", "display_name"],
  // Phase 83A — backfilled flat navigation for 5 previously answer-only tools.
  OPEN_RECOMMENDATIONS: [],
  OPEN_COMMAND_CENTER: [],
  OPEN_TALLY: [],
  OPEN_FORECASTING: [],
  OPEN_AI_MEMORY: [],
};

export function isValidUiAction(value: unknown): value is UiAction {
  if (typeof value !== "object" || value === null) return false;
  const candidate = value as { type?: unknown; parameters?: unknown; risk_level?: unknown };
  if (typeof candidate.type !== "string" || !(candidate.type in ACTION_PARAM_KEYS)) return false;
  if (candidate.risk_level !== "READ_ONLY") return false;
  if (typeof candidate.parameters !== "object" || candidate.parameters === null) return false;
  const required = ACTION_PARAM_KEYS[candidate.type as UiAction["type"]];
  const actualKeys = Object.keys(candidate.parameters as object);
  return required.length === actualKeys.length && required.every((k) => actualKeys.includes(k));
}

// Pure, hook-free route builders — only for the three navigation action
// types (PDF actions are rendered via the existing ReportCard component
// instead; see components/chat/ui-action-card.tsx). Every target page
// already exists; nothing here invents a new route.
export function buildNavigationHref(action: UiAction): string | null {
  switch (action.type) {
    case "OPEN_CUSTOMER":
      return `/customer-lookup?customer=${encodeURIComponent(action.parameters.display_name)}`;
    case "OPEN_QUOTATION":
      return `/quotations?quote=${encodeURIComponent(action.parameters.quote_no)}`;
    case "OPEN_INVOICE":
      return `/invoices?invoice=${encodeURIComponent(action.parameters.invoice_no)}`;
    case "GENERATE_QUOTATION_PDF":
    case "GENERATE_CUSTOMER_HISTORY_PDF":
    case "GENERATE_SALES_REPORT_PDF":
    case "GENERATE_STOCK_REPORT_PDF":
      return null; // these render a PDF download card, not a navigation link
    // Phase 75 — flat navigation to an existing page; real routes
    // verified against next-app/app/(dashboard)/ before adding these
    // (automation/, outstanding/, sales-intelligence/, stock-intelligence/
    // all exist). sales-intelligence/stock-intelligence (not the plain
    // sales/stock pages) are the correct destinations — they match what
    // get_sales_intelligence/get_inventory_intelligence actually return
    // ("Sales Intelligence Agent" findings, stock health/reorder
    // recommendations), confirmed by reading each page's own header.
    case "OPEN_OUTSTANDING":
      return "/outstanding";
    case "OPEN_SALES":
      return "/sales-intelligence";
    case "OPEN_STOCK":
      return "/stock-intelligence";
    case "OPEN_AUTOMATION_CENTER":
      return "/automation";
    // Phase 77 — "party" (not "customer") deliberately: this page's own
    // query param is named to match what the data actually is (whoever
    // Permaweld transacted with on a Purchase voucher), never conflated
    // with the unrelated "customer" concept /customer-lookup's own
    // ?customer= param already uses.
    case "OPEN_PURCHASE_HISTORY":
      return `/purchase-history?party=${encodeURIComponent(action.parameters.display_name)}`;
    // Phase 83A — flat navigation backfilled onto 5 previously
    // answer-only tools (Phase 83 audit Part D). Each destination
    // verified against the real page/hook that actually renders that
    // tool's own data before adding these — see each tool executor's own
    // comment in agent_core/llm/tools.py / fastapi_service/routers/
    // ai_chat.py for the exact match.
    case "OPEN_RECOMMENDATIONS":
      return "/recommendations";
    case "OPEN_COMMAND_CENTER":
      return "/command-center";
    case "OPEN_TALLY":
      return "/tally";
    case "OPEN_FORECASTING":
      return "/forecasting";
    case "OPEN_AI_MEMORY":
      return "/ai-memory";
  }
}

// Short, human-readable label for the Actions-tab history and the inline
// chat action card — never exposes a raw internal id/path to the user.
export function describeUiAction(action: UiAction): string {
  switch (action.type) {
    case "OPEN_CUSTOMER":
      return `Open customer: ${action.parameters.display_name}`;
    case "OPEN_QUOTATION":
      return `Open quotation: ${action.parameters.quote_no}`;
    case "OPEN_INVOICE":
      return `Open invoice: ${action.parameters.invoice_no}`;
    case "GENERATE_QUOTATION_PDF":
      return `Generate PDF: Quotation ${action.parameters.quote_no}`;
    case "GENERATE_CUSTOMER_HISTORY_PDF":
      return `Generate PDF: ${action.parameters.display_name} history`;
    case "GENERATE_SALES_REPORT_PDF":
      return `Generate PDF: Sales report${action.parameters.month ? ` (${action.parameters.month})` : ""}`;
    case "GENERATE_STOCK_REPORT_PDF":
      return "Generate PDF: Stock report";
    case "OPEN_OUTSTANDING":
      return "Open Outstanding";
    case "OPEN_SALES":
      return "Open Sales Intelligence";
    case "OPEN_STOCK":
      return "Open Stock Intelligence";
    case "OPEN_AUTOMATION_CENTER":
      return "Open Automation Center";
    case "OPEN_PURCHASE_HISTORY":
      return `Open purchase history: ${action.parameters.display_name}`;
    case "OPEN_RECOMMENDATIONS":
      return "Open Recommendations";
    case "OPEN_COMMAND_CENTER":
      return "Open Command Center";
    case "OPEN_TALLY":
      return "Open Live Tally";
    case "OPEN_FORECASTING":
      return "Open Forecasting";
    case "OPEN_AI_MEMORY":
      return "Open AI Memory & Privacy";
  }
}
