"use client";
import { RequireRole } from "@/components/shared/auth-guard";
import { INTELLIGENCE_ROLES } from "@/lib/domain/roles";
import { IdentityReviewList } from "@/components/customer/identity-review-list";

// Phase 30 — backend gate: requireRole("md") on
// server/src/routes/customerIdentity.routes.ts, plus
// agent_core.customer_identity.review's own APPROVER_ROLES check on the
// resolve action specifically (defense in depth). INTELLIGENCE_ROLES is
// ["md"], matching that gate exactly — same pattern as /customer-lookup.
export default function CustomerIdentityReviewPage() {
  return (
    <RequireRole allow={INTELLIGENCE_ROLES}>
      {/* UI-match pass (app-wide sweep, batch 11) — same `.ai-workspace`
          token scope as the other pages. Purely a token-cascade change;
          the resolve/review logic inside IdentityReviewList is untouched. */}
      <div className="ai-workspace rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
        <IdentityReviewList />
      </div>
    </RequireRole>
  );
}
