# PermaBot as a business analyst — voice fix, analysis mode, charts

2026-12-13. Covers the four parts of the owner's brief: the voice bug and
its root cause, multi-step analysis, charts in chat, and the tests/eval.

---

## Part 1 — The voice bug: root cause

**Typed questions worked. Spoken ones did not. Nothing was wrong with the
speech recognition, the transport, the language handling, or the TTS.**
The transcript reached the frontend correctly every time. The bug was in
**routing**, and it had two independent halves.

### Half 1 — the deterministic matcher swallowed the question

`hooks/use-voice-commands.ts` runs every transcript through
`matchIntent()` first, and only a transcript the matcher calls
`"unknown"` falls through to PermaBot. That design is right for commands
— "open sales" should never cost a Claude call. But the trigger lists in
`lib/voice/command-intents.ts` contain **bare single words**: `"sales"`,
`"stock"`, `"reports"`, `"analytics"`, `"invoices"`. The matcher matches
those as whole words *anywhere* in the transcript. So:

```
"why did sales drop compared to last year and how can we increase it"
  → matches the bare trigger "sales"
  → intent `sales`, kind "navigation"
  → app navigates to /sales and says "✅ Opening Sales..."
  → the question is NEVER sent to PermaBot, and never answered
```

Measured against the real intent set before the fix, **6 of 12** sample
analysis questions were swallowed this way — including every phrasing of
"why did sales drop", in English, Hindi and Hinglish:

| Transcript | Matcher verdict (before fix) |
|---|---|
| why did sales drop compared to last year and how can we increase it | `sales` (navigation) |
| compare this month sales with last month | `sales` (navigation) |
| pichle saal ke muqable sales kyun kam hui | `sales` (navigation) |
| sales kam kyun hui aur kaise badhayen | `sales` (navigation) |
| show me the monthly sales trend | `sales` (navigation) |
| how is business trending this quarter | `daily_summary` (canned summary) |

The text panel has **no matcher in its path at all** — which is exactly
why the same question typed has always worked.

**Fix:** `next-app/lib/voice/question-router.ts`, a new deterministic
layer. If a transcript is *question-shaped* (interrogatives and analysis
words in en/hi/hinglish) it routes to PermaBot even when the matcher
found an intent. Plain commands keep the deterministic path with no
Claude call. **`blocked` intents are checked first and always win** —
across both the single-match and the ambiguous-candidates shape, since
`matchIntent` resolves blocked intents in their own pass and can return
an ambiguous result made entirely of blocked candidates.

### Half 2 — the on-screen answer was truncated along with the spoken one

`VOICE_CHANNEL_NOTE` told Claude to keep **the whole answer** to 2-3
sentences with no tables. That was right when voice had no screen to show
anything on. It meant that even once a question reached PermaBot, the
half the user is *looking at* was shortened too.

**Fix:** the two halves now have different jobs. `DISPLAY` carries the
complete answer (table, suggestions, "How calculated"); `SPEECH` is a 2-4
sentence spoken summary in Indian number words. Three rendering sites were
updated to show the full answer: the text panel, `voice-transcript.tsx`,
and — found by the Playwright spec, having been missed first time round —
`voice-assistant.tsx`, the floating dock users actually see on every route,
which was rendering the answer as a bare `<p>{text}</p>` text node.

### Three further bugs found during live verification

Each was found by running the real pipeline, not by a test, and each is
now pinned by one.

1. **`**DISPLAY:**` broke the parser.** Once DISPLAY carried a long
   structured answer, Claude began writing the marker as part of that
   formatting. `_VOICE_RESPONSE_PATTERN` required a bare `DISPLAY:`, so
   the whole answer fell through the "didn't follow the format" path: the
   literal text `**DISPLAY:**` appeared at the top of the answer, and
   `speech_text` became the *entire* display answer, table and all. The
   pattern now tolerates markdown emphasis around both markers.
2. **A markdown table was being read aloud.** Even with the prompt saying
   "Never read a table aloud", a real Hinglish turn put the whole
   month-wise table in its SPEECH half. The prompt instruction stays; the
   *guarantee* is now `strip_unspeakable_markup()` in code, applied in
   both the one-shot and the live-streaming speech paths.
3. **Analysis turns hit the 30s per-call timeout.** "Why did sales drop…
   and how can we increase it?" failed with the honest `ai_timeout`
   result after 141s of retries. Generating a ~4,000-token structured
   answer does not fit in 30 seconds. Analysis turns now get 90s per call.

One pre-existing safety property was nearly lost and then kept: the old
code discarded Claude's SPEECH half entirely on an English turn, which
guaranteed no Devanagari drift. Keeping SPEECH (necessary, or a table gets
read aloud) would have dropped that, so English now runs the **same script
check** — it simply never regenerates, so an English turn still makes no
second Claude call.

---

## Part 2 — Analysis mode

`agent_core/llm/analysis_mode.py` classifies a question as analysis
deterministically (no model call) from why/how/compare/trend/improve
signals in all three languages. The classification changes exactly two
things and nothing else: a larger budget, and one extra prompt section.
It never touches the tool allowlist, RBAC, masking, or the SQL guard.

**Budget, as asked.** `AI_CHAT_ANALYSIS_MAX_TOOL_CALLS = 24` (vs 12),
derived from the 10 queries the required method genuinely needs, doubled
for the owner's own three-attempts-per-failing-query rule, plus 4 for
chart calls. Per-call timeout 90s; **whole-turn deadline 180s**, set from
the real measurements below rather than guessed. Every call it covers is
read-only.

**The method** (`ANALYSIS_MODE_NOTE`): state the facts on a like-for-like
basis first → break the change down by customer/product/month/region →
check related signals (overdue, pending quotations, stock-outs) → 3-5
suggestions, each tied to a figure from this turn, clearly labelled as
suggestions. Answer shape: summary → key numbers → why → suggestions →
"How calculated".

### A real accuracy bug this uncovered, fixed in the data layer

"Which customers did we lose?" has **three** plausible SQL spellings and
they give three different answers on this data:

| Query form | Customers reported lost |
|---|---|
| `NOT IN (SELECT canonical_customer_id …)` | **0** |
| `NOT EXISTS` on `canonical_customer_id` | **132** |
| `NOT EXISTS` on `customer_name` | **96** ← correct |

**557 of 1,678 sales vouchers (33%) carry a NULL `canonical_customer_id`.**
`NOT IN` against a column holding any NULL returns no rows at all,
silently — the query looks like it ran and "proves" nobody was lost. The
id-based `NOT EXISTS` over-reports by 36 live customers: HINDALCO
INDUSTRIES LTD. (all 30 of its vouchers NULL-id) was reported as lost
despite ₹51.2 lakh of sales in the later period.

This is now documented at its single source (`ask_views.py` → regenerated
into the data dictionary and the system prompt), restated in the analysis
method, and **pinned by an eval case that catches both traps** (verified
by mutation — see Part 4).

---

## Part 3 — Charts in chat

`render_chart` returns a spec (type bar/line/pie, title, labels, values,
unit, source) built only from query results. Three independent gates, the
same structure `ui_action` already uses:

1. `agent_core/llm/charts.py` — closed type/unit sets, point caps (24,
   or 8 for a pie), finite numeric values, label/value length match, pie
   geometry rules, unknown keys dropped.
2. `client.py` re-validates before attaching, and **pops the spec before
   the tool result is sent back** so Claude cannot re-read its own figures.
3. `lib/charts/chart-spec.ts` re-validates in the browser before anything
   reaches recharts.

**No arithmetic happens anywhere in that path** — a value in is the value
out, to the paisa. That is the whole safety argument for letting the model
compose a chart: it is a *restatement* of figures the answer text also
states, never the source of one.

**Masking:** the spec Claude writes carries `CUST_xxx` tokens; labels are
unmasked at the same one-way boundary the answer text crosses. Claude
never sees a real name; the user never sees a token.

**Design:** single-series bar/line use the app's own `--accent` token, so
a chat chart looks like every other chart in the app. The pie — the only
multi-series form — uses a new validated 8-hue palette rather than the
app's existing `CHART_CATEGORICAL`, which **fails a colourblind-safety
check outright** (worst adjacent pair ΔE 3.6 under deuteranopia; normal-
vision floor 12.6, i.e. two slices even a full-colour reader cannot
separate). The new set passes every check in both light and dark mode and
is scoped to the chat pie only, so nothing already on screen changes.
Rankings with long customer names lay out horizontally; a chart whose
values cross zero gets an explicit zero line and mirrored bar corners.

---

## Part 4 — Tests and eval

| Suite | Result |
|---|---|
| **Golden eval** | **125/125** (110 original + 15 new analysis) — en 79, hi 14, hinglish 32 |
| Python, PermaBot + voice + masking + LLM suites | 349 passed, 1 skipped |
| `tests/test_permabot_analyst_mode.py` (new) | 88 tests |
| Vitest (new): voice routing, charts, voice full answer | 94 tests |
| Playwright (new), desktop + mobile | 4 passed |

**The 15 analysis eval cases** pin one *step* of the method each, not one
figure: the like-for-like comparison (both halves), the month trend, the
customer cohorts (lost / new / retained), best products this quarter, the
product-group mix on both sides of the change, collection risk (total, by
customer, by bucket), the collections trend, and OMEGA/MAGNA stock-outs.
They required two new eval DSL clauses, `absent_in` / `present_in`, which
recompute the cohort set-difference in pandas over the raw tables.

**These checks were mutation-tested rather than assumed:**

```
PASS  correct (name-based NOT EXISTS)
FAIL  TRAP A: NOT IN with NULLs        → SQL returned 0 rows, independent computation returned 5
FAIL  TRAP B: NOT EXISTS on canonical_customer_id → row 1 key mismatch
```

### Live verification (real Claude, real data, no stubs)

Run against the real analytics store via `ask_business_question()`:

| Question | Lang | Status | Tools | Time | Chart |
|---|---|---|---|---|---|
| Why did sales drop vs last year, and how can we increase it? | en | ok | 13 | 96.4s | — |
| पिछले साल के मुकाबले… कौन से customers छूट गए? | hi (voice) | ok | 11 | 77.3s | bar, 8 pts |
| Is saal month-wise sales ka trend kaisa raha hai? | hinglish (voice) | ok | 3 | 26.7s | line, 9 pts |
| What were our total sales in FY 2025-26? *(lookup control)* | en | ok | 1 | 5.8s | — |

The English turn used **13 tool calls** — above the old budget of 12,
confirming the widening was necessary rather than theoretical. The lookup
control stayed on the fast path (1 tool, 5.8s, analysis mode off).

Spoken halves were 430 and 882 characters, contained **no table pipes and
no markdown**, and used Indian number words ("छाछठ लाख रुपये", "एक करोड़
छियालीस लाख"), closing with "पूरी detail screen पर है".

### Three example Q&A

**1. "Why did sales drop compared to last year, and how can we increase
it?" (English, text)** — PermaBot **rejected the false premise first**, as
the method requires:

> Sales did not drop this year — on a like-for-like basis, sales are up 8.3%.
> The current fiscal year is still incomplete (data to 9-Dec-2026);
> comparing it to a full prior year would make any business look like it fell.

| Period | Sales | Vouchers |
|---|---|---|
| 1-Apr-2026 → 9-Dec-2026 | ₹8,63,91,585 | 436 |
| 1-Apr-2025 → 9-Dec-2025 | ₹7,97,81,222 | 440 |
| **Change** | **+₹66,10,363 (+8.3%)** | −4 |

It then broke the change down by customer (biggest faller: Bharat
Petroleum Mumbai, −₹1,46,51,737), checked outstanding and inventory as
related signals, and gave suggestions tied to real figures.
*Screenshot: `reference/screenshots/permabot_analyst/text-analysis-desktop.png`*

**2. "why did sales drop compared to last year" (spoken transcript)** —
before the fix this navigated to /sales and said "Opening Sales…". It now
answers in the dock, with the full table, and stays on /dashboard.
*Screenshots: `voice-analysis-desktop.png`, `voice-analysis-mobile.png`*

**3. "Is saal month-wise sales ka trend kaisa raha hai?" (Hinglish,
voice)** — line chart, 9 months, figures passed through unchanged from
`v_sales_vouchers` (₹1,21,29,155 / ₹1,66,59,871 / … / ₹12,56,125), with a
short Devanagari spoken summary.

---

## What this does and does not prove

- The **backend** was verified live end to end: real Claude, real guarded
  SQL, real masking, real charts, three languages.
- The **Playwright specs** drive the real built Next.js app and the real
  recharts rendering, but stub two HTTP responses — `/api/auth/refresh`
  (no credential available; CLAUDE.md forbids printing a plaintext test
  password) and the chat endpoints (determinism, no per-run Claude cost).
  The stubbed answer and chart are the *real* ones captured from the live
  run above. **They do not exercise the browser → Express → FastAPI
  transport.** Express passes the response body through unfiltered
  (verified by reading `server/src/routes/aiChat.routes.ts`), so no server
  rebuild was needed for `charts` to reach the browser.
- The eval tests whether the right query returns the right number. It does
  **not** test whether the model picks the right query — that is what the
  live runs above are for.

## Known pre-existing failures, untouched

- `tests/voice-transcript-suggestions.test.tsx` — `/sales/i` matches two
  desk1 suggestions. Fails identically with these changes stashed.
- A handful of invoice/quotation/tender vitest specs fail only in the
  full-suite run and pass in isolation; the failing set shifts between
  runs. Timing flakiness, unrelated.
- Two stale assertions in `tests/test_phase42_claude_reasoning_layer.py`
  (a `max_tool_calls == 6` from before the 2026-12-06 raise, and the old
  generic "temporarily unavailable" wording) **were fixed** — they were
  pre-existing failures, confirmed by stashing.
