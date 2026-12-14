"use client";
import { RequireRole } from "@/components/shared/auth-guard";
import { ContributionContent } from "@/components/contribution/contribution-page";
import { CONTRIBUTION_ROLES } from "@/lib/domain/roles";

// Contribution — the MD's brief, 2026-12-14. md-only.
//
// RequireRole here is a CONVENIENCE, not the enforcement point: it sends a
// desk to /unavailable instead of letting them load a page whose every
// request would 403. The real gates are requireRole("md") in
// server/src/routes/contribution.routes.ts and _require_md() in
// fastapi_service/routers/contribution.py, which fails closed on an
// absent role.
export default function ContributionPage() {
  return (
    <RequireRole allow={CONTRIBUTION_ROLES}>
      <ContributionContent />
    </RequireRole>
  );
}
