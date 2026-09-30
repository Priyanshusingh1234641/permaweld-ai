# Phase 13 — Customer Identity Audit

Audit only. No customer data was merged, normalized, or modified. Every claim below was independently verified against current source and current data this session.

## Per-source findings

| Source | File(s) | Identifier column (real name) | Ledger-style? | GST | Email | Phone | Address | Unique ID | Internal consistency |
|---|---|---|---|---|---|---|---|---|---|
| **Sales** | `data/desk1_sales/sales_data.xlsx` (`utils/sales_loader.py`) | `Particulars` → `client_name` | Yes — Tally accounting terminology | No | No | No | No (Buyer/Consignee repeat the name) | No | **Inconsistent even with itself** — 44 real substring-collision pairs found across its own 5 years (Phase 12) |
| **Quotations** | `data/quotations/quote_log.json` | `client_name` (`ClientInfo` model) | No | **Yes, field exists** | No | No | Yes (`address`, `city`, `state`, `pincode`) | No | `client_name` populated in only 24/28 real records; `gstin` populated in only **10/28 (36%)** |
| **Billing/Invoices** | `data/desk3_accounts/billing_data.xlsx` | `Company` → `client_name` | No — informal, human-typed | No | No | No | No | No | A 4th distinct naming convention (`'Demo Customer 50'`, `'BPCL Mumbai'`, `'Demo Customer 47'` — case-inconsistent) |
| **Outstanding** | `data/desk3_accounts/outstanding_data.xlsx` | `Party's Name` → `client_name` | Yes — Tally terminology ("Party") | No | No | No | No | No | 55 unique names, zero *internal* collisions, but real cross-source mismatches vs. Sales (e.g. `'Demo Customer 06'` vs `'Demo Customer 06'`) |
| **Tenders** | tender workbooks (`utils/tender_loader.py`) | AI-inferred column → `client_name` | No — loosest naming of any source | No | No | No | No | No | Real variants: `'Demo Customer 55'` / `'Demo Customer 34'` / `'Demo Customer 39'` / `'Demo Customer 55(Bangalore)'` |
| **Visits** | `data/visits/client_visits.xlsx` (does not exist in this environment) | `client_name` (schema only) | No | No | No | No | No | No | No real data to assess — `contact_person` is a person, not a company identifier |
| **Client Lookup** | `fastapi_service/routers/client.py` | Queries the 4 sources above with one literal string | N/A | Not used | N/A | N/A | N/A | N/A | Post-Phase-12: exact-match only, no cross-source bridging attempted |
| **Data Entry** | `client-combobox.tsx` + `/api/client/list` | Free text, list is only a suggestion | N/A | N/A | N/A | N/A | N/A | N/A | **No enforcement** — a clerk can always type a new variant; this is very likely the root mechanism generating new name variants over time |
| **Tally / ledgers** | `tally_master.py` (Excel exports), `utils/tally_connector.py` (live XML) | `PARTYLEDGERNAME` (live) or free text (Excel) | Yes, when live | No | No | No | No | **No** — even the live Tally connector's basic voucher/ledger XML export carries no GUID, only the ledger name string | No evidence the live-sync path is what actually populates today's Excel files (manual-entry hallmarks present: "New Entries" sheet, voucher numbering) |

## Conclusion

**No source anywhere in this codebase — live or file-based — carries a stable, non-name unique customer identifier.** GST exists as a field in exactly one source (Quotations) and is populated in barely over a third of real records there. No source has email or phone. The only place a structured address exists is Quotations.

## Real matching evidence, classified

| Pair | Sources | Classification | Why |
|---|---|---|---|
| `'Demo Customer 50'` / `'BPCL Mumbai'` | Billing (same source) | **SAFE MATCH** | Obvious single-character typo, same site, no ambiguity |
| `'Demo Customer 35'` / `'Demo Customer 35'` | Tender (same source) | **SAFE MATCH** | Case-only variant |
| `'Demo Customer 47'` / `'Demo Customer 07'` | Billing ↔ Sales | **POSSIBLE MATCH** | Very likely the same real branch, but not provable from the strings alone |
| `'Demo Customer 06'` / `'Demo Customer 06'` | Outstanding ↔ Sales | **POSSIBLE MATCH** | Likely the same entity; punctuation/abbreviation differences only |
| `'BPCL Mumbai'` / `'Demo Customer 37'` / `'Demo Customer 53'` | Billing (same source) | **AMBIGUOUS MATCH** | Could be the same site's different product lines (legitimately distinct) or a genuine duplicate — cannot tell from the name alone |
| `'Demo Customer 18'` / `'Demo Customer 04'` | Sales (same source) | **UNSAFE MATCH** | Confirmed real, separate units with materially different revenue (₹40,950 vs ₹42,000) — this exact pair was the Phase 12 over-merge bug |
| `'Demo Customer 17'` / 12 real regional branch variants | Sales (same source) | **UNSAFE MATCH** | Parent-vs-named-branch pattern — branches are financially and operationally distinct and must stay separate |

The presence of real UNSAFE matches, found in the same proportions as SAFE and POSSIBLE ones, is the central finding of this audit: **no purely name-based heuristic can distinguish a safe match from an unsafe one at scale** — the same surface pattern (a shorter name being a substring/prefix of a longer one) produces both a harmless typo fix and a serious parent/branch conflation, depending on the specific real company involved. This is why Phase 12 deliberately narrowed to exact-match only, and why no confidence-scored fuzzy-matching approach is proposed here either.

See `PHASE13_CUSTOMER_IDENTITY_ARCHITECTURE.md` for the resulting decision.
