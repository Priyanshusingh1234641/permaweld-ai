# Smart Quotation Architecture (Smart Features Phase 5)

## Why no second calculation/PDF engine was created

Every calculation Phase 5 needed to display already existed: `lib/domain/quotation.ts::calcQuotationTotals()` (subtotal/P&F, pre-existing) and `components/shared/gst-breakdown.tsx`'s inline GST arithmetic (pre-existing). Phase 5 extracted the latter into `calcGst()` — same function body, same inputs/outputs, now callable from more than one component — rather than writing a parallel implementation. PDF generation (`fastapi_service/services/quotation_pdf.py::generate_quotation_pdf()`) was audited, confirmed still fully functional (live-verified this phase, producing a real 38KB PDF with correct `%PDF-` magic bytes, with zero side effects since the pure function was called directly rather than through the log-writing `/generate` endpoint), and was not touched.

## Module map

| Piece | Responsibility | Reuses |
|---|---|---|
| `lib/domain/quotation.ts::calcGst()` | GST/grand-total arithmetic | Extracted from `GstBreakdown`'s own existing inline math — zero behavior change |
| `lib/domain/quotation.ts::validateQuotationInputs()` | Live Calculation Validation / Smart Warnings | New — no existing equivalent, but validates only against real, possible failure modes (see `QUOTATION_CALCULATION_RULES.md`) |
| `components/quotation/smart-quotation-panel.tsx` | Renders warnings + duplicate-check result | `useDuplicateCheck` (extended), `calcGst`, `calcQuotationTotals`, `validateQuotationInputs` |
| `fastapi_service/routers/data_entry.py::check_duplicate_quotation()` | Duplicate detection | `quotation.py::_load_log()` — the existing store, the existing pattern |
| `fastapi_service/routers/quotation.py::intelligence_summary()` | Management summary | `_load_log()` — same data `GET /history` already serves |
| `components/quotation/quotation-intelligence-tab.tsx` | Displays the summary | Existing `MetricCard`, `DataTable`, state-view components |

## Feature-by-feature summary

1. **Smart Auto Calculation** — already existed (`calcQuotationTotals` + `GstBreakdown`); Phase 5 only made the GST step reusable.
2. **Live Calculation Validation** — new, but scoped to real possible failures only (invalid qty/rate, missing customer) — no fabricated "mismatch" concept for fields that cannot diverge in this data model.
3. **Duplicate Quotation Detection** — new endpoint, reusing the existing `check-duplicate` pattern and the existing `useDuplicateCheck` hook exactly. See `SMART_QUOTATION_DUPLICATE_DETECTION.md`.
4. **Smart Quotation Warnings** — the same `validateQuotationInputs()` output, rendered in `SmartQuotationPanel`.
5. **Quotation Preview** — the existing form (Customer Details, Items, `GstBreakdown`) already constitutes a live preview; no separate preview step or fabricated data was added.
6. **PDF Quotation Generation** — audited, confirmed working, unchanged. See `QUOTATION_DATA_AUTHORITY_REPORT.md`.
7. **Quotation Intelligence Summary** — new `/intelligence-summary` endpoint + tab, reusing `_load_log()`. "Draft Quotations" is honestly `DATA_NOT_AVAILABLE` (see below).
8. **Smart Quotation UI** — all changes live in `next-app/`; `web/` was not touched.
9. **Role-Based Security** — see below.
10. **No Automatic Business Actions** — see below.

## Why "Draft Quotations" is DATA_NOT_AVAILABLE

Audited `POST /quotation/generate`: a `quote_log.json` entry is only ever appended **after** a PDF has actually been generated — there is no separate "save as draft" endpoint, button, or persisted state anywhere in `web/` or `next-app/`. Reporting a "draft count" would require either (a) a fabricated number, or (b) silently repurposing some other field to mean "draft," both of which are explicitly prohibited. `intelligence_summary()` states this honestly with a `reason` string rather than omitting the metric silently.

## Agent Core integration — deliberately not used

Audited `SalesIntelligenceAgent`, `BusinessMonitoringAgent`, and `MultiAgentOrchestrator` per the explicit instruction. None of Phase 5's calculations, validations, or duplicate-matching needs cross-agent correlation, risk classification, or any capability those agents provide — every operation here is a deterministic arithmetic formula or an exact/near-exact field comparison over a single JSON log, already fully served by plain Python/TypeScript functions. Forcing an Agent Core dispatch through `AgentDispatcher` for "quantity times rate" would add indirection with no benefit, and the explicit instruction ("Do NOT force Agent Core integration if quotation intelligence is already fully handled by deterministic existing quotation logic") directs exactly this outcome. No LLM is used anywhere in this feature.

## Role-based security

Every new endpoint reuses an **existing** role boundary exactly:
- `check-duplicate/quotation` — added to `data_entry.py`'s router, which has no role restriction beyond `requireAuth` (identical to `check-duplicate/{sales,billing,tender}` — open to any authenticated desk, advisory-only, matching the existing pattern precisely).
- `/quotation/intelligence-summary` — added to `quotation.routes.ts`, which already gates its entire router to `requireRole("md","desk1","desk2")` (`QUOTATION_ROLES`) — the new route inherits this automatically, identical to `/history`.

No new role or permission was invented. A user who cannot generate quotations today still cannot see quotation intelligence or trigger a duplicate check meant for the quotation form (the duplicate-check endpoint itself is reachable by any authenticated user, exactly as the pre-existing sales/billing/tender ones already are — Phase 5 did not change that existing boundary's shape, only added a 4th case to it).

## No automatic business actions

`SmartQuotationPanel` and `QuotationIntelligenceTab` are pure display components — neither calls `generateQuotation()`, neither can trigger a PDF, an email, or a WhatsApp message. The existing "Generate PDF Quotation" button remains the only path to `POST /quotation/generate`, unchanged, still requiring an explicit user click. No approval, discount, or price was ever set automatically.
