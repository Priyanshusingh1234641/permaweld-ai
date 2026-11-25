"use client";
import * as React from "react";
import Link from "next/link";
import { ArrowRight, FileDown, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { downloadReportPdf } from "@/lib/api/reports";
import { downloadBlob } from "@/lib/utils/download";
import { buildNavigationHref, describeUiAction } from "@/lib/actions/action-registry";
import { useVoiceStore } from "@/stores/voice-store";
import type { UiAction } from "@/types/ai-chat";

// Phase 72 — the ONE place a validated UiAction (see action-registry.ts's
// isValidUiAction — the caller is responsible for validating before
// rendering this) becomes an actual on-screen affordance. Two kinds only:
// a plain <Link> to an existing page (OPEN_*) or a PDF download button
// reusing the EXISTING downloadReportPdf()/downloadBlob() pair
// (components/reports/report-card.tsx already uses this exact same pair —
// this is a more compact inline variant for the chat transcript, not a
// second download mechanism). Never anything else; never arbitrary HTML,
// never eval, never a raw href built from unvalidated text.
//
// Each actually-completed action (a navigation click, or a successful PDF
// download) is also recorded into the EXISTING session-only voiceStore
// history (Phase 6) — reused unchanged, not a new store — so the Command
// Deck's Actions tab shows a real "10:30 Open customer: ABC Engineers —
// Completed" entry for TEXT-chat-triggered actions too, not only voice
// ones. "navigated"/"answered" are both pre-existing VoiceExecutionKind
// values (types/voice.ts) — deliberately reused rather than widening that
// shared union for one new case.
function pdfFilename(action: Extract<UiAction, { type: `GENERATE_${string}` }>): string {
  switch (action.type) {
    case "GENERATE_QUOTATION_PDF":
      return `Quotation_${action.parameters.quote_no.replace(/[/\\]/g, "_")}.pdf`;
    case "GENERATE_CUSTOMER_HISTORY_PDF":
      return `${action.parameters.display_name.replace(/\s+/g, "_")}_History.pdf`;
    case "GENERATE_SALES_REPORT_PDF":
      return `Sales_Report_${action.parameters.month || "current"}_${action.parameters.year || ""}.pdf`;
    case "GENERATE_STOCK_REPORT_PDF":
      return "Stock_Report.pdf";
  }
}

function PdfActionButton({ action }: { action: Extract<UiAction, { type: `GENERATE_${string}` }> }) {
  const [state, setState] = React.useState<"idle" | "loading" | "error">("idle");
  const addHistoryEntry = useVoiceStore((s) => s.addHistoryEntry);

  async function handleClick() {
    setState("loading");
    try {
      const { blob } = await downloadReportPdf(action.parameters.download_url);
      downloadBlob(blob, pdfFilename(action));
      setState("idle");
      addHistoryEntry({ id: crypto.randomUUID(), timestamp: new Date().toISOString(), transcript: describeUiAction(action), resultSummary: "Completed", executionKind: "answered" });
    } catch {
      setState("error");
      addHistoryEntry({ id: crypto.randomUUID(), timestamp: new Date().toISOString(), transcript: describeUiAction(action), resultSummary: "Couldn't complete", executionKind: "error" });
    }
  }

  return (
    <div className="flex items-center gap-2">
      <Button size="sm" variant="secondary" onClick={handleClick} disabled={state === "loading"}>
        {state === "loading" ? <Loader2 className="mr-1.5 size-3.5 animate-spin" /> : <FileDown className="mr-1.5 size-3.5" />}
        {state === "loading" ? "Generating…" : describeUiAction(action)}
      </Button>
      {state === "error" && <span className="text-xs text-danger">Could not generate the PDF.</span>}
    </div>
  );
}

function NavigationActionLink({ action, href }: { action: UiAction; href: string }) {
  const addHistoryEntry = useVoiceStore((s) => s.addHistoryEntry);
  return (
    <Button asChild size="sm" variant="outline">
      <Link
        href={href}
        onClick={() => addHistoryEntry({ id: crypto.randomUUID(), timestamp: new Date().toISOString(), transcript: describeUiAction(action), resultSummary: "Completed", executionKind: "navigated" })}
      >
        {describeUiAction(action)} <ArrowRight className="ml-1.5 size-3.5 text-accent" />
      </Link>
    </Button>
  );
}

export function UiActionCard({ action }: { action: UiAction }) {
  if (action.type.startsWith("GENERATE_")) {
    return <PdfActionButton action={action as Extract<UiAction, { type: `GENERATE_${string}` }>} />;
  }
  const href = buildNavigationHref(action);
  if (!href) return null;
  return <NavigationActionLink action={action} href={href} />;
}
