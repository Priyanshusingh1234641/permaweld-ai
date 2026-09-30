import { formatInr } from "@/lib/utils/format";
import { calcGst } from "@/lib/domain/quotation";

// Direct port of web/src/components/GstBreakdown.tsx — same calculation,
// same Karnataka-vs-outside-Karnataka split (CGST+SGST vs IGST), reused by
// Quotation/Invoices/Data Entry once migrated. Pure presentation — no
// business logic beyond the same arithmetic the legacy component already
// used (never duplicated into a backend call).
//
// Smart Features Phase 5: the arithmetic itself now lives in
// lib/domain/quotation.ts's calcGst() so SmartQuotationPanel's
// duplicate-check/validation logic can reuse the identical numbers this
// component displays — same inputs produce the exact same outputs as
// before this refactor (see tests/quotation-calculations.test.ts).
export function GstBreakdown({ value, state, gstPct }: { value: number; state: string; gstPct: number }) {
  if (value <= 0) return null;

  const halfPct = Math.round((gstPct / 2) * 10) / 10;
  const { isKarnataka, cgst, sgst, igst, grandTotal } = calcGst(value, state, gstPct);

  if (isKarnataka) {
    const gstTotal = cgst + sgst;
    return (
      <div className="mb-4">
        <p className="mb-2 rounded-[var(--radius-control)] bg-success-soft px-3 py-1.5 text-xs text-success">
          Karnataka → CGST + SGST
        </p>
        <div className="grid grid-cols-5 gap-2 rounded-[var(--radius-control)] border border-border bg-surface-muted p-3 text-center text-xs">
          <Cell label="Value" value={value} />
          <Cell label={`CGST (${halfPct}%)`} value={cgst} />
          <Cell label={`SGST (${halfPct}%)`} value={sgst} />
          <Cell label="GST Total" value={gstTotal} />
          <Cell label="Grand Total" value={grandTotal} strong />
        </div>
      </div>
    );
  }

  return (
    <div className="mb-4">
      <p className="mb-2 rounded-[var(--radius-control)] bg-warning-soft px-3 py-1.5 text-xs text-warning">
        Outside Karnataka → IGST
      </p>
      <div className="grid grid-cols-4 gap-2 rounded-[var(--radius-control)] border border-border bg-surface-muted p-3 text-center text-xs">
        <Cell label="Value" value={value} />
        <Cell label={`IGST (${gstPct}%)`} value={igst} />
        <Cell label="GST Total" value={igst} />
        <Cell label="Grand Total" value={grandTotal} strong />
      </div>
    </div>
  );
}

function Cell({ label, value, strong }: { label: string; value: number; strong?: boolean }) {
  return (
    <div>
      <div className="text-muted-foreground">{label}</div>
      <div className={`tabular-nums font-semibold ${strong ? "text-accent" : "text-foreground"}`}>{formatInr(value)}</div>
    </div>
  );
}
