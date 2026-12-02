# Portal Upgradation — Status against Mani's emails

Source: Mani (Tender desk), cc MD — **21 May 2026 "Portal Upgradation"**
and the **2 Dec 2026** follow-up ("Unable to edit the quotation number …
please check that all points in the Portal Upgradation mail are updated").

Audited against the live code on **2026-12-03**. One row per requirement.
"Where" is the real file/page that owns it today.

Legend: **Done** = working and verified · **Partial** = exists but misses
part of the ask · **Missing** = not built.

---

## A. The 2 Dec 2026 email — quotation number editable

| # | Requirement | Status | Where | What's left |
|---|---|---|---|---|
| A1 | Quotation No. editable on **New** screen | **Done** | `next-app/components/quotation/new-quotation-tab.tsx`, `fastapi_service/routers/quotation.py` | — |
| A2 | Quotation No. editable on **Edit** screen (renumber) | **Done** | same | — |
| A3 | Duplicate blocked, English message | **Done** | `_assert_number_is_free()` → 409 `Quotation number … already exists` | — |
| A4 | Quotation **Date** editable (old quotations) | **Done** | `_parse_quote_date()`, `quote_date` field | — |
| A5 | Auto-counter = highest + 1, never reused | **Done** | `_highest_used_num()` | — |
| A6 | Renumber renames PDF + `_v1`/`_v2` backups | **Done** | `_rename_quote_pdfs()` | — |
| A7 | Audit entry on number change | **Done** | `quotation.number_changed` via `record_decision` | — |
| A8 | Permissions: desk own only, md all | **Done** | `_require_ownership()` | — |

Verified against the **running app** on 2026-12-03 (commits `fa1e0bd`,
`8b24783`). Two bugs found doing that verification and fixed:

- Deleting a **draft** quotation was a hard 500 — `file` is `""` for a
  draft, and `os.path.join(QUOTE_DIR, "")` is the quotations directory, so
  `os.remove()` was called on the folder. Mani could not delete a draft.
- Express **hung** (no response at all) whenever FastAPI returned a
  non-JSON error body, because `unwrapPyError`'s `JSON.parse` threw inside
  the `catch`. This is what made the first verification run time out.

**Section A is complete.**

---

## B. The 21 May 2026 email — module by module

### B1. Tenders / Quotations

| # | Requirement | Status | Where | What's left |
|---|---|---|---|---|
| B1.1 | Category dropdown Product / Service | **Done** | `new-tender-tab.tsx`, `new-quotation-tab.tsx` | — |
| B1.2 | Fields change by category | **Done** | both tabs branch on `category` | — |
| B1.3 | Offer No. editable **+ unique** | **Partial** | `new-tender-tab.tsx`; `modules_data.get_next_offer_no()` | No uniqueness check — `save_tender()` **silently overwrites** a record with the same `offer_no`. Needs the quotation-number rules (validate, unique, 409). |
| B1.4 | Date editable | **Done** | `new-tender-tab.tsx` | — |
| B1.5 | Client Name required **+ autocomplete** | **Partial** | plain `<Input>` in `new-tender-tab.tsx` | Quotations has `ClientCombobox`; Tender does not. Reuse it. |
| B1.6 | Address | **Done** | `new-tender-tab.tsx` | — |
| B1.7 | City | **Missing** | — | Not in `TenderRecord` or `tenders.json`. |
| B1.8 | Pincode | **Missing** | — | Same. |
| B1.9 | State dropdown (all states + UTs) | **Done** | `tender.py INDIAN_STATES` (37 entries) | — |
| B1.10 | State Code auto from state | **Missing** | — | Quotation has a manual `state_code` box; nothing derives it. Need a state→code map (GST codes). |
| B1.11 | Client GSTIN, format-validated | **Partial** | quotation has a free-text `gstin` | No validation anywhere; Tender has no GSTIN field. |
| B1.12 | Tender/Offer Value, auto from items, overridable | **Partial** | `calcTenderTotals()` | Value is a manual number; not derived from line items. |
| B1.13 | Contact person / Phone / Email | **Missing** | — | Not in any store. |
| B1.14 | Remarks / other details | **Done** | `new-tender-tab.tsx` | — |
| B1.15 | Line items + GST + PDF still work | **Done** | `quotation.py` `_calc_totals`, `quotation_pdf.py` | Must not regress. |
| B1.16 | Status Draft → Final → Awarded / Lost / Cancelled **with date** | **Partial** | Tender has Pending/Won/Lost/Cancelled; quotation has draft/final | Two different vocabularies, no "Awarded", no status-change date. |

### B2. Awarded module

| # | Requirement | Status | Where | What's left |
|---|---|---|---|---|
| B2.1 | Category dropdown, auto from linked quotation | **Partial** | `awarded-tab.tsx` `handleSelect()` | Auto-fills from the selected **tender**, not from quotations. |
| B2.2 | Offer No. **searchable** dropdown w/ number, client, date, value | **Partial** | plain `<select>` of `offer_no — client_name` | No search; no date/value shown; lists tenders only. |
| B2.3 | Auto-fill Client, Address, State | **Partial** | `handleSelect()` fills client + address | **State is not filled** (not in `AwardedRecord`). |
| B2.4 | "View quotation" link | **Missing** | — | — |
| B2.5 | Product: Type of Product, Quantity + unit, Delivery date | **Missing** | `awarded-tab.tsx` has no product-detail block | Only service fields exist. |
| B2.6 | Service: Validity from–to, Type of Audit dropdown, No. of Audits | **Partial** | free-text `validity`, `type_of_audit`, `no_of_audits` | `validity` is a single "months" box, not from–to. Audit type is free text, not an editable dropdown list. |
| B2.7 | Saving Awarded sets quotation status "Awarded" | **Partial** | `save_awarded_entry()` sets linked **tender** `status="Won"` | Does not touch `quote_log.json`, so Past Quotations never shows "Awarded". |
| B2.8 | One Awarded per quotation (warn; md override) | **Missing** | `save_awarded()` overwrites by `offer_no` | No duplicate guard at all. |

### B3. Sales module

| # | Requirement | Status | Where | What's left |
|---|---|---|---|---|
| B3.1 | Pick Awarded entry → auto-fill | **Partial** | `invoices.py GET /awarded`, `new-invoice-tab.tsx` | Not searchable; does not fill State or Type of Supply. |
| B3.2 | Invoice No. editable + unique, clear error | **Done** | `invoices.py` 409 + `confirm_duplicate` | — |
| B3.3 | Invoice Date editable | **Done** | `new-invoice-tab.tsx` | — |
| B3.4 | Client Name / Address | **Partial** | `client_name` only | **No address field** on an invoice. |
| B3.5 | State dropdown all states + UTs | **Done** | `modules_data.INDIAN_STATES` | — |
| B3.6 | State Code auto | **Missing** | — | — |
| B3.7 | Client GSTIN optional | **Missing** | — | Not in `InvoiceRequest`. |
| B3.8 | P.O. No. / P.O. Date | **Partial** | `po_no` only | **No `po_date`.** |
| B3.9 | Type of Supply/Service | **Missing** | — | — |
| B3.10 | Line items: Desc, HSN/SAC, Qty, Unit, Price, Total | **Partial** | `InvoiceItem{desc,qty,unit,rate}` | **No HSN/SAC**; total is computed but not stored per line. |
| B3.11 | "Apply GST" toggle, default ON | **Missing** | GST always applied | — |
| B3.12 | GST rate dropdown 0/5/12/18/28, default 18 | **Partial** | `gst_rate` float, `GST_RATES` exists in `modules_data` | Not surfaced as a dropdown in the UI. |
| B3.13 | Karnataka → CGST+SGST, else IGST, auto-switch | **Done** | `modules_data.calculate_gst()` | — |
| B3.14 | Live auto-calculation | **Done** | `new-invoice-tab.tsx` | — |
| B3.15 | Subtotal / CGST+SGST or IGST / GST Amt / Grand Total, 2 dp | **Partial** | all computed | Rounding is not pinned to 2 dp (`grand_total` from `calculate_gst` is a raw float; quotation uses `int()`). |
| B3.16 | Grand Total **in words** (Indian format) | **Missing** | — | No helper exists anywhere in the repo. |
| B3.17 | Status Unpaid / Partly paid / Paid (+ amount, date) | **Missing** | — | Optional per Mani, but not built. |

### B4. Common to all three modules

| # | Requirement | Status | Where | What's left |
|---|---|---|---|---|
| B4.1 | List page: columns, search, filters, sort, pagination | **Partial** | `saved-tenders-tab.tsx` (39 lines), `invoice-list-tab.tsx` (66), `AwardedListTab` | Plain `DataTable`s. No filters (category/date/state/client/status), no sort, no pagination, no "created by" column. |
| B4.2 | View + Edit on every record | **Partial** | Tender edits via a dropdown; Quotations has real Edit | Awarded and Invoices have **no edit path at all**. |
| B4.3 | Linked-records panel Quotation ↔ Awarded ↔ Sales | **Missing** | — | Nothing joins the three stores for display. |
| B4.4 | Excel export of filtered list | **Missing** | — | No export helper in the repo. |
| B4.5 | Unsaved-changes warning | **Partial** | `new-quotation-tab.tsx` only | Tender / Awarded / Invoice forms have none. |
| B4.6 | Required-field validation in English | **Partial** | some inline checks | Inconsistent; not all required fields covered. |
| B4.7 | Loading / empty states | **Done** | `SectionSkeleton`, `ErrorState` | — |
| B4.8 | Sidebar group "Tenders & Sales" with Quotations / Awarded / Sales Invoices | **Missing** | `nav-config.ts` has Quotations, Invoices, Tender scattered under "Operations" | No Awarded nav item; no group. |
| B4.9 | Mobile-friendly at 360px | **Partial** | shared UI is responsive | The new wide tables/forms need checking. |

### B5. Desk ownership (owner's 2026-12-03 clarification)

| # | Requirement | Status | Where | What's left |
|---|---|---|---|---|
| B5.1 | Quotations/Awarded = desk2; Sales = desk1; md all | **Partial** | `tender.routes.ts` `requireRole("md","desk2")`; `invoices.routes.ts` `requireRole("md","desk1")` | Right at module level, but see below. |
| B5.2 | desk1 **read-only** on Awarded | **Partial** | `invoices.routes.ts GET /awarded` gives desk1 awarded data | desk1 is blocked from all of `/api/tender/*`, so the Awarded **page** is unreachable for Lijo. |
| B5.3 | desk1 cannot edit Quotations/Awarded | **Partial** | blocked from `/api/tender/*` | But `QUOTATION_ROLES` includes `desk1`, so Lijo **can create and edit quotations** today. Needs tightening. |
| B5.4 | desk3 read-only on Sales Invoices | **Missing** | `requireRole("md","desk1")` | — |
| B5.5 | desk4 no access | **Done** | not in either role list | — |
| B5.6 | `saved_by` / `created_by` from session | **Missing** | `save_tender`/`save_awarded`/`create_invoice` store none | Quotations do this correctly; tender/awarded/invoices do not record an owner at all. |
| B5.7 | Per-record ownership filtering | **Missing** | — | Depends on B5.6. |
| B5.8 | Audit log on create/edit/delete/status change | **Missing** | only Quotations audit | Tender, Awarded, Invoices write **no audit entries**. |

---

## Summary

| Section | Done | Partial | Missing |
|---|---|---|---|
| A — quotation number (2 Dec) | 8 | 0 | 0 |
| B1 — Tenders/Quotations | 7 | 5 | 4 |
| B2 — Awarded | 0 | 5 | 3 |
| B3 — Sales | 5 | 7 | 5 |
| B4 — Common | 1 | 5 | 3 |
| B5 — Desk ownership | 1 | 3 | 4 |
| **Total** | **22** | **25** | **19** |

### Biggest real gaps, in the order they matter

1. **No ownership or audit on Tender / Awarded / Invoices** (B5.6-B5.8).
   These three stores record no owner and write no audit entries, so the
   desk rules cannot be enforced at all today. Everything else in B5
   depends on fixing this first.
2. **The three modules are not actually linked** (B2.7, B4.3). Awarded
   writes to `tenders.json`, never to `quote_log.json`, so a quotation
   never shows "Awarded". There is no chain view.
3. **No uniqueness on Offer No.** (B1.3) — `save_tender()` silently
   overwrites. Same class of bug as the quotation number, unfixed here.
4. **No Excel export, no amount-in-words, no state-code map** (B4.4,
   B3.16, B1.10/B3.6) — three small helpers that do not exist yet.
5. **Awarded has no Product fields** (B2.5) and no duplicate guard (B2.8).

### Decisions taken (noted per the owner's instruction)

- **Reuse, don't rebuild.** `tender.py`, `invoices.py`, `awarded-tab.tsx`,
  `new-tender-tab.tsx` and the quotation GST/state split stay; gaps are
  filled in place.
- **Quotations and Tenders stay separate stores.** `quote_log.json`
  (quotations, with PDFs) and `tenders.json` (tender tracker) are
  different things with different histories. Merging them is a data
  migration with real risk and was not asked for. The Awarded module will
  link to **both** by offer/quote number.
- **`desk1` keeps read access to Quotations** for now rather than being
  cut off immediately (B5.3). Removing it is a one-line change, but
  `QUOTATION_ROLES` is also used by Customer Follow-up, so the owner
  should confirm before Lijo loses quotation visibility entirely.
- **Status vocabulary** will be unified to Draft / Final / Awarded / Lost
  / Cancelled, with the existing Tender values mapped (`Pending`→`Draft`,
  `Won`→`Awarded`) on read, so no stored data is rewritten.

---

# Progress update — 2026-12-03

Built since the audit above. Every item marked Done here was verified
against the **running app**, not just unit-tested.

## Shared foundation (new — `agent_core/portal/`)

Pure logic, no file access, so its tests are hermetic by construction.

| What | Status | Where |
|---|---|---|
| Indian states + UTs **with GST state codes**, one source of truth | **Done** | `portal/states.py` |
| Old stored UT names still resolve (`Daman and Diu`, `Pondicherry`, `Orissa`) | **Done** | `_ALIASES` — read-side only, nothing rewritten |
| Invoice-correct 2dp rounding (half-UP, not banker's) | **Done** | `portal/money.py` |
| Amount in words, Indian format (lakh/crore) | **Done** | `portal/money.py` |
| GST: Apply toggle, 0/5/12/18/28, Karnataka→CGST+SGST else IGST | **Done** | `portal/gst.py` |
| GSTIN format + real check digit; state mismatch warns, never blocks | **Done** | `portal/gstin.py` |
| Desk permission matrix | **Done** | `portal/permissions.py` |
| Ownership, uniqueness, audit, atomic writes | **Done** | `portal/store.py` |
| Quotation ↔ Awarded ↔ Sales linking | **Done** | `portal/linking.py` |
| Status vocabulary unified on read | **Done** | `portal/config.py` |

`modules_data.calculate_gst()` now delegates to `portal/gst.py`. That
fixed a live bug on the way: it compared `state.lower() == "karnataka"`,
so `"KARNATAKA "` or any alias silently became IGST.

## Section A — 2 Dec email: **complete**, and two more bugs fixed

| # | Item | Status |
|---|---|---|
| A9 | Deleting a **draft** quotation was a hard 500 (`os.remove()` on the quotations folder) — Mani could not delete a draft at all | **Fixed** |
| A10 | Express **hung with no response** whenever FastAPI returned a non-JSON error body (`JSON.parse` threw inside the `catch`) | **Fixed** |
| A11 | Quotation deletes are now audited (`quotation.deleted`) | **Done** |

## Section B2 — Awarded module: **complete**

| # | Requirement | Status | Where |
|---|---|---|---|
| B2.1 | Category auto from linked quotation, changeable | **Done** | `add-awarded-tab.tsx` |
| B2.2 | **Searchable** Offer No. with number, client, date, value | **Done** | `offer-picker.tsx`, `GET /tender/offer-options` |
| B2.3 | Auto-fill Client, Address, **State** (+ derived State Code) | **Done** | state was never stored before |
| B2.4 | "View quotation" link | **Done** | also "View tender" |
| B2.5 | Product: Type of Product, Quantity + unit, Delivery date | **Done** | there were **no** product fields before |
| B2.6 | Service: Validity from–to, Type of Audit (editable list), No. of Audits | **Done** | `validity_from` / `validity_to` |
| B2.7 | Saving Awarded sets the **quotation** status to Awarded | **Done** | verified live: Past Quotations shows `Awarded` |
| B2.8 | One Awarded per quotation; warn, md can override | **Done** | 409 naming the existing P.O.; md needs `confirm_replace` |

## Section B5 — Desk ownership: mostly done

| # | Requirement | Status | Note |
|---|---|---|---|
| B5.1 | Module-level desk split | **Done** | enforced in Express **and** FastAPI |
| B5.2 | desk1 **read-only** on Awarded | **Done** | the whole router used to 403 desk1, so Lijo could not reach it at all |
| B5.3 | desk1 cannot edit Quotations/Awarded | **Partial** | Awarded/tender writes blocked. `QUOTATION_ROLES` still includes desk1 — shared with Customer Follow-up, so **owner decision needed** |
| B5.4 | desk3 read-only on Sales Invoices | **Missing** | invoices router untouched this pass |
| B5.6 | `created_by` from session | **Done** | tenders + awarded; a client-supplied owner is ignored |
| B5.7 | Per-record filtering | **Done** | `sales_visible_to()` scopes desk2's Sales view |
| B5.8 | Audit on create/edit/delete/status | **Done** | tenders + awarded + quotation deletes. Invoices still missing |

## Section B1 — Tenders/Quotations: the data-loss bug is fixed

| # | Requirement | Status | Note |
|---|---|---|---|
| B1.3 | Offer No. unique | **Done** | `save_tender()` used to **overwrite** the row. Verified live: 409, real `T-001` intact |
| B1.7-B1.13 | City, Pincode, State Code, GSTIN, Contact/Phone/Email | **Partial** | stored and accepted by the API; **form fields not added yet** |
| B1.16 | Status with date | **Partial** | vocabulary unified, `status_date` stored; dropdown not rebuilt |

## Still outstanding

- **PART 4 Sales module — not started.** The backend helpers it needs
  (GST toggle, rate dropdown, amount in words, state codes, GSTIN) are
  all built and tested; `invoices.py` has not been wired to them.
- **PART 2 form fields** — the new Tender/Quotation fields are accepted
  by the API but not yet on the screen.
- **PART 5** — list filters/sort/pagination, Excel export, the
  linked-records panel UI (`GET /tender/chain/:offerNo` exists and works),
  the "Tenders & Sales" sidebar group.
- **PART 7** — `PORTAL_USER_GUIDE.md`.

### A test-hygiene finding worth keeping

`test_phase_v4_tender_parser_{router,service}` isolated
`modules_data.TENDER_FILE`, but the write moved onto `PortalStore`, which
resolves its path from `portal.config.DEFAULT_PATHS` — so the write
slipped out from under the fixture and a fake "Indian Railways" tender
landed in the **real** `data/tenders.json`. It had been overwriting the
same row invisibly on every run for as long as the test existed;
refusing duplicates is what finally made it visible. Both fixtures now
isolate `DEFAULT_PATHS`, the fake row is removed, and the store's sha256
is unchanged across a full suite run.

**Any test that writes a portal record must patch
`agent_core.portal.config.DEFAULT_PATHS`** — patching `modules_data`
paths is no longer sufficient.
