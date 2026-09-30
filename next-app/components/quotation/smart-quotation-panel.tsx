"use client";
import { AlertTriangle, CheckCircle2, SearchCheck } from "lucide-react";
import { useDuplicateCheck } from "@/hooks/use-duplicate-check";
import { calcGst, calcQuotationTotals, validateQuotationInputs } from "@/lib/domain/quotation";
import type { QuotationClient, QuotationItem } from "@/types/quotation";

// Smart Features Phase 5 — Live Calculation Validation + Duplicate
// Detection, shown alongside the existing GstBreakdown (untouched). Every
// number here comes from the same calcQuotationTotals/calcGst functions
// GstBreakdown itself now uses — no second calculation. Duplicate check
// reuses the existing useDuplicateCheck hook (kind: "quotation", added
// this phase) — advisory only, never blocks Generate.
export function SmartQuotationPanel({
  category,
  client,
  items,
  svc,
  addPf,
}: {
  category: "Product" | "Service";
  client: QuotationClient;
  items: QuotationItem[];
  svc: { qty: number; rate: number };
  addPf: boolean;
}) {
  const warnings = validateQuotationInputs({ category, client, items, svc });
  const { subFinal } = calcQuotationTotals({ category, items, svc, addPf });
  const { grandTotal } = calcGst(subFinal, client.state);

  const duplicateEnabled = client.name.trim().length > 0 && subFinal > 0;
  const today = new Date().toISOString().slice(0, 10);
  const duplicate = useDuplicateCheck(
    "quotation",
    { client_name: client.name, entry_date: today, grand_total: String(Math.round(grandTotal)) },
    duplicateEnabled
  );

  return (
    <div className="space-y-3 rounded-[var(--radius-control)] border border-border bg-surface-muted/40 p-4">
      <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Smart Quotation Intelligence</p>

      {warnings.length === 0 ? (
        <p className="flex items-center gap-1.5 text-sm text-success">
          <CheckCircle2 className="size-4" /> No validation warnings.
        </p>
      ) : (
        <ul className="space-y-1">
          {warnings.map((w, i) => (
            <li key={i} className="flex items-start gap-1.5 text-sm text-warning">
              <AlertTriangle className="mt-0.5 size-3.5 shrink-0" /> {w.message}
            </li>
          ))}
        </ul>
      )}

      {duplicateEnabled && (
        <div className="flex items-start gap-1.5 text-xs">
          <SearchCheck className="mt-0.5 size-3.5 shrink-0 text-muted-foreground" />
          {duplicate === null ? (
            <span className="text-muted-foreground">Checking for similar quotations…</span>
          ) : duplicate.found ? (
            <div className="rounded-[var(--radius-control)] border border-warning/30 bg-warning-soft px-2 py-1.5 text-warning">
              <p className="font-medium">POSSIBLE DUPLICATE</p>
              {duplicate.messages.map((m, i) => (
                <p key={i}>{m}</p>
              ))}
              <p className="mt-1 italic">This is advisory only — it does not block generating this quotation.</p>
            </div>
          ) : (
            <span className="text-success">NO SIMILAR QUOTATION FOUND</span>
          )}
        </div>
      )}
    </div>
  );
}
