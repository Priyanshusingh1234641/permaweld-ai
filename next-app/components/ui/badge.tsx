import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils/cn";

// Three distinct semantic scales — see DESIGN_SYSTEM.md
// "Status vs. Risk vs. Data-Quality". Never share a color mapping.
const badgeVariants = cva(
  "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium",
  {
    variants: {
      variant: {
        neutral: "border-border bg-surface-muted text-muted-foreground",
        success: "border-transparent bg-success-soft text-success",
        warning: "border-transparent bg-warning-soft text-warning",
        danger: "border-transparent bg-danger-soft text-danger",
        info: "border-transparent bg-info-soft text-info",
        "risk-low": "border-transparent bg-risk-low-soft text-risk-low",
        "risk-medium": "border-transparent bg-risk-medium-soft text-risk-medium",
        "risk-high": "border-transparent bg-risk-high-soft text-risk-high",
        "risk-critical": "border-transparent bg-risk-critical-soft text-risk-critical",
        "quality-high": "border-transparent bg-quality-high-soft text-quality-high",
        "quality-medium": "border-transparent bg-quality-medium-soft text-quality-medium",
        "quality-low": "border-transparent bg-quality-low-soft text-quality-low",
      },
    },
    defaultVariants: { variant: "neutral" },
  }
);

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement>, VariantProps<typeof badgeVariants> {
  dotClassName?: string;
}

export function Badge({ className, variant, children, ...props }: BadgeProps) {
  return (
    <span className={cn(badgeVariants({ variant }), className)} {...props}>
      {children}
    </span>
  );
}

const HEALTH_TO_VARIANT = {
  healthy: "success",
  degraded: "warning",
  failed: "danger",
  unknown: "neutral",
} as const;

export function HealthBadge({ status }: { status: keyof typeof HEALTH_TO_VARIANT }) {
  return <Badge variant={HEALTH_TO_VARIANT[status]}>{status.toUpperCase()}</Badge>;
}

const RISK_TO_VARIANT = {
  low: "risk-low",
  medium: "risk-medium",
  high: "risk-high",
  critical: "risk-critical",
} as const;

export function RiskBadge({ level }: { level: keyof typeof RISK_TO_VARIANT }) {
  return <Badge variant={RISK_TO_VARIANT[level]}>{level.toUpperCase()}</Badge>;
}

const QUALITY_TO_VARIANT = {
  HIGH: "quality-high",
  MEDIUM: "quality-medium",
  LOW: "quality-low",
} as const;

const QUALITY_EXPLANATION: Record<keyof typeof QUALITY_TO_VARIANT, string> = {
  HIGH: "Every contributing figure is real, live data.",
  MEDIUM: "Includes an estimated or heuristic component — not fabricated, but not fully live either.",
  LOW: "Contributing data is stale or could not be confirmed as current.",
};

export function DataQualityBadge({ quality }: { quality: keyof typeof QUALITY_TO_VARIANT | null }) {
  if (!quality) return <Badge variant="neutral">DATA QUALITY UNKNOWN</Badge>;
  return (
    <Badge variant={QUALITY_TO_VARIANT[quality]} title={QUALITY_EXPLANATION[quality]}>
      {quality} DATA QUALITY
    </Badge>
  );
}

// Batch 4 (Inventory & Tally) addition — the exact 4-way classification
// the migration brief requires per metric: REAL (live source, no
// modeling), ESTIMATED (a formula applied to real inputs, e.g. "10% of
// stock value" consumption assumptions), HEURISTIC (a proxy standing in
// for something it doesn't actually measure — e.g. import_planning.py's
// `velocity_score`, which buckets stock VALUE, not actual sales
// velocity), or STALE (a real figure whose source data is confirmed old
// enough to be misleading if read as current). Distinct from
// DataQualityBadge (HIGH/MEDIUM/LOW), which grades an aggregate
// calculation's overall trustworthiness — this instead labels a single
// metric's own nature, using the migration brief's own vocabulary.
const SOURCE_TO_VARIANT = {
  REAL: "success",
  ESTIMATED: "warning",
  HEURISTIC: "warning",
  STALE: "danger",
  "DATA NOT AVAILABLE": "neutral",
} as const;

const SOURCE_EXPLANATION: Record<keyof typeof SOURCE_TO_VARIANT, string> = {
  REAL: "Read directly from a live source with no modeling applied.",
  ESTIMATED: "A formula or assumption applied to real inputs — not a directly-measured figure.",
  HEURISTIC: "A proxy metric that does not measure what its name suggests — read its caption before relying on it.",
  STALE: "The underlying data source is confirmed old — treat this figure as historical, not current.",
  "DATA NOT AVAILABLE": "No real data exists for this — shown honestly as unavailable rather than a fabricated or recycled figure.",
};

export function SourceBadge({ kind }: { kind: keyof typeof SOURCE_TO_VARIANT }) {
  return (
    <Badge variant={SOURCE_TO_VARIANT[kind]} title={SOURCE_EXPLANATION[kind]}>
      {kind}
    </Badge>
  );
}

const APPROVAL_STATE_TO_VARIANT = {
  pending: "neutral",
  under_review: "info",
  approved: "success",
  rejected: "danger",
  expired: "warning",
  executed: "success",
  failed: "danger",
} as const;

export function ApprovalStateBadge({ state }: { state: keyof typeof APPROVAL_STATE_TO_VARIANT }) {
  return <Badge variant={APPROVAL_STATE_TO_VARIANT[state]}>{state.replace("_", " ").toUpperCase()}</Badge>;
}

// Phase 67 — same three-state shape as ApprovalStateBadge's own
// pending/approved/rejected mapping (agent_core.learning.example_proposals'
// PENDING/APPROVED/REJECTED, a simpler state machine than the Approval
// Center's — no under_review/executed/failed states exist for a proposal).
const PROPOSAL_STATUS_TO_VARIANT = {
  PENDING: "neutral",
  APPROVED: "success",
  REJECTED: "danger",
} as const;

export function ProposalStatusBadge({ status }: { status: keyof typeof PROPOSAL_STATUS_TO_VARIANT }) {
  return <Badge variant={PROPOSAL_STATUS_TO_VARIANT[status]}>{status}</Badge>;
}

const CIRCUIT_TO_VARIANT = {
  closed: "success",
  open: "danger",
  half_open: "warning",
} as const;

export function CircuitBadge({ state }: { state: keyof typeof CIRCUIT_TO_VARIANT }) {
  return <Badge variant={CIRCUIT_TO_VARIANT[state]}>{state.replace("_", "-").toUpperCase()}</Badge>;
}

// MASTER TASK v3, Stock Manager Excel ingestion STEP 2 — the "Stock
// report: <date>" freshness badge, mirroring agent_core/stock_manager_
// reports/freshness.py's own status thresholds (amber >24h, red >7
// days) exactly. "unavailable" (neutral) means no stock manager report
// has ever been received yet — never shown as if it were fresh.
const STOCK_FRESHNESS_TO_VARIANT = {
  ok: "success",
  amber: "warning",
  red: "danger",
  unavailable: "neutral",
} as const;

export function StockFreshnessBadge({ status, label }: { status: keyof typeof STOCK_FRESHNESS_TO_VARIANT; label: string }) {
  return <Badge variant={STOCK_FRESHNESS_TO_VARIANT[status]}>{label}</Badge>;
}

// Smart Features Phase 8 Part 3 — ACTIVE/ACKNOWLEDGED only. Never a
// RESOLVED variant: acknowledgement never means the business issue is
// fixed, so this badge deliberately has no "success" state.
const ALERT_STATUS_TO_VARIANT = {
  ACTIVE: "warning",
  ACKNOWLEDGED: "neutral",
} as const;

export function AlertStatusBadge({ status }: { status: keyof typeof ALERT_STATUS_TO_VARIANT }) {
  return <Badge variant={ALERT_STATUS_TO_VARIANT[status]}>{status}</Badge>;
}
