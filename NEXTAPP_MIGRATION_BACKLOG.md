# NEXTAPP_MIGRATION_BACKLOG.md

Tracks real, verified `web/` features that were explicitly **deferred**,
not dropped, from the `next-app/` migration. Nothing on this list is
forgotten — each entry must be resolved (built, or explicitly re-deferred
by the user) before the migration is considered complete.

## Resolved items

| Feature | Legacy source | Real backend | Status | Notes |
|---|---|---|---|---|
| **Working Capital** | `web/src/pages/Accounts.tsx`'s `WorkingCapitalTab` | `GET /api/accounts/working-capital` → `smart_accounts.calculate_working_capital()` | **Built in Batch 6** (2026-09-04) — `/working-capital`, "Accounts" nav group, completing the Accounts domain | Live at `next-app/app/(dashboard)/working-capital/page.tsx`. Role: `md, desk3` (`ACCOUNTS_ROLES` reused). `receivables`/`od_used` labeled `REAL` but explicitly noted as a different figure from both the authoritative Outstanding total and Predictions' Cash Flow figure (all 3 confirmed live to actually differ). |
| **CA Chat** | `web/src/pages/Accounts.tsx`'s `CAChatTab` | `POST /api/accounts/ask` | **Built in Batch 5** (2026-09-04) — `/ca-chat`, "AI & Automation" nav group | Live at `next-app/app/(dashboard)/ca-chat/page.tsx`. Reuses Batch 1's shared `AgentChat` pointed at `POST /api/accounts/ask` — no calculation duplicated. Role: `md, desk3` (`ACCOUNTS_ROLES`). |

No deferred items remain as of Batch 6.

## Resolution policy

- Do not build either item "blindly" ahead of its approved batch — only
  when the user confirms it belongs to the batch currently in progress
  (per the approved 9-batch migration plan) or explicitly asks for it out
  of order.
- Before Batch 4 was started, both items were confirmed to belong to
  **later** batches (Financial Operations / AI-Financial-Intelligence),
  not Inventory & Tally — so neither is in Batch 4's scope.
- Update this table's `Status` column the moment either item is actually
  built (`Built in Batch N`), and remove the row only once it has shipped
  and been reviewed.
