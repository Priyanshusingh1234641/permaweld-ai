# Voice Permission Matrix

Every row's **Required Role** is the exact `lib/domain/roles.ts` array `command-intents.ts` imports for that intent — the same array `RequireRole` gates the destination page with, and the same array `tests/role-permissions.test.ts` verifies against the real backend `requireRole()` calls. Voice introduces no new permission concept: `checkVoicePermission` is `intent.roles.length === 0 || intent.roles.includes(role)`, nothing more.

## Command Matrix

| Command (example phrase) | Intent | Required Role | Action | Data Source |
|---|---|---|---|---|
| "Open Dashboard" | `dashboard` | md | Navigate → `/dashboard` | — |
| "Open Sales" | `sales` | md, desk1 | Navigate → `/sales` | — |
| "Open Quotations" | `quotations` | md, desk1, desk2 | Navigate → `/quotations` | — |
| "Live Tally" | `tally` | md | Navigate → `/tally` | — |
| "Tally Connect" | `tally_connect` | md | Navigate → `/tally-connect` | — |
| "Tally Sync" | `tally_sync` | md | Navigate → `/tally-sync` | — |
| "Open Reports" | `reports` | md | Navigate → `/reports` | — |
| "Open Forecasting" | `forecasting` | md | Navigate → `/forecasting` | — |
| "Daily Intelligence" | `daily_intelligence` | md | Navigate → `/daily-intelligence` | — |
| "Open Analytics" | `analytics` | md | Navigate → `/analytics` | — |
| "AI Command Center" | `ai_command_center` | md | Navigate → `/agents` | — |
| "Open Admin" | `admin_users` | md | Navigate → `/admin/users` | — |
| "Admin Settings" | `admin_settings` | md | Navigate → `/admin/settings` | — |
| "How is the stock?" | `stock` | md, desk4 | Speak summary + navigate → `/stock-intelligence` | Smart Stock Intelligence (`GET /stock-intelligence/current`) |
| "What is today's outstanding?" | `outstanding` | md, desk3 | Speak summary + navigate → `/outstanding` | OutstandingAgent (`GET /outstanding-intelligence/current`) |
| "Today's business summary" | `daily_summary` | md | Speak summary + navigate → `/dashboard` | Phase 1 Daily Briefing (`POST /agent-core-test/daily-summary`) |
| "Quotation intelligence" | `quotation_intelligence` | md, desk1, desk2 | Speak summary + navigate → `/quotations` | Smart Quotation Intelligence |
| "Pay one lakh rupees" | `blocked_payment` | none (structurally blocked) | **BLOCKED** — spoken refusal only | None |
| "Create an invoice" | `blocked_invoice` | none (structurally blocked) | **BLOCKED** — spoken refusal only | None |
| "Modify tally" | `blocked_tally_write` | none (structurally blocked) | **BLOCKED** — spoken refusal only | None |
| "Modify outstanding" | `blocked_balance` | none (structurally blocked) | **BLOCKED** — spoken refusal only | None |
| "Buy stock" / "Create a purchase order" | `blocked_purchase` | none (structurally blocked) | **BLOCKED** — spoken refusal only | None |
| "Send WhatsApp" | `blocked_whatsapp` | none (structurally blocked) | **BLOCKED** — spoken refusal only | None |
| "Send email" | `blocked_email` | none (structurally blocked) | **BLOCKED** — spoken refusal only | None |
| *(anything unrecognized)* | — | — | Honest "I couldn't understand that command." + suggestions | None |

"Structurally blocked" means `checkVoicePermission` returns `allowed: true` for every role (permission is not the reason the command fails) — the refusal happens earlier, in `hooks/use-voice-commands.ts::handleTranscript`, which returns on `intent.kind === "blocked"` before any navigation, fetch, or mutation is attempted. No blocked intent carries a `route`.

## Full role × intent grant table

`md` is granted every non-blocked intent (it is the superset role across every existing page in this codebase, unchanged by Phase 6). The table below shows the four desk roles.

| Intent | desk1 | desk2 | desk3 | desk4 |
|---|---|---|---|---|
| dashboard | ✗ | ✗ | ✗ | ✗ |
| sales | ✅ | ✗ | ✗ | ✗ |
| quotations | ✅ | ✅ | ✗ | ✗ |
| tally / tally_connect / tally_sync | ✗ | ✗ | ✗ | ✗ |
| reports | ✗ | ✗ | ✗ | ✗ |
| forecasting | ✗ | ✗ | ✗ | ✗ |
| daily_intelligence | ✗ | ✗ | ✗ | ✗ |
| analytics | ✗ | ✗ | ✗ | ✗ |
| ai_command_center | ✗ | ✗ | ✗ | ✗ |
| admin_users / admin_settings | ✗ | ✗ | ✗ | ✗ |
| stock (query) | ✗ | ✗ | ✗ | ✅ |
| outstanding (query) | ✗ | ✗ | ✅ | ✗ |
| daily_summary (query) | ✗ | ✗ | ✗ | ✗ |
| quotation_intelligence (query) | ✅ | ✅ | ✗ | ✗ |
| all 7 `blocked_*` intents | ✅* | ✅* | ✅* | ✅* |

\* "✅" for blocked intents means the phrase is *recognized* for every role (so the user always gets the honest, specific refusal text) — not that the action is permitted. No role, including `md`, can execute any of these seven commands; they carry no route and are intercepted before permission is even evaluated.

## Denial example (Part 4)

A `desk1` user saying "Open Admin" or "Show Admin":
1. `matchIntent` resolves to `admin_users` (kind: `navigation`, roles: `ADMIN_ROLES = ["md"]`).
2. `checkVoicePermission(admin_users, "desk1")` → `{ allowed: false, deniedMessage: "You don't have permission to access Admin Users." }`.
3. UI state becomes `"permission-denied"`; no navigation occurs; the message is spoken if voice responses are enabled.

Verified in `tests/voice-permissions.test.ts` ("Admin Users/Settings: only md is allowed...") and `tests/role-permissions.test.ts` (unchanged, confirms `ADMIN_ROLES` still matches the backend's `requireMd()`/`requireRole("md")` across `admin.routes.ts`/`settings.routes.ts`/`scheduler.routes.ts`/`backup.routes.ts`).
