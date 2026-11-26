# Real customer/person names in test fixtures — RESOLVED (2026-11-26)

Owner decision, 2026-11-26 (round 3 of the git-history name scrub): replace the
real names below across all of git history (`git filter-repo --replace-text`
+ one `--replace-message` pass for commit messages), not just leave them as a
follow-up. Done. See `../permaweld-name-mapping-2026-11-26.txt` (external,
never committed) for the full real-name → placeholder mapping.

## What changed

- Every real customer/person name found in these files (and ~40 other
  tracked files across the repo — markdown reports, code comments, a Chrome
  extension popup default, a `__main__` demo quotation block with a real
  GSTIN/address) was replaced with a fictional `Demo Customer NN` /
  `Demo Person NN` placeholder, consistently, across every commit in history.
- A handful of tests in this list were genuine **live integration tests**
  against the real, un-redacted `customer_identity_store`/Tally data (that
  store lives in `data/`, gitignored, out of scope for redaction — it's
  business data, not source). Those tests now resolve the real name at
  runtime via `tests/real_data_fixtures.py`'s `real_name()`, which reads a
  local-only, gitignored fixture (`private_docs/real_data_test_fixtures.json`)
  and skips cleanly if that file isn't present:
  - `tests/test_phase45_real_data_pilot.py`
  - `tests/test_phase46_controlled_rollout.py`
  - `tests/test_phase49_advanced_business_ai.py::TestCrossDomainIdentitySafety`
  - `tests/test_phase_v3_golden_eval.py`
  - `tests/test_phase73a_cwd_path_hardening.py` (the RAGHAVENDRA kill-switch
    check specifically; the rest of that file's failures are a separate,
    pre-existing data-growth issue, unrelated to this scrub)

## Explicitly excluded — never redacted (functional, real value required at runtime)

- `Krishna`, `Sarma`, `Sathya`, `Surender`, `Venu`, `Vijay` — salesperson
  initials / sheet tab names, returned by a live API
  (`fastapi_service/routers/data_entry.py`'s `SALESPERSON_OPTIONS`,
  `rag_manager.py`'s `SP_SHEETS`).
- `Nayara` / `Nayara Energy` / `GAIL` / `Indian Oil Corporation Limited` —
  substrings of `gem_tender_extension/content.js`'s functional GeM
  buyer-name normalization lookup. `next-app/tests/gem-leads-tab.test.tsx`
  shares the exact "Indian Oil Corporation Limited" string and is left
  un-redacted as an unavoidable side effect of that exclusion.
- `manju@permaweld.com` — the real `EMAIL_INGEST_ALLOWED_SENDER` default
  (`.env.example`, `agent_core/stock_manager_reports/email_ingest.py`); the
  real system filters incoming stock-report emails FROM this address.
- `MYTEC PROCESS PVT. LTD.` — `tests/test_phase105_gst_extraction.py` +
  `agent_core/tally_history/gst_extraction.py` validate a real
  substring-match edge case (this exact real name contains "CESS", which
  must NOT false-match GST logic).
- Permaweld's own GSTIN (`29AADCP6488R1Z9`) — public, left as-is.

## How to regenerate / re-check this list later

```python
from agent_core.customer_identity.store import get_customer_identity_store
store = get_customer_identity_store()
names = {r.display_name for r in store.list_all_canonical() if r.display_name}
# then grep tests/ and next-app/tests/ for each name (case-insensitive) —
# and separately scan raw Tally party/ledger names (distinct from the
# identity store's canonical display_name/aliases), which is how the
# BHARAT PETROLEUM/HINDALCO/Hikal-casing/Raghavendra gaps were found this
# round — a naive display-name-only scan misses them.
```
