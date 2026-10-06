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
      return null; // these render a PDF download card, not a navigation link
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
  }
}
