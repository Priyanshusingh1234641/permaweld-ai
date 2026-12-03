"use client";
import * as React from "react";
import { ArrowRight, ExternalLink } from "lucide-react";
import { useRecordChain } from "@/hooks/use-tender";
import { formatInr } from "@/lib/utils/format";
import type { AwardedRecord } from "@/types/tender";

// Mani's 21 May email: "from any record see its chain Quotation <-> Awarded
// <-> Sales with clickable links".
//
// Reads GET /api/tender/chain/:offerNo, which joins all three stores by
// offer number. Every stage is always rendered — a missing one says "not
// yet" rather than disappearing, so the user can see where the chain
// actually stops instead of guessing.

function Stage({
  label,
  children,
  done,
}: {
  label: string;
  children: React.ReactNode;
  done: boolean;
}) {
  return (
    <div
      className={`min-w-0 flex-1 rounded-[var(--radius-control)] border p-3 ${
        done ? "border-accent/30 bg-accent-soft" : "border-dashed border-border bg-surface-muted"
      }`}
    >
      <p className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">{label}</p>
      <div className="text-xs text-foreground">{children}</div>
    </div>
  );
}

export function LinkedRecordsPanel({ offerNo }: { offerNo: string }) {
  const { data, isLoading, isError } = useRecordChain(offerNo);

  if (!offerNo) return null;
  if (isLoading) return <p className="text-xs text-muted-foreground">Loading linked records…</p>;
  if (isError) return <p className="text-xs text-muted-foreground">Could not load the linked records for {offerNo}.</p>;
  if (!data) return null;

  const quotation = data.quotation;
  const awarded = data.awarded as (AwardedRecord & { created_by?: string }) | null;

  return (
    <div>
      <h4 className="mb-2 text-xs font-semibold tracking-wide text-muted-foreground">
        Linked records for {data.offer_no}
      </h4>
      {/* Stacks on a phone, sits in a row with arrows on desktop. */}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-stretch">
        <Stage label={quotation?.source === "tender" ? "Tender" : "Quotation"} done={Boolean(quotation)}>
          {quotation ? (
            <>
              <p className="font-medium">{quotation.offer_no}</p>
              <p className="text-muted-foreground">
                {quotation.client_name || "No client name"} · {quotation.date || "No date"}
              </p>
              <p className="text-muted-foreground">
                {formatInr(quotation.value)} · {quotation.status}
              </p>
              <a
                href={
                  quotation.source === "tender" ? "/tender" : `/quotations?quote=${encodeURIComponent(quotation.offer_no)}`
                }
                className="mt-1 inline-flex items-center gap-1 font-medium text-success underline"
              >
                Open <ExternalLink size={11} />
              </a>
            </>
          ) : (
            <p className="text-muted-foreground">No quotation or tender found with this number.</p>
          )}
        </Stage>

        <div className="hidden items-center sm:flex">
          <ArrowRight size={14} className="text-muted-foreground" />
        </div>

        <Stage label="Awarded" done={data.is_awarded}>
          {awarded ? (
            <>
              <p className="font-medium">P.O. {awarded.po_no || "not recorded"}</p>
              <p className="text-muted-foreground">{formatInr(Number(awarded.awarded_value) || 0)} awarded</p>
              <p className="text-muted-foreground">{awarded.po_date || "No date"}</p>
              <a href="/tender" className="mt-1 inline-flex items-center gap-1 font-medium text-success underline">
                Open <ExternalLink size={11} />
              </a>
            </>
          ) : (
            <p className="text-muted-foreground">Not awarded yet.</p>
          )}
        </Stage>

        <div className="hidden items-center sm:flex">
          <ArrowRight size={14} className="text-muted-foreground" />
        </div>

        <Stage label="Sales Invoices" done={data.invoice_count > 0}>
          {data.invoice_count > 0 ? (
            <>
              <p className="font-medium">
                {data.invoice_count} invoice{data.invoice_count === 1 ? "" : "s"}
              </p>
              <p className="text-muted-foreground">{formatInr(data.invoice_total)} invoiced</p>
              <ul className="mt-1 space-y-0.5">
                {data.invoices.slice(0, 3).map((inv) => (
                  <li key={String(inv.invoice_no)} className="text-muted-foreground">
                    {String(inv.invoice_no)} · {formatInr(Number(inv.grand_total) || 0)}
                  </li>
                ))}
              </ul>
              {data.invoice_count > 3 && (
                <p className="text-muted-foreground">…and {data.invoice_count - 3} more</p>
              )}
              <a href="/invoices" className="mt-1 inline-flex items-center gap-1 font-medium text-success underline">
                Open <ExternalLink size={11} />
              </a>
            </>
          ) : (
            <p className="text-muted-foreground">No invoice raised yet.</p>
          )}
        </Stage>
      </div>
    </div>
  );
}
