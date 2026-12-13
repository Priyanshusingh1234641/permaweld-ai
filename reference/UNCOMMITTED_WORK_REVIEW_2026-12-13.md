# The four pre-existing uncommitted changes — what they are, and what I'd do

2026-12-13. These were already in the working tree before this session's
work and are **untouched** — nothing below has been staged, committed or
reverted. This is the summary you asked for so you can decide.

---

## 1. `agent_core/stock_intelligence/product_intelligence.py` (+83 / −4)

**RECOMMEND: COMMIT.**

Adds `_latest_report_dispatched_by_product()`, a fallback source for
`verified_dispatched_qty`.

The problem it solves is real and is documented in the diff itself: the
legacy Dispatch Log (the "Billing & Dispatch" sheet in
`data/stock/stock_entries.xlsx`) parses to a **completely empty**
DataFrame — 0 rows, not stale — because that workbook is a leftover
bootstrap file. That made `verified_dispatched_qty` `None` for *every*
product, which made `build_stock_reconciliation()` skip *every* row, so
the Reconciliation tab showed nothing at all. The fallback reads the
stock manager's daily report, which already carries a real per-item
Dispatch column.

What makes it commit-worthy rather than a hack:

- It does **not** touch the shared `compute_dispatch_totals_by_product()`
  that ~20 other call sites depend on — the comment says so explicitly
  and explains why.
- It only engages when the legacy log has **nothing at all**, so the
  normal path is byte-identical.
- It is honest about the difference: the fallback is a **single day's**
  dispatch, not a multi-month cumulative, and it says so in the
  per-product `data_source` label. It is deliberately **not** used for
  movement classification, because one day is too thin for a
  fast/slow-mover ranking.
- It documents a known limitation it does not fix (~20 `tally_item_name`
  values resolve from more than one SKU, so a colliding name's total is
  attributed to every row sharing it) and says why it is being left.

That is a careful change, not a quick patch.

**One caveat before you commit it:** `tests/test_smart_phase4_stock_intelligence.py::
TestProductIntelligence::test_verified_dispatched_absent_from_log_is_a_real_zero_not_unavailable`
currently **fails**. I verified by stashing that it fails **with and
without** this change — so it is not caused by it. The test asserts
`len(no_movement) > 0`, which can only be true when the Dispatch Log is
populated; it is a live-data-dependent test that broke when that log went
empty. Worth fixing in the same commit or the next one, but it does not
block this change.

## 2. `agent_core/stock_intelligence/stock_intelligence_service.py` (+12 / −8)

**RECOMMEND: COMMIT — together with #1, in the same commit.**

Rewrites only the `data_authority_note` string to describe what the code
in #1 actually does now. The old wording claimed dispatched quantity is
"read exclusively from the Dispatch Log", which stopped being true the
moment #1 landed.

Committing #1 without this would ship a user-facing note that
misdescribes its own data source — exactly the kind of quiet inaccuracy
this codebase's data-authority notes exist to prevent. They belong
together.

## 3. `agent_core/stock_intelligence/stock_reconciliation.py` (+18 / −13)

**RECOMMEND: COMMIT — same commit as #1 and #2.**

Two changes, both consequences of #1:

- the module docstring now describes the fallback, and
- `source_used` on each row is built from that row's own
  `data_source["dispatched_qty"]` instead of a hardcoded string, so a row
  says which source actually applied **to it**.

The hardcoded string would otherwise claim "Dispatch Log" on rows that
in fact came from the daily report. Same reasoning as #2.

## 4. `tests/test_phase25_dataset_quality.py` (+1 / −1)

**RECOMMEND: DISCARD.**

The entire diff is two trailing spaces added to a class declaration line:

```diff
-class TestDatasetValidator(unittest.TestCase):
+class TestDatasetValidator(unittest.TestCase):  
```

No behaviour change, no intent, almost certainly an accidental keystroke.
`git checkout -- tests/test_phase25_dataset_quality.py`. (The file's 19
tests pass either way.)

## 5. `reference/STATUS_2026-12-03.md` (untracked, 708 lines)

**RECOMMEND: COMMIT — but read §"risk #2" first, today.**

A thorough read-only status report: timeline since 2026-11-03, branch
state, scheduled tasks, data freshness, risks. It is the kind of document
that is worth having in history precisely because it is a point-in-time
snapshot.

**It contains a finding you should act on regardless of whether you
commit it:** it reports that the GitHub remote
`Priyanshusingh1234641/permaweld-ai` is **PUBLIC**, confirmed via an
unauthenticated API call returning `"private": false`. The report also
checked that no `.env`, credential, or `data/` file is in history and
that `users.json` is correctly gitignored and untracked — so nothing
secret is currently exposed. But a public repo for an internal business
system is a standing decision, not an accident to leave unexamined.

Committing the document does not make anything more public than it
already is. The repository visibility itself is the question.

---

## Suggested commands, once you have decided

```bash
# 1-3 together (they describe each other)
git add agent_core/stock_intelligence/product_intelligence.py \
        agent_core/stock_intelligence/stock_intelligence_service.py \
        agent_core/stock_intelligence/stock_reconciliation.py
git commit -m "Stock reconciliation: fall back to the daily report when the Dispatch Log is empty"

# 4 — accidental whitespace
git checkout -- tests/test_phase25_dataset_quality.py

# 5
git add reference/STATUS_2026-12-03.md
git commit -m "Add the 2026-12-03 read-only status report"
```

I have not run any of these.
