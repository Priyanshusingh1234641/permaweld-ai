"use client";
import { AlertTriangle, FileSpreadsheet } from "lucide-react";
import type { ContributionCoverage } from "@/types/contribution";
import { formatCompactInr, formatInr } from "@/lib/utils/format";

// THE most important element on this page.
//
// Roughly a third of a quarter's invoice-line sales still cannot be
// costed, so every contribution figure here is partial. A reader who
// takes one of these totals for the whole business will draw the wrong
// conclusion, and the person most likely to do that is the MD, reading
// quickly.
//
// So this banner is rendered on EVERY tab, above the figures, never
// collapsed and never behind a tooltip. Its wording comes from the
// BACKEND (`coverage.headline`), written once in
// fastapi_service/routers/contribution.py, so the screen and what
// PermaBot says in English can never drift apart.
export function CoverageBanner({ coverage }: { coverage: ContributionCoverage }) {
  const pct = coverage.coverage_pct;
  // Under half the period's sales costed is a genuinely weak basis for
  // any conclusion, so it reads as a warning rather than a note.
  const weak = pct !== null && pct < 50;

  return (
    <div
      role="note"
      aria-label="How much of this period's sales these figures cover"
      data-testid="coverage-banner"
      className={`rounded-[var(--radius-control)] border px-4 py-3 text-sm ${
        weak
          ? "border-warning/40 bg-warning-soft text-warning"
          : "border-border bg-muted/40 text-foreground"
      }`}
    >
      <div className="flex items-start gap-2">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
        <div className="space-y-1">
          <p className="font-medium">
            {pct === null ? "Nothing to cost in this period." : `Covers ${Math.round(pct)}% of sales`}
            {pct !== null && (
              <span className="font-normal">
                {" "}— imports need item details, see{" "}
                <span className="font-mono text-xs">landed_costs.xlsx</span>
              </span>
            )}
          </p>
          <p className="text-xs opacity-90">{coverage.headline}</p>
          {/* The cost basis, stated outright rather than behind a
              tooltip — same reasoning as the coverage line above it.
              Most costed figures on this page come from Tally's average
              cost, which is a stock valuation rate and not an invoice,
              so the MD must see both that they are estimates and the
              date that rate was read. */}
          <p data-testid="cost-as-of-note" className="text-xs font-medium opacity-90">
            {coverage.cost_as_of_note}
          </p>
          <dl className="mt-1 flex flex-wrap gap-x-5 gap-y-1 text-xs">
            <div>
              <dt className="inline opacity-70">Sales we could cost: </dt>
              <dd className="inline font-medium">{formatInr(coverage.sales_costed ?? 0)}</dd>
            </div>
            <div>
              <dt className="inline opacity-70">Could not cost: </dt>
              <dd className="inline font-medium">{formatInr(coverage.sales_uncosted_goods ?? 0)}</dd>
            </div>
            <div>
              <dt className="inline opacity-70">Services (no cost of goods): </dt>
              <dd className="inline font-medium">{formatInr(coverage.sales_services ?? 0)}</dd>
            </div>
          </dl>
        </div>
      </div>
    </div>
  );
}

/** Shown when a sheet the company must fill is still empty. Says what is
 *  missing and what it would unlock — never just "no data". */
export function MissingSheetNotice({
  sheet,
  reason,
  unlocks,
}: {
  sheet: string;
  reason: string;
  unlocks: string;
}) {
  return (
    <div
      data-testid="missing-sheet-notice"
      className="rounded-[var(--radius-control)] border border-border bg-muted/40 px-4 py-4 text-sm"
    >
      <div className="flex items-start gap-2">
        <FileSpreadsheet className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" aria-hidden />
        <div className="space-y-2">
          <p className="font-medium">Not available yet — we need one file</p>
          <p className="text-xs text-muted-foreground">{reason}</p>
          <p className="text-xs">
            <span className="font-medium">What to do: </span>
            fill <span className="font-mono">{sheet}</span> and this fills in by itself.
          </p>
          <p className="text-xs text-muted-foreground">
            <span className="font-medium">What it shows once filled: </span>
            {unlocks}
          </p>
        </div>
      </div>
    </div>
  );
}

/** A compact "no cost for this one" marker used inside tables. Never a
 *  zero and never a blank cell — both read as "the margin is nil". */
export function NoCostCell({ reason }: { reason?: string }) {
  return (
    <span className="text-xs text-muted-foreground" title={reason}>
      no cost available
    </span>
  );
}

export function compactOrDash(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : formatCompactInr(value);
}
