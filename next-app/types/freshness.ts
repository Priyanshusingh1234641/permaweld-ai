// Added 2026-12-04 (global period selector) — fastapi_service/routers/
// tally.py's /freshness, proxied at /api/freshness (a separate, broadly
// role-accessible Express router — see server/src/routes/freshness.routes.ts's
// own comment for why this isn't under the md-only /api/tally).
export interface TallyFreshness {
  last_successful_sync_at: string | null;
  hours_since_last_successful_sync: number | null;
  status: "fresh" | "amber" | "red" | "never_synced";
  company: string | null;
}
