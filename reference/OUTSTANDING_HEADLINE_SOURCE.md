# The outstanding headline figure — which Tally number we show, and why

**Status:** interim, pending the accountant's confirmation.
**Owner decision:** 2026-12-07.

## The problem

Tally reports **two different answers** for what is owed, and they
disagree. Both come straight from Tally; neither is this app's
calculation.

| | Receivables | Payables |
|---|---|---|
| Bill register (Bills Receivable / Bills Payable) | ₹1,23,89,053.08 | ₹88,58,383.32 |
| Balance Sheet group total (Sundry Debtors / Creditors) | ₹1,22,96,036.68 | ₹17,62,601.65 |
| Difference | ₹93,016.40 (0.76%) | **₹70,95,781.67 (402.57%)** |

They diverge when a payment is posted **on account without being
allocated against a specific bill**: the party's ledger balance drops,
but the bill stays open in the register.

Ruled out as causes during the 2026-12-06 investigation: sign convention
(no negative bills), period scoping (identical totals for from-dates of
2020, 2024, 2025 and 2026), the parser field (reads `BILLCL`), and group
membership (42 of the 60 payable parties *are* under Sundry Creditors,
which accounts for only ₹2,72,428.40 of the gap).

## What we show

The **headline** figure on every page, the dashboard, PermaBot and the
daily report is the **Balance Sheet ledger balance**.

The **bill-wise register stays as the detail** — party-wise bills and the
ageing buckets, unchanged. The ageing buckets sum to the *bill-wise*
total, not to the headline. That is expected and is not a reconciliation
error in this app.

Every place that states a total also carries the reconciling line:

```
Bill-wise pending ₹X − unadjusted on-account/advances ₹Y = Ledger balance ₹Z
```

If the chosen source has nothing synced, the figure reads **"Not
available"** with the reason. It is never silently replaced by the other
source — on payables that substitution would be a 402% error.

## The setting

One setting controls it everywhere:
`agent_core/outstanding_intelligence/headline_source.py`.

Valid values: `ledger_balance` (the default) and `bill_wise`.

Precedence, highest first:

1. the `OUTSTANDING_HEADLINE_SOURCE` environment variable
2. `data/outstanding_intelligence/headline_source.json`, written by
   `set_headline_source()` (role `md` only, audited as
   `outstanding.headline_source_changed`)
3. the default, `ledger_balance`

To switch after the accountant replies, set it once — pages, PermaBot,
the analytics views and the daily report all follow, no code change.

## For the accountant — where the payables gap sits

These ledgers have open bills in the bill register that their ledger
balance no longer shows. Live figures, 2026-12-07; the live list is on
the Outstanding page under "Payables — what we owe".

| Party | Open bills | Ledger balance | To review |
|---|---:|---:|---:|
| TLV India Private Limited | ₹33,70,233.00 | ₹15,52,561.00 | ₹18,17,672.00 |
| Berrio Logistics India Pvt Ltd | ₹11,91,160.00 | ₹3,068.00 | ₹11,88,092.00 |
| VALV TECHNOLOGIES PRIVATE LIMITED | ₹11,65,896.50 | ₹2,19,070.04 | ₹9,46,826.46 |
| CS INSTRUMENTS INDIA PRIVATE LIMITED | ₹5,01,087.00 | ₹0.00 | ₹5,01,087.00 |
| CLAAT CORPORATE ADVISORS LLP | ₹2,64,600.00 | ₹0.00 | ₹2,64,600.00 |
| Teamglobal Logistics Pvt Ltd | ₹3,10,055.64 | ₹91,543.36 | ₹2,18,512.28 |
| VRL LOGISTICS LIMITED | ₹1,82,225.00 | ₹2,694.00 | ₹1,79,531.00 |
| SLN Enterprises (Courier) | ₹1,44,782.00 | ₹224.00 | ₹1,44,558.00 |
| FedEX | ₹1,24,421.22 | ₹135.00 | ₹1,24,286.22 |
| CHANDRA CFS AND TERMINAL OPERATORS PVT LTD | ₹78,416.00 | ₹0.00 | ₹78,416.00 |

These ten account for **₹54,63,580.96 of the ₹70,95,781.67 gap** (77%).

The fix is in Tally, not here: allocate those on-account payments
against their bills. Once the two reports agree, the choice of headline
source stops mattering.

## Where this lives

| Concern | File |
|---|---|
| The setting | `agent_core/outstanding_intelligence/headline_source.py` |
| Balance Sheet totals sync + store | `agent_core/tally_history/balance_sheet_totals.py` |
| Headline + reconciliation + gap-by-party | `agent_core/tally_history/bills_current.py` |
| What the pages consume | `smart_accounts.calculate_outstanding_analysis()` |
| What PermaBot is told | `agent_core/llm/system_prompt.py` (`OUTSTANDING_HEADLINE_NOTE`) |
| SQL view | `agent_core/analytics_store/ask_views.py` (`v_outstanding_reconciliation`) |
| Tests | `tests/test_outstanding_headline_source.py`, `next-app/tests/outstanding-headline-source.test.tsx` |
