# PermaBot upgrade — plan and Phase 1 report

2026-12-14. Phase 1 is **done**; this document records what it does, how
it was verified, and what is left open. Phases 2-7 are **not yet
written** — see the note below.

No real customer or supplier name and no real rupee figure appears in
this document, per CLAUDE.md's rule: `reference/` is committed and
pushed, so anything with real figures belongs in `private_docs/`. The
Phase 1 screenshots are at `private_docs/screenshots/permabot_phase1/`.

---

## Phases 2-7 — awaiting the owner's master plan

The brief said "phases 1-7 as in my master plan". **That master plan is
not in this repository and was not included in the message**, so phases
2-7 are deliberately left blank rather than invented. Writing seven
plausible-sounding phases and presenting them as the owner's plan would
be a fabrication, and Phase 1 did not depend on them.

`reference/MASTER_V4_PROGRESS.md` is a different, already-complete plan
(email ingest, RFQ agent, payment chaser, OCR, tenders, WhatsApp,
approvals) and is not it.

Phase 1 itself was fully specified in the brief and is implemented in
full. **Send the phases 2-7 text and this section will be filled in.**

---

## Phase 1 — what was asked, and what was built

> 1. Every answer shows source + "data up to \<date\>".
> 2. 👍/👎 feedback per answer (stored; wrong answers become eval
>    candidates for my review).
> 3. Customer 360: "tell me everything about \<customer\>" → sales trend
>    (chart), outstanding + ageing, quotations, last order, top products.

### 1. Source and data date on every answer

**What already existed:** an instruction in the system prompt — "Always
state it plainly alongside any Tally-sourced figure, e.g. 'Tally data up
to 23 July 2025.'" That is an instruction to a model, and a model
complies most of the time.

**Why that is not the same thing.** "Every answer shows" is a guarantee,
and a guarantee cannot rest on a model remembering to write a sentence.

**What was built:** `agent_core/llm/provenance.py`. The block is computed
in code from the real tool payloads in `client.py`'s loop, validated
against a closed vocabulary, attached to `ChatResult`, and rendered by
`next-app/components/chat/answer-provenance.tsx` as its own element under
the answer. That component is mounted inside `AnswerBody`, which the text
panel, the voice transcript and the floating voice dock all already
share, so one mount covers every place an answer appears.

Three decisions worth stating:

- **It never invents a date.** Every date reported was read verbatim from
  a field a tool returned, or derived from the real voucher data by the
  app's single existing `get_tally_data_as_of_date()`. A turn whose tools
  carried no date shows "Data date not reported by this source" — never
  today's date. A non-ISO string (`03/04/2026` — 3 April or 4 March?) is
  refused rather than reformatted by guesswork.
- **Disagreeing sources report the EARLIEST date, flagged.** Tally
  voucher data and the live Excel stock sheet legitimately have different
  as-of dates. Taking the newest would overstate how current the older
  half is. The line shows the oldest, says "sources differ, showing the
  oldest", and lists each source's own date beneath.
- **It pops nothing.** Unlike `ui_action` and `_chart_spec`, provenance
  only *observes* the payload, so adding it cannot change what the model
  is sent.

A turn that called no tool — a greeting — gets no provenance block and no
source line at all. There is no data behind such an answer, so claiming a
source would be a lie.

### 2. Thumbs-down becomes an eval candidate

**What already existed:** the 👍/👎 widget, the feedback store behind it
and an md-only review list (MASTER TASK v3 Item 9). Confirmed working.

**What was missing:** the second half of the sentence. A thumbs-down went
into the feedback store and stopped there. The nearest existing thing,
`quality.generate_improvement_candidates()`, aggregates feedback into
*category-level* suggestions ("3 interactions reported as
INCORRECT_FACT") — useful, but not a question anyone can add to a
per-question eval suite.

**What was built:** `agent_core/llm/eval_candidates.py` plus three
md-only endpoints (list, YAML stub, resolve). A 👎 about the answer being
wrong becomes a `PENDING_REVIEW` candidate carrying the verbatim
question, the answer that was rated wrong, what the rater said, the tools
used and the as-of date. A 👍 never does, and neither does a
`SYSTEM_ERROR` or `NEEDS_CLARIFICATION` — the eval suite can only pin
"this question gives this number", and neither of those is that.

**Why it does not write `questions.yaml` itself.** A golden-eval case
needs `sql` and `check`, and the whole value of the suite is that those
two are written independently and disagree when something is wrong.
Generating both from a complaint would produce a case that passes by
construction — the exact tautology the identity cases were
mutation-tested against. So `to_yaml_stub()` emits the skeleton with
`sql: TODO` and `check: TODO`, and a human writes them. `ACCEPTED`
records the owner's decision; it does not edit the suite, the same way
`improvement_candidates.py`'s `DEPLOYED` records a decision rather than
performing an edit.

Registration failure can never fail a feedback submission — the user's
rating is already recorded, and losing the derived candidate is strictly
better than telling them their feedback did not save.

### 3. Customer 360

**Why a new tool rather than extending `get_customer_360`.** That tool
exists (Phase 28) and is unchanged, because it answers a different
question. It is built on the learning system's observation timeline, and
its outstanding figure is — by its own documented caveat — the most
recently recorded observation, not a current total. It has no monthly
trend, no ageing breakdown, no last-order date and no per-product
ranking: none of the five things asked for.

`agent_core/llm/customer_overview.py` answers from the analytics store
instead — the same DuckDB views PermaBot's own SQL tool queries, which
tie to Tally's Sales Register and Bills Receivable report. Both tools are
kept; the system prompt says which to use when.

**This only became possible on 2026-12-13.** Before the identity fix, 33%
of sales vouchers carried a NULL `canonical_customer_id`, and a
per-customer rollup keyed on that id silently lost a third of the
business. Customer 360 is the first feature that depends on that fix
being correct.

Each of the six sections is one guarded SELECT through
`run_analytics_sql()` — the same six-layer runner the model uses
(read-only connection, external access off, parser-level statement check,
allowlisted views, row and time limits, every query logged). The user's
text never reaches a query; only the resolved canonical id does, and it
is escaped anyway rather than trusted to be well-formed. A section that
fails is named in `unavailable_sections` rather than returning an empty
list that would read as "this customer has none".

The only arithmetic is the latest-vs-previous fiscal-year change, and
both of its inputs are also reported so the subtraction can be checked.
It carries a `basis` note saying the current year is incomplete — a part
year against a whole one makes any business look like it fell.

**Permissions are enforced in the backend, per section.** The tool gate
decides who may call it; `OVERVIEW_SECTION_ROLES` decides what comes
back. Each section's role list is copied from the gate that already
governs that same data elsewhere — sales from `get_sales_intelligence`,
outstanding from `get_outstanding_intelligence`, quotations from
`get_quotation_by_reference` — so Customer 360 can never become a way
around an existing restriction. A withheld section is reported by name
with the role that would be needed, never silently dropped, and the chart
is withheld with the trend it restates. `docs/permissions_matrix.json`
mirrors both gates and a contract test fails if they drift apart.

---

## Verification

| | |
|---|---|
| **Golden eval** | **137/137** (131 + 6 new Phase 1 cases) — en 85, hi 16, hinglish 36 |
| `tests/test_permabot_phase1.py` (new) | 74 tests, hermetic |
| `tests/test_permabot_ask_anything.py` | 55 passed, 182 subtests |
| `next-app/tests/answer-provenance.test.tsx` (new) | 12 tests |
| Playwright, desktop + mobile (new) | 6 passed |

**The 6 new eval cases contain no party name and no expected figure**, by
design: a hardcoded customer goes stale when a name is corrected and a
hardcoded figure goes stale on the next sync. They pin the aggregations
Customer 360 composes — the monthly trend, sales by fiscal year,
per-customer totals, the ageing breakdown, top products, quotation value.

**Mutation-tested**, so they are not tautologies. Two plausible real bugs
were injected and both were caught:

```
FAIL  ageing breakdown drops bills not yet due   -> SQL and independent computation differ
FAIL  top products ranked by quantity not value  -> row 3 key mismatch
```

The ageing case is the one worth keeping: a breakdown is only trustworthy
if it is exhaustive, so the buckets must sum to the raw pending total. A
bill falling through the CASE would vanish from the ageing table while
still being owed.

### What the Playwright specs do and do not prove

They drive the real built Next.js app and the real recharts rendering,
and stub two HTTP responses — `/api/auth/refresh` (no credential
available; CLAUDE.md forbids printing a plaintext test password) and the
chat endpoint (determinism, no per-run Claude cost). **They do not
exercise the browser → Express → FastAPI transport.**

They ran against a **second instance** on port 3100 with its own build
directory, not the live app — staff were online, so no restart was
allowed, and rebuilding the live `.next/` underneath a running server
would have broken it for them regardless. `next.config.ts` gained an
env-driven `distDir` for this; with `NEXT_DIST_DIR` unset the behaviour
is byte-identical to before.

One screenshot bug was found and fixed in the spec rather than the
product: recharts animates a line over ~1.5s while its dots appear
immediately, so the first capture showed a line stopping partway with
bare dots after it — which reads as a rendering bug when nothing is
wrong. The spec now waits for the curve to settle.

### One loose end, found and closed on 2026-12-14 (follow-up)

`tests/accuracy_benchmark/schema.py`'s `REAL_TOOL_ROLES` is a recorded
copy of the live `TOOL_ROLE_REQUIREMENTS`, and
`test_schemas_tool_role_map_still_matches_the_real_live_registry` exists
to fail when the two drift. Phase 1 made them drift and that test was
failing on the committed tree: four tools were missing from the recorded
copy — `get_customer_overview` (Customer 360 itself) and the three
analytics-store tools it answers through, `run_analytics_sql`,
`describe_analytics_tables` and `render_chart`.

Nothing was wrong with the live gates; the benchmark's mirror of them was
stale, which is precisely the failure that test is for. The four entries
are now recorded with the roles the live registry actually enforces, and
the benchmark structure suite passes 10/10 again.

### Two bugs the tests caught in the new code

1. **`run_sql` is not a tool.** The provenance source map named it; the
   real tool is `run_analytics_sql`. PermaBot's main SQL tool would have
   reported "source not declared" on most data answers. Caught by a test
   asserting every mapped tool is really in the allowlist.
2. **Two wrong keys against the real contracts.** `run_analytics_sql`
   returns `status: "success"` (not `"ok"`) and rows already as dicts;
   `charts.py` reads `chart_type` (not `type`) and `unit: "rupees"` (not
   `"inr"`). Each failed silently — every section came back empty and the
   chart simply never appeared. Found by running the tool against the
   real store rather than trusting the shapes.

---

## Rules observed

- **No restarts.** Staff were online from 09:30. FastAPI, Express and the
  live Next.js app were all left running untouched; the e2e run used a
  separate instance on another port. See "Needs a restart when the office
  is closed" below.
- **No `.env` and no Tally changes.** Nothing in this phase reads or
  writes either.
- **No emails.** Nothing in this phase sends anything.
- **Kill switch respected.** Every Phase 1 code path is read-only — no
  automation is triggered, no business record is written, so there is
  nothing for the kill switch to gate. The existing
  `check_automation_allowed()` calls are untouched.
- **PII masking** happens at `client.py`'s single existing choke point,
  which every tool result passes through. Nothing added here bypasses it.
- **Hermetic tests**: no network, no Claude call, no live service, and no
  write outside a per-test temporary directory.

---

## Needs a restart when the office is closed

Nothing in Phase 1 is live yet. All three services are serving pre-Phase-1
code and must be restarted, in this order, outside working hours:

1. **FastAPI** (`PermaweldFastAPI`) — picks up `agent_core/llm/*`
   (provenance, eval candidates, Customer 360, the tool and prompt
   changes) and the new `/api/ai/eval-candidates` endpoints. Follow
   CLAUDE.md's procedure: disable `PermaweldHealthCheck` first, verify
   the process is actually dead, FastAPI before Express, re-enable the
   health check at the end.
2. **Express** (`PermaweldExpress`) — no TypeScript under `server/src`
   changed, so no rebuild is needed; it is restarted only to keep the
   documented order.
3. **Next.js** — needs `cd next-app && npm run build` and then a kill and
   restart of the `next start` process. This is the one that carries the
   provenance line, so without it the UI half of Phase 1 is invisible
   even once FastAPI is restarted. Not a scheduled task; see CLAUDE.md.

Until then the new code is committed and tested but not serving.

---

## Known limitations

- **`get_customer_360` and `get_customer_overview` now overlap.** Both
  are kept deliberately and the prompt says which to prefer, but a model
  may still occasionally pick the older one for an "everything about"
  question. Worth watching in the feedback store; the cleanest eventual
  fix is to fold the observation timeline into the new tool and retire
  the old one, which is more than Phase 1 should do.
- **A branch site is a separate customer.** Whether the plants of one
  group should roll up for a Customer 360 is a business decision, not a
  matching problem. The tool answers for the matched site and says so.
- **The eval candidate store has no UI.** The three endpoints exist and
  are md-only; nothing in the app calls them yet, so reviewing candidates
  today means hitting the endpoint. A review screen is a natural Phase 2
  item if the master plan does not already place one.
- **Provenance describes which tools ran, not which figure came from
  where.** For a multi-source answer the line reports every source and
  the oldest date; it cannot say "this number is Tally and that one is
  Excel". Per-figure attribution would need the model's cooperation,
  which is the thing this phase deliberately stopped relying on.
