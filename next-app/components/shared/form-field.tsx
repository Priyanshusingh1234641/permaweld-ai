import * as React from "react";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils/cn";

// Shared by every Batch 2 data-entry-style form (Data Entry, Tender,
// Quotation, Invoices) — same "label above control" layout every legacy
// form used, expressed once instead of copy-pasted per form.
export function Field({ label, className, children }: { label: string; className?: string; children: React.ReactNode }) {
  return (
    <div className={className}>
      <Label className="mb-1.5 block text-xs font-medium text-muted-foreground">{label}</Label>
      {children}
    </div>
  );
}

export const nativeSelectClass =
  "flex h-9 w-full rounded-[var(--radius-control)] border border-border bg-surface px-3 py-1 text-sm text-foreground shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/40";

// "warning" is for an action that genuinely SUCCEEDED but is worth a
// note — e.g. a quotation saved under a number that doesn't match the
// house pattern. It is deliberately not "error": the work was done, so
// styling it red (or giving it role="alert") would misreport the outcome.
export type SaveStatus = { type: "success" | "warning" | "error"; text: string } | null;

const STATUS_CLASS: Record<"success" | "warning" | "error", string> = {
  success: "text-success",
  warning: "text-warning",
  error: "text-danger",
};

export function FormStatus({ status }: { status: SaveStatus }) {
  if (!status) return null;
  return (
    <p className={cn("mt-3 text-sm", STATUS_CLASS[status.type])} role={status.type === "error" ? "alert" : undefined}>
      {status.text}
    </p>
  );
}
