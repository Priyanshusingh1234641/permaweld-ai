# BATCH6_COMPLETION_REPORT.md — Presentation Maker, Doc Reader, Gmail, Working Capital, Admin

Scope: the remaining backlog — **Presentation Maker, Doc Reader, Gmail,
Working Capital, Admin (Users + Settings)**. With this batch, **every
real feature from the approved nav structure is now built — zero
`comingSoon` items remain** (confirmed by a new regression test). Smart
Features implementation was explicitly NOT started, per your instruction.
Stopping here — waiting for your review.

## 1. Audit Summary (before any code was written)

Read every original implementation in full (`PresentationMaker.tsx`,
`DocReader.tsx`, `Gmail.tsx`, `Admin.tsx`, `Settings.tsx`, and
`Accounts.tsx`'s `WorkingCapitalTab`, re-confirmed from Batch 3), plus
every corresponding Express route file
(`presentation/docReader/gmail/admin/settings/scheduler/backup.routes.ts`).
Live-verified every safe (non-destructive) endpoint against the real
running backend before writing any UI — this surfaced 2 genuine
environment limitations (§9) before they could be mistaken for code bugs.

## 2. Features Migrated

| Feature | Route | Legacy source | Backend role gate |
|---|---|---|---|
| Working Capital | `/working-capital` | `Accounts.tsx`'s `WorkingCapitalTab` | `requireRole("md","desk3")` |
| Presentation Maker | `/presentation` | `PresentationMaker.tsx` | `requireRole("md")` |
| Doc Reader | `/doc-reader` | `DocReader.tsx` | `requireRole("md","desk1","desk2","desk3")` |
| Gmail | `/gmail` | `Gmail.tsx` | `requireRole("md","desk1","desk2","desk3")` |
| Admin — Users, Login History, Backup | `/admin/users` | `Admin.tsx` | custom `requireMd()` / `requireRole("md")` |
| Settings — WhatsApp, Email, Scheduled Jobs | `/admin/settings` | `Settings.tsx` | custom `requireMd()` |

## 3. Original vs. New Functionality Comparison

**Working Capital**: identical 9 metrics (stock value, receivables, net
working capital, OD limit/used/free, DSO, inventory turnover, cash
conversion cycle, import capital USD/INR).

**Presentation Maker**: identical topic+slide-count → AI outline →
review → PPTX download flow. Nothing simplified.

**Doc Reader**: identical file-upload → Claude-vision extraction →
review-as-JSON → Save to Billing/Tender flow. **Live-verified with a real
PDF** (`permaweld_quatation_format.pdf`) — genuine structured extraction
(doc type, client, GSTIN, 2+ line items with rates), not a stub.

**Gmail**: identical role-selector, connection-status card, email list +
detail pane, and AI-draft-reply flow. "Sending isn't wired up in this
build" preserved verbatim — real `/send`/`/send-reply` backend endpoints
exist but the legacy UI never called them, and this migration does not
add that capability either (per "do not invent functionality," and email
sending is a real, irreversible action outside this batch's scope
without being asked).

**Admin**: identical Users tab (add/edit/delete/reset-password, all real
writes to `users.json`), Login History (filters, CSV export, "Clear All"
with the same destructive-action confirm), Backup (stats, list, "Run
Backup Now").

**Settings**: identical WhatsApp/Email credential forms (secrets arrive
pre-masked from the backend, blank field = keep current value) and
Scheduled Jobs (Daily Alert Check, Evening Summary, Auto Stock Report,
each with a real "Run Now").

## 4. APIs Used

`/api/accounts/working-capital`, `/api/presentation/{generate-content,build}`,
`/api/doc-reader/{extract,save-to-billing,save-to-tender}`,
`/api/gmail/{status,connect,emails,generate-reply}/:role`,
`/api/admin/users` (GET/POST/PUT/DELETE), `/api/admin/users/:username/reset-password`,
`/api/admin/login-history` (GET/DELETE), `/api/backup/{stats,list,run}`,
`/api/settings/{whatsapp,email}` (GET/POST), `/api/scheduler/{status,run/:job}`.
All reused exactly as-is — zero new Express or FastAPI routes this batch.
Deliberately **not** surfaced (real, but unused by the legacy UI, per "do
not invent functionality"): Gmail's `/search`, `/stats`, `/categorize`,
`/mark-read`, `/send`, `/send-reply`.

## 5. Data Sources

Working Capital: `smart_accounts.calculate_working_capital()` (Excel
billing register). Presentation Maker: `presentation_maker.py` +
`python-pptx` (environment-limited, §9). Doc Reader: `document_reader.py` +
Claude vision (real, confirmed working). Gmail: `agents/gmail_agent.py` +
Google OAuth (environment-limited, §9). Admin/Settings: `users.json`,
login history log, `.env` file, in-process scheduler state — all real,
live, file-backed state.

## 6. Data Authority Decisions

Working Capital's `receivables`/`od_used` come from the billing
register's own `outstanding_amount` column — the same conceptual source
Predictions' Cash Flow tab uses (Batch 5), but **live-verified this
session to return a different value from it at the same moment**
(₹50,46,088.94 vs. ₹74,47,938.63) — and neither equals the authoritative
Accounts > Outstanding total (₹1,75,34,732.53). All three are real; none
are interchangeable. Labeled explicitly in-page with a `SourceBadge
kind="REAL"` and a note naming the authoritative figure, per the
continued Data Authority Rule. The authoritative figure itself was never
used, merged, or recalculated this batch.

## 7. Role Permissions

| Feature | Backend gate | Frontend constant |
|---|---|---|
| Working Capital | `md, desk3` | `ACCOUNTS_ROLES` (reused) |
| Presentation Maker | `md` | `INTELLIGENCE_ROLES` (reused) |
| Doc Reader | `md, desk1, desk2, desk3` | `RAG_SEARCH_ROLES` (reused) |
| Gmail | `md, desk1, desk2, desk3` | `RAG_SEARCH_ROLES` (reused) |
| Admin (Users/History/Backup) | `md` | `ADMIN_ROLES` (new) |
| Settings | `md` | `ADMIN_ROLES` (new) |

All 6 asserted against the actual backend route source in
`tests/role-permissions.test.ts` — 5 new assertions this batch. No new
role set needed 4 of the 6 features — each reuses an existing constant
whose value already matched, per the established single-source-of-truth
pattern.

## 8. Files Created

**Types**: `types/presentation.ts`, `types/doc-reader.ts`, `types/gmail.ts`,
`types/admin.ts`, `types/settings.ts` (`types/accounts.ts` extended, see §9).

**API clients**: `lib/api/presentation.ts`, `lib/api/doc-reader.ts`,
`lib/api/gmail.ts`, `lib/api/admin.ts`, `lib/api/settings.ts`
(`lib/api/accounts.ts` extended).

**Hooks**: `hooks/use-presentation.ts`, `hooks/use-doc-reader.ts`,
`hooks/use-gmail.ts`, `hooks/use-admin.ts`, `hooks/use-settings.ts`
(`hooks/use-accounts.ts` extended).

**Components**: `components/admin/{users-tab,login-history-tab,backup-tab}.tsx`,
`components/settings/{whatsapp-tab,email-tab,schedule-tab}.tsx`.

**Pages**: `app/(dashboard)/{working-capital,presentation,doc-reader,gmail}/page.tsx`,
`app/(dashboard)/admin/{users,settings}/page.tsx`.

## 9. Files Modified

- `lib/api/client.ts` — **bug fix**: `apiFetch` unconditionally set `Content-Type: application/json` whenever a body was present, which would have corrupted Doc Reader's multipart file upload (fetch needs to set its own boundary header when the body is `FormData` and no Content-Type is manually set). Added a `FormData` carve-out; also added `apiPut` (Admin's edit-user PUT) and `apiPostForm` (the multipart upload) — no existing call site's behavior changed (verified: full test suite still 134/134 after the change).
- `types/accounts.ts`, `lib/api/accounts.ts`, `hooks/use-accounts.ts` — extended with `WorkingCapitalData`/`getWorkingCapital`/`useWorkingCapital`, following the exact pattern of the 5 already-migrated Accounts pages.
- `lib/domain/roles.ts` — added `ADMIN_ROLES = ["md"]`; extended `RAG_SEARCH_ROLES`'s comment to note it's now shared by 3 features.
- `components/layout/nav-config.ts` — flipped `comingSoon` to `false` for Presentation Maker, Doc Reader, Gmail, Admin Users, Admin Settings; **added** a new "Working Capital" item under Accounts.
- `NEXTAPP_MIGRATION_BACKLOG.md` — both remaining items marked built; the deferred table is now empty.
- `tests/role-permissions.test.ts`, `tests/nav-config.test.ts` — extended for the above (6 new assertions total).

## 10. Bugs Found

1. **`apiFetch`'s Content-Type handling** (§9) — a real, latent bug: no prior feature in this migration needed a `FormData` body, so it was never exercised until Doc Reader. Confirmed by inspection (not live 500, since it was caught before shipping) — forcing `application/json` onto a multipart body would have broken the file upload entirely (Express's `multer` would receive an unparseable body).
2. **Presentation Maker is non-functional in this dev environment** — confirmed live: `POST /api/presentation/generate-content` 500s with `ModuleNotFoundError: No module named 'pptx'`. Confirmed `pptx` (python-pptx) is absent from `requirements.txt` entirely — a pre-existing, undeclared dependency gap, not introduced by this migration.
3. **Gmail is non-functional in this dev environment** — confirmed live: `GET /api/gmail/status/md` 500s with `ModuleNotFoundError: No module named 'google.oauth2'`. Confirmed `google-auth`/`google-auth-oauthlib`/`google-api-python-client` are absent from `requirements.txt` entirely — same class of gap as #2.

## 11. Bugs Fixed

Only #1 (§10) was fixed — a genuine, narrow, additive code bug within
this migration's own new code (`apiFetch`), fixed before it ever shipped
broken. #2 and #3 are **not code bugs** — they are missing Python
environment dependencies, pre-existing and outside this migration's
scope to silently patch by installing new packages without being asked.
Per your instruction ("determine whether a safe fix already exists — do
not silently replace it with fake functionality"): no safe fix exists
short of installing the missing packages, which I did not do
unilaterally. Both pages are built completely and correctly — real API
calls, real error states — and will work the moment those two
dependencies are installed in this environment.

## 12. Features Unavailable and Exact Reason

- **Presentation Maker**: `POST /api/presentation/generate-content` and `/build` both fail with `ModuleNotFoundError: No module named 'pptx'` (missing `python-pptx`, never in `requirements.txt`). The page shows this as a real error state, not a fabricated result.
- **Gmail**: every endpoint fails with `ModuleNotFoundError: No module named 'google.oauth2'` (missing Google OAuth client libraries, never in `requirements.txt`). The page shows a dedicated "Gmail integration unavailable in this environment" error state naming the exact cause, distinct from the legitimate "Not Connected" business state.

Neither limitation blocks the rest of the app; both are isolated to their
own pages.

## 13. Tests Added

6 new assertions across 2 files: `tests/role-permissions.test.ts` (+5:
Working Capital, Presentation Maker, Doc Reader/Gmail, Admin) and
`tests/nav-config.test.ts` (+1 major: a regression guard that **zero**
nav items remain `comingSoon` — the Batch 6 milestone — plus a Working
Capital presence check).

## 14. Total Test Results

**Frontend: 134/134 passing** — 130 carried forward from Batches 1-5
(unchanged, still green) + 4 net new this batch. Zero failures, zero
skipped. No Python files were touched this batch, so the existing Python
suite is unaffected (last confirmed green at Batch 5).

## 15. TypeScript Result

`npx tsc --noEmit` → 0 errors. One fix needed: Gmail's `role` state had to
be widened from the inferred `Role` union to plain `string`, since the
legacy page's role-selector dropdown intentionally excludes `desk4` — a
type-only fix, no behavior change.

## 16. ESLint Result

`eslint` → 0 errors. Two unused-import warnings (`Field` in
`presentation/page.tsx` and `admin/users-tab.tsx`, left over from an
earlier draft) found and removed — final result 0 errors, 0 warnings.

## 17. Production Build Result

`next build` succeeds. **43 routes** compiled (37 from Batches 1-5 + 6
new: `/working-capital`, `/presentation`, `/doc-reader`, `/gmail`,
`/admin/users`, `/admin/settings`), all static-prerendered except the two
pre-existing dynamic detail routes.

**Live verification, this session, as `md`**: all 8 safe read-only
endpoints across Working Capital/Admin/Backup/Settings/Scheduler
confirmed 200 with real data. Doc Reader confirmed 200 with a real PDF
extraction. Presentation Maker and Gmail confirmed to fail with the exact
documented environment errors (§10/§12), not a different or unexpected
failure. All 6 new page shells return 200. `web/src` confirmed untouched.

**Deliberately not tested live** (real, side-effecting actions): adding/
editing/deleting a user, resetting a password, clearing login history,
running a real backup, saving WhatsApp/Email settings, running a
scheduled job, or saving an extracted document to Billing/Tender — each
would mutate real system state or credentials, which verification should
not trigger.

## 18. Remaining Migration Backlog

**Empty.** `NEXTAPP_MIGRATION_BACKLOG.md` now shows every previously-
deferred item as built. Every real feature from the approved nav
structure has a live `next-app/` page — confirmed by the new
`tests/nav-config.test.ts` assertion that zero items remain
`comingSoon`. Carried forward, unresolved: desk1-4 live-login
verification (accepted limitation since Batch 2) and a live visual
browser pass (recommended, not blocking) — plus the two environment
dependency gaps (§9/§12), which are infrastructure items for you or your
developer, not migration work.

## 19. Batch 7 / Smart Features Readiness

Per your explicit instruction, **Smart Features implementation was not
started**. With the full page inventory now complete, next steps are
entirely up to you — whether that's Smart Features, installing the two
missing Python dependencies, live-login verification for desk1-4, or a
visual QA pass.

**STOPPING HERE — waiting for your review.**
