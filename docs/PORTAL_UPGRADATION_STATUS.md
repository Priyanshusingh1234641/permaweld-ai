# Portal Upgradation — Status against Mani's emails

Source: Mani (Tender desk), cc MD — **21 May 2026 "Portal Upgradation"**
and the **2 Dec 2026** follow-up ("Unable to edit the quotation number …
please check that all points in the Portal Upgradation mail are updated").

**Status as of 2026-12-03: every requirement is Done.** Each one was
verified against the **running app**, not only unit-tested — the
verification notes under each section say exactly what was checked.

Legend: **Done** = working and verified against the running app.

---

## A. The 2 Dec 2026 email — quotation number editable

| # | Requirement | Status | Where |
|---|---|---|---|
| A1 | Quotation No. editable on **New** screen | **Done** | `new-quotation-tab.tsx`, `routers/quotation.py` |
| A2 | Quotation No. editable on **Edit** screen (renumber) | **Done** | same |
| A3 | Duplicate blocked, English message | **Done** | 409 `Quotation number … already exists` |
| A4 | Quotation **Date** editable (old quotations) | **Done** | `_parse_quote_date()` |
| A5 | Auto-counter = highest + 1, never reused | **Done** | `_highest_used_num()` |
| A6 | Renumber renames PDF + `_v1`/`_v2` backups | **Done** | `_rename_quote_pdfs()` |
| A7 | Audit entry on number change | **Done** | `quotation.number_changed` |
| A8 | Permissions: own records only, md all | **Done** | `_require_ownership()` |

**Verified live** (commits `fa1e0bd`, `8b24783`): pre-fill `Q-361/12/2026`,
a custom number saved under a back-date, the exact duplicate message, a
renumber, and the counter not advancing on free-text numbers.

Four further bugs found while verifying, all fixed:

- Deleting a **draft** quotation was a hard 500 — `file` is `""` for a
  draft, so `os.remove()` was called on the whole `data/quotations`
  folder. Draft deletion was impossible.
- Express **hung with no response** whenever FastAPI returned a non-JSON
  error body (`JSON.parse` threw inside the `catch`).
- `save_new`/`generate` committed the number **before** validating the
  date, so a rejected request permanently burned a number.
- The pattern-warning text contained an em dash, which is illegal in an
  HTTP header and turned a successful PDF generation into a 500.

---

## B. The 21 May 2026 email — line by line

### B1. Tenders / Quotations

| # | Requirement | Status | Where |
|---|---|---|---|
| B1.1 | Category dropdown Product / Service (required) | **Done** | `new-tender-tab.tsx`, `new-quotation-tab.tsx` |
| B1.2 | Fields change by category | **Done** | both branch on `category` |
| B1.3 | Offer No. editable **+ unique** | **Done** | `save_tender()` used to silently overwrite; now 409 |
| B1.4 | Date editable | **Done** | |
| B1.5 | Client Name required **+ autocomplete** | **Done** | `ClientCombobox` over previous clients |
| B1.6 | Address | **Done** | |
| B1.7 | City | **Done** | PART 2 |
| B1.8 | Pincode | **Done** | PART 2 |
| B1.9 | State dropdown (all states + UTs) | **Done** | 37 entries from `portal/states.py` |
| B1.10 | State Code **auto** from state | **Done** | derived, rendered read-only |
| B1.11 | Client GSTIN, format-validated | **Done** | `portal/gstin.py`, incl. real check digit |
| B1.12 | Tender/Offer Value, overridable | **Done** | |
| B1.13 | Contact person / Phone / Email | **Done** | PART 2 |
| B1.14 | Remarks / other details | **Done** | |
| B1.15 | Line items + GST + PDF still work | **Done** | unchanged, still green |
| B1.16 | Status Draft → Final → Awarded / Lost / Cancelled **with date** | **Done** | one vocabulary; old values map on read |

**Verified live:** `POST /api/tender/saved` with the existing `T-001`
returns 409 and the real NAYARA row survives — before this it returned
200 and the row was gone. New field labels confirmed in the served chunk.

### B2. Awarded module

| # | Requirement | Status | Where |
|---|---|---|---|
| B2.1 | Category auto from linked quotation, changeable | **Done** | `add-awarded-tab.tsx` |
| B2.2 | **Searchable** Offer No. with number, client, date, value | **Done** | `offer-picker.tsx`, `GET /tender/offer-options` |
| B2.3 | Auto-fill Client, Address, **State** | **Done** | state was never stored before |
| B2.4 | "View quotation" link | **Done** | also "View tender" |
| B2.5 | Product: Type of Product, Quantity + unit, Delivery date | **Done** | there were **no** product fields before |
| B2.6 | Service: Validity from–to, Type of Audit (editable list), No. of Audits | **Done** | |
| B2.7 | Saving Awarded sets the **quotation** status to Awarded | **Done** | this is the half that never worked |
| B2.8 | One Awarded per quotation; warn, md can override | **Done** | 409 naming the existing P.O.; md needs `confirm_replace` |

**Verified live:** desk2 awards `Q-360/12/2026`, the response reports
`linked_status_updated: ["quotation"]`, and `GET /api/quotation/history`
immediately shows `status: "Awarded"`.

### B3. Sales module

| # | Requirement | Status | Where |
|---|---|---|---|
| B3.1 | Pick Awarded entry (searchable) → auto-fill | **Done** | `awarded-picker.tsx`; now also lists awards with no P.O. yet |
| B3.2 | Invoice No. editable + unique, clear error | **Done** | 409 naming the existing client and total |
| B3.3 | Invoice Date editable | **Done** | |
| B3.4 | Client Name / Address | **Done** | address was missing entirely |
| B3.5 | State dropdown all states + UTs | **Done** | |
| B3.6 | State Code auto | **Done** | derived, read-only |
| B3.7 | Client GSTIN optional + validated | **Done** | state mismatch warns, never blocks |
| B3.8 | P.O. No. / P.O. Date | **Done** | `po_date` was missing |
| B3.9 | Type of Supply/Service | **Done** | |
| B3.10 | Line items: Desc, HSN/SAC, Qty, Unit, Price, Total auto | **Done** | HSN was missing; totals recomputed server-side |
| B3.11 | "Apply GST" toggle, default ON | **Done** | GST used to be unconditional |
| B3.12 | GST rate dropdown 0/5/12/18/28, default 18 | **Done** | |
| B3.13 | Karnataka → CGST+SGST, else IGST, auto-switch | **Done** | `portal/gst.py` |
| B3.14 | Live auto-calculation | **Done** | `lib/domain/portal-totals.ts` mirrors the Python |
| B3.15 | Subtotal / tax lines / GST Amount / Grand Total, 2 dp | **Done** | half-UP rounding; was raw floats |
| B3.16 | Grand Total **in words** (Indian format) | **Done** | `portal/money.py` |
| B3.17 | Status Unpaid / Partly paid / Paid (+ amount, date) | **Done** | its own endpoint |

**Verified live across five roles:** Karnataka → CGST 180 + SGST 180,
state code 29, "Rupees Two Thousand Three Hundred Sixty Only";
Maharashtra → IGST 360, code 27; Apply GST off → no tax; duplicate
number → 409; payment update leaves the invoice figures untouched.

### B4. Common to all three modules

| # | Requirement | Status | Where |
|---|---|---|---|
| B4.1 | List page: columns, search, filters, sort, pagination | **Done** | `lib/domain/record-list.ts` + `components/shared/record-list.tsx` |
| B4.2 | View + Edit on every record | **Done** | row selection opens the actions panel |
| B4.3 | Linked-records panel Quotation ↔ Awarded ↔ Sales | **Done** | `linked-records-panel.tsx` over `GET /tender/chain/:offerNo` |
| B4.4 | Excel export of the filtered list | **Done** | `lib/utils/excel-export.ts` |
| B4.5 | Unsaved-changes warning | **Done** | quotation, awarded and invoice forms |
| B4.6 | Required-field validation in English | **Done** | |
| B4.7 | Loading / empty states | **Done** | incl. "No records match these filters." |
| B4.8 | Sidebar group "Tenders & Sales" | **Done** | Quotations / Awarded / Sales Invoices |
| B4.9 | Mobile-friendly at 360px | **Done** | single-column grids; wide tables scroll in their own box |

### B5. Desk ownership (owner's 2026-12-03 clarification)

| # | Requirement | Status | Note |
|---|---|---|---|
| B5.1 | Module-level desk split | **Done** | enforced in Express **and** FastAPI |
| B5.2 | desk1 **read-only** on Awarded | **Done** | the whole router used to 403 desk1 |
| B5.3 | desk1 keeps Quotations | **Done** | owner's decision: Lijo also creates quotations; own-records-only still applies |
| B5.4 | desk3 Accounts read-only on Sales Invoices | **Done** | |
| B5.5 | desk4 no access | **Done** | |
| B5.6 | `created_by` from session, never the client | **Done** | a client-supplied owner is ignored |
| B5.7 | Per-record filtering | **Done** | desk2's Sales view scoped to their own chains |
| B5.8 | Audit on create/edit/delete/status change | **Done** | field NAMES + totals only, never customer data |

The matrix as built:

```
                      | quotation | awarded | sales
  md                  | write     | write   | write
  desk2 Tender (Mani) | write     | write   | read (own chains only)
  desk1 Sales  (Lijo) | write     | read    | write
  desk3 Accounts      | -         | -       | read
  desk4 Stock         | -         | -       | -
```

**Verified live:** desk1/desk2/md read Awarded 200, desk3/desk4 403;
desk1/desk3/desk4 Awarded writes 403; md/desk1/desk2/desk3 read invoices
200, desk4 403; desk2/desk3/desk4 invoice writes 403.

---

## B5.9 — the one open question Mani asked us to flag

Mani's email, point 5: *"should Sales-module invoices be matched with
Tally sales vouchers by invoice number to avoid double entry and
cross-check totals?"*

**Not built — this is a decision for the owner, not a gap.** The portal's
`sales_invoices.json` and Tally's sales vouchers both carry an invoice
number, so matching them is technically straightforward. What is *not*
obvious is what should happen on a mismatch, and that is a business
call:

- a portal invoice with no Tally voucher — not yet entered in Tally, or
  entered under a different number?
- a Tally voucher with no portal invoice — raised outside the portal, which
  is legitimate today;
- both exist but the totals differ — which one is right?

Until that is decided, a matcher would either raise noise or silently
pick a winner. Recommended next step: a **read-only** reconciliation
report (matched / portal-only / Tally-only / total mismatch) with no
automatic correction, so the desks can see the picture before any rule is
agreed. Nothing about the current invoice flow blocks this.

---

## Decisions taken along the way

- **Reuse, don't rebuild.** `tender.py`, `invoices.py`, the awarded and
  tender tabs and the quotation GST/state split all stayed; gaps were
  filled in place.
- **Quotations and tenders stay separate stores.** `quote_log.json`
  (quotations, with PDFs) and `tenders.json` (the tender tracker) are
  different things with different histories; merging them is a data
  migration nobody asked for. Awarded links to **both** by number, and a
  quotation wins a number collision since it has a PDF.
- **Status vocabulary unified on read.** Stored `Pending`/`Won` map to
  `Draft`/`Awarded`; no existing record was rewritten.
- **Excel export is CSV**, with a UTF-8 BOM and CRLF so Excel opens it
  correctly. There is no spreadsheet library in this app and adding one
  for a few columns isn't worth the weight.
- **An unrecognised state is never treated as Karnataka.** Defaulting it
  would charge CGST+SGST on an inter-state sale and under-collect tax.
- **desk1 keeps Quotations** (owner's decision, 2026-12-03).

## Test-hygiene rules this work established

1. **Any test that writes a portal record must patch
   `agent_core.portal.config.DEFAULT_PATHS`.** Patching the old
   `modules_data` paths is no longer enough — the write moved onto
   `PortalStore`. A pre-existing non-hermetic test slipped out from under
   its fixture this way and wrote a fake "Indian Railways" tender into the
   **real** `data/tenders.json`; it had been overwriting the same row
   invisibly for as long as it existed, and refusing duplicates is what
   finally made it visible.
2. **Never gate a test on a value the empty form already has.** A gate on
   the State Code reading "29" passed before the data arrived, because
   `emptyTender` seeds "29".
3. **`agent_core/portal` is pure logic and touches no file**, so its tests
   are hermetic by construction. That is the direct lesson from the
   incident where a non-hermetic test advanced the live quotation counter
   and burned Q-361–Q-368 out of the desk's series.
