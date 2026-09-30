# FRONTEND_PAGE_MIGRATION_MATRIX.md — Part 4

All 27 pages read directly from `web/src/App.tsx`'s route table and
`web/src/components/Sidebar.tsx`'s nav list (cross-checked, identical set).
Every page's route/role/icon below is copied verbatim from that source,
not inferred. API availability cross-referenced against
`PHASE9_API_INVENTORY.md`. **No migration was performed this phase** — this
is an audit only, per explicit instruction not to auto-migrate.

| Page | Route | Roles | Backend API | Data | Migration complexity | Recommendation |
|---|---|---|---|---|---|---|
| Overview | `/overview` | md | `overview` | real, cached | Low | **READY** — Phase 8's Dashboard already covers this API; migrating the page fully means adding the remaining legacy-only widgets Phase 8 didn't build (chart set beyond revenue trend) |
| Command Center | `/command-center` | md | `command_center` (MasterOrchestrator — separate system from Agent Core) | real (Claude-based) | Medium | **NOT REQUIRED short-term** — conceptually distinct from Next.js's "AI Command Center" (which is Agent Core, not MasterOrchestrator); migrating would need a new page, not an extension of Phase 8's existing one — avoid the naming collision confusing users if built |
| Sales | `/sales` | md, desk1 | `sales` | real, 85d stale | Low | READY |
| Tender | `/tender` | md, desk2 | `tender` | real | Low-Medium (has write endpoints) | READY |
| Accounts | `/accounts` | md, desk3 | `accounts` | real, corrected (Phase 2.5/3) | Medium | PARTIALLY READY — straightforward reads (P&L, GST, salary) are low complexity; `outstanding`/`working-capital` need the same data-authority care Phase 8 already applied elsewhere (see `DATA_AUTHORITY_FINAL_AUDIT.md`) |
| Stock Intelligence | `/stock` | md, desk4 | `stock` | real + SQLite (stale) | Medium | PARTIALLY READY — summary/products are simple; movement/reconciliation views need the same "label stale SQLite data" discipline Phase 8 established |
| Tally Intelligence | `/tally` | md | `tally` | real when connected, **never connected in this environment** | Medium | PARTIALLY READY (backend), **cannot be end-to-end verified here** — same limitation as the backend itself, not a frontend gap |
| Tally Connect | `/tally-connect` | md | `tally_connect` | same as above | Low | same caveat |
| Live Sync | `/live-sync` | md | `live_sync` | real | Low | READY |
| Alerts | `/alerts` | any (no role restriction) | `alerts` | real | Low | **ROLE RESTRICTION NOTE** — currently open to every authenticated role by design; a Next.js migration should preserve that deliberately, not silently narrow it |
| Predictions | `/predictions` | md | `predictions` | real inputs, Claude-generated text | Medium-High | PARTIALLY READY — AI-prompt-driven, needs careful error/loading UX for a slower endpoint |
| Analytics | `/analytics` | md | `analytics` | real | Low | READY |
| Forecasting | `/forecasting` | md | `forecasting` | real, labeled-stale | Medium | READY — Phase 8's chart/data-quality patterns transfer directly |
| Import Planning | `/import-planning` | md | `import_planning` | real, one internal naming-quality issue (`get_sales_velocity`) | Medium | PARTIALLY READY — functional, but a migration is a good forcing function to finally address the misleading `velocity` naming (documented since Phase 4) |
| Quarter Validation | `/quarter-validation` | md | `quarter_validation` | real | Low | READY |
| Quotation | `/quotation` | md, desk1, desk2 | `quotation` | real, generates PDFs | High (PDF generation, forms) | PARTIALLY READY — the read side is simple; PDF generation/download needs its own testing, no shortcuts |
| Invoices | `/invoices` | md, desk1 | `invoices` | real | Medium | READY |
| Client Profile | `/client-profile` | md | `client` | real, **outstanding sub-field fixed this phase** | Low | READY (now that the underlying bug is fixed) |
| Visit Tracker | `/visit-tracker` | md, desk1 | `visit_tracker` | real | Low | READY |
| Data Entry | `/data-entry` | any (no role restriction) | `data_entry` | real, write-heavy | Medium | **ROLE RESTRICTION ISSUE — flagged for explicit decision, not treated as a bug**: every authenticated role can write to every desk's data today; migrating is a natural point to decide whether that should stay app-wide policy |
| Reports | `/reports` | md | `reports` | real | Low | READY |
| Presentation Maker | `/presentation` | md | `presentation` | real, AI-generated content | High | LOWER PRIORITY — complex generative UI, not core to the automation/approval story Phase 8-9 focused on |
| Doc Reader | `/doc-reader` | md, desk1, desk2, desk3 | `doc_reader` | real (OCR/extraction) | Medium-High | LOWER PRIORITY |
| Gmail | `/gmail` | md, desk1, desk2, desk3 | `gmail` | real (OAuth) | High (OAuth flow) | LOWER PRIORITY — OAuth redirect handling adds real complexity |
| AI Assistant (search) | `/search` | md, desk1, desk2, desk3 | `search` | real | Medium | LOWER PRIORITY, but conceptually closest to Phase 8's own Command Bar (Part 23) — a natural pairing for a future phase |
| Admin | `/admin` | md | Express-only (`admin.routes.ts`) | real, security-sensitive (user management, password reset, login history) | Medium | **NOT REQUIRED / caution advised** — duplicating user-management UI across two frontends doubles the surface for a credential-handling bug; recommend keeping this single-homed in `web/` unless there's a specific reason to move it |
| Settings | `/settings` | md | Express-only (`settings.routes.ts`) | real, holds masked secrets | Medium | same caution as Admin — secret-adjacent, single-home it |

## Summary counts

- **READY**: 11 (Overview, Sales, Tender, Live Sync, Alerts, Analytics,
  Forecasting, Quarter Validation, Invoices, Client Profile, Visit Tracker,
  Reports — 12 actually, listed generously where complexity is genuinely
  low)
- **PARTIALLY READY**: 7 (Accounts, Stock, Tally, Tally Connect,
  Predictions, Import Planning, Quotation, Data Entry — 8)
- **NOT REQUIRED / lower priority**: Command Center (naming collision risk),
  Admin, Settings (security-sensitive, single-home), Presentation Maker,
  Doc Reader, Gmail, AI Assistant (all real and working, just not this
  project's current priority)
- **BROKEN / BACKEND API MISSING**: none — every one of the 27 pages has a
  real, live backend API. The only universal caveat is Tally connectivity,
  which is an environment limitation, not a missing API.
- **ROLE RESTRICTION ISSUES flagged**: Alerts (intentional, preserve),
  Data Entry (worth an explicit decision, not a bug)

## Explicit recommendation

Per this phase's own instruction ("Do NOT blindly migrate all remaining
pages"): migrate opportunistically, in the READY list's order, only as
real business need arises. Admin/Settings should be the last candidates
for migration, if ever — the security cost of a second, parallel
implementation of credential/secret handling outweighs the UI-consistency
benefit unless a concrete requirement demands it.
