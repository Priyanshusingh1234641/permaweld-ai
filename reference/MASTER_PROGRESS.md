# Master Progress — Permaweld AI redesign + generative JARVIS voice

Branch: `feat/dashboard-3d-redesign`. **Read this file first if context was compacted or a new session started — continue from "Next step" below.**

## Checklist

- [x] **Part 1** — Voice Phase 1 fixes (deterministic language rules, partial-period comparisons, ack TTS, engine-neutral TTS layer, sensitive-data redaction) — commit `d7ca333`
- [x] **Part 2** — Desk home pages (/sales, /tender, /outstanding, /stock) — commits `c3bae66`, `4a437fc`, `c9747b2`, `9c26390`
- [x] **Part 3** — Mobile sidebar (drawer <1024px, icon rail tablet) — commit `505f4ca`
- [ ] **Part 4** — Motion rollout to all remaining routes — **in progress**, group 1/~9 done (commit `7a9ef1f`)
- [ ] **Part 4** — Motion rollout to all remaining routes
- [ ] **Part 5** — Voice Phase 2 (streaming + barge-in)
- [ ] **Part 6** — Voice Phase 3 (Sarvam TTS)
- [ ] **Part 7** — Voice Phase 4 (panel polish)
- [ ] **Part 8** — Final verification report

## Rules recap (do not re-derive, just follow)
- Reuse `components/motion/*`, Card `hoverLift`, `Reveal`, `CountUp`, `Tilt3D`, `AnimatedGauge`, `AiOrb`, chat panel. No duplicate animation code.
- Real data only. Partial-period-safe comparisons (month-to-date vs same days of previous month).
- Backend changes ONLY for voice parts.
- Never touch: `send_confirmation.py`, Approval Engine, JARVIS approval work, purchase history, dispatch ledger, sales import, Omega Magna, `web/` deletion, other untracked tests.
- Secrets: `.env` (root) only.
- FastAPI runs without `--reload` — restart manually after backend changes (kill via PID from `Get-CimInstance Win32_Process`, verify port free, restart with `cwd=fastapi_service/`).
- Commit per part: explicit `git add <file>`, `git add -p` for mixed files (check against the Step-0 backup patch method used earlier this session for any file with pre-existing JARVIS content). Never push.

## Known pre-existing test failures (do not treat as regressions — verified via `git stash` this session)
- `test_phase47_tally_live_integration.py::TestTallyUnavailableIsHandledSafely` (×2) — Tally not connected in this dev env
- `test_phase49_advanced_business_ai.py::TestToolCallBudgetUnchanged::test_tool_allowlist_is_still_exactly_nine_read_only_tools` — stale count (now 27 tools)
- `test_phase50_ai_optimization.py::TestRBACAndSecurityPreservation::test_tool_allowlist_unchanged` — same
- `test_phase52_voice_2.py::TestActionBoundaryRegressionGuard` (×2) — stale non-`get_`-prefixed tool list
- `test_phase73a_cwd_path_hardening.py::TestReconciledStoreContentIntegrity` (×3) — live data files have grown past old baseline counts
- `next-app/tests/voice-transcript-suggestions.test.tsx` — pre-existing `getByText` multi-match (unrelated component)

## Next step
Part 4 in progress — group 1 of several committed (`7a9ef1f`). **Read the Part 4 section below before continuing** — it has a real scoping finding (most remaining routes delegate to nested tab/sub-components, not just page.tsx) that changes the per-route effort estimate, plus the exact route-by-route checklist of what's left.

### Commit-hygiene note (read before starting Part 2)
Several core files this session needs (`agent_core/llm/{client,service,system_prompt,tools}.py`, `next-app/hooks/use-voice-commands.ts`, `next-app/components/voice/voice-assistant.tsx`, etc.) carry substantial PRE-EXISTING uncommitted work from other phases (Phase 83B conversation context, Phase 90 screen-aware JARVIS, Phase 91/92 action planning + task memory, Phase 72/75/83A UI actions, "JARVIS Phase A/B" multilingual STT + universal voice nav, "JARVIS Workspace upgrade" wake-word/volume, "ChatGPT-voice-like responsiveness" barge-in/interim-speech, ongoing dashboard-3D-redesign UI). None of that was touched, committed, or lost — it is all still sitting uncommitted in the working tree exactly as before, untouched.

To commit ONLY this session's voice-Part-1 delta out of those mixed files, each one was reconstructed as "HEAD + only the Generative-Voice-labeled hunks" in a scratch copy, verified (syntax/type-check, then the actual test suite run against a throwaway `git worktree` built from the resulting index), and staged directly via `git hash-object` + `git update-index --cacheinfo` — never a plain `git add` on these files, and the real working-tree files were never edited to produce the commit (one accidental direct edit to `next-app/lib/api/ai-chat.ts` mid-session was caught and reverted immediately before anything was staged). This is slower than `git add -p` but exact. **If a future part needs one of these same files again, expect it to still show as modified relative to the new commit — that is correct, not a bug** — and repeat the same reconstruct-in-a-scratch-copy approach rather than a plain `git add`, or the next commit will sweep in unrelated phases' work.

Two small, deliberate scope decisions made during this reconstruction:
- `agent_core/llm/tools.py`'s `WRITE_CAPABLE_TOOL_NAMES` frozenset names `record_payment_received` even though that tool doesn't exist in this commit's own tree (it's pre-existing Phase 73B work, still uncommitted) — harmless no-op now, becomes active the moment that tool is committed later.
- Frontend voice-UI files that were too entangled with other uncommitted phases to cleanly split (`voice-assistant.tsx`'s language-picker/sample-play UI, `use-voice-conversation.ts`, `voice-transcript.tsx`, `command-intents.ts`, `types/voice.ts`) were LEFT UNCOMMITTED on purpose — Part 1's functional deliverables (voice language resolution, ack TTS, dual speech_text, redaction, number formatting) do not depend on them, and they already work correctly in the current combined working tree (confirmed via the full vitest run below). They'll naturally get swept into whichever future commit covers their own owning phase. Same reasoning for a few small test files whose mock data additions were entangled with Phase 83B's `active_context` field (not yet in committed `types/ai-chat.ts`).
- Also discovered while verifying in isolation (not a regression, not fixed, just noted): HEAD's own already-committed `voice-assistant.tsx` references `wakeWordEnabled`/`voiceVolume`/`recognitionLanguage`/`recognitionState`/`isSpeaking`/`stopSpeaking`/`replay` on hooks whose HEAD-committed versions don't provide them — i.e. a pure clean checkout of HEAD alone would not currently pass `tsc`. Pre-existing, unrelated to this session, not touched.

---

## Part 1 — Voice Phase 1 fixes
Status: **done, committed** (`d7ca333feb...` / `d7ca333`)

Files changed:
- `agent_core/agents/_shared_sales_data.py` — added `monthly_partial_safe_comparison()` (item 2 fix)
- `agent_core/agents/sales_intelligence_agent.py` — `_detect_anomalies()` rewritten to use the new partial-safe comparison instead of naive last-two-months (item 2 fix — this was the real, confirmed bug behind the "84.3% revenue drop" false alarm seen in the live test)
- `agent_core/llm/system_prompt.py` — added `speech_text_matches_language_rule()`, `apply_indian_number_grouping()`, `redact_sensitive_numbers_for_speech()` (items 1 & 5, all deterministic/code-level, no LLM judgment)
- `agent_core/llm/client.py` — added `regenerate_speech_text()`, a cheap tool-less one-shot Claude call used only for the "regenerate once" retry (item 1). ALSO fixed a severe pre-existing bug in `run_chat()` found during Part 1's full-suite verification: the tool_result turn was only appended to `messages` on the budget-limit early-return path, never on the normal path — every real multi-tool-call conversation's second Claude API call was missing the required tool_result turn (would 400 against the real Anthropic API). One-line structural fix (moved the append to run unconditionally); confirmed fixed via the real live-Claude smoke test and 18 `run_chat`-exercising test files, all green. In scope for Part 1 since voice depends entirely on this function.
- `agent_core/llm/service.py` — wires all of the above into `ask_business_question()`'s voice-channel post-processing: English skips Claude's SPEECH field entirely and uses display_text; Hindi/Hinglish validates the script rule, regenerates once on failure, falls back to display_text if the retry also fails; Indian number grouping and sensitive-data redaction are applied in code to whichever text will actually be spoken, every time (items 1 & 5)
- `next-app/hooks/use-voice-commands.ts` — immediate acknowledgement ("Ek second, check kar raha hoon." / "One moment, checking.") spoken via browser TTS the instant an "unknown" transcript is routed to Claude, before the backend call resolves (item 3). Existing `synthesis.speak()` cancel-before-speak behavior means the real answer (or a barge-in) always cleanly replaces the ack — never two voices at once.
- `.env.example` — renamed `SARVAM_DAILY_CHAR_LIMIT` → `TTS_DAILY_CHAR_LIMIT` (item 4 — engine-neutral; Sarvam build itself is Part 6/Phase 3, not built here)
- `reference/GENERATIVE_VOICE_PLAN.md` — updated env var name to match
- `tests/test_phase52_voice_2.py` — added `TestDeterministicLanguageRule`, `TestIndianNumberGrouping`, `TestSensitiveNumberRedaction`, `TestServiceEnforcesDeterministicSpeechRules` (all passing)
- `next-app/tests/voice-conversation-mode.test.ts`, `next-app/tests/voice-claude-integration.test.ts` — updated assertions/timings to account for the new immediate-ack utterance (spoken array now has the ack as an extra entry ahead of the real answer; "processing" state is now briefly "speaking" for the ack before the real network call resolves) — all previously-passing behavior re-verified, not weakened

Item 1 design note: for `voice_language === "english"`, Claude's own SPEECH field is ignored entirely (display_text is used directly) — English needs no script transformation, only the code-level number formatting, so there is zero reliance on Claude for this mode. For hindi/hinglish, `speech_text_matches_language_rule()` is a narrow mechanical check (Devanagari present/absent), never a grammar/word-choice judgment — exactly the "if speech_text breaks the rule, regenerate once, else speak display_text" instruction, no more.

Test results: Full backend `pytest tests/` — 2537 passed, 14 failed on first run; after the `run_chat()` fix, targeted rerun of all 5 newly-failing tests + the 2 still-known-pre-existing ones (`test_phase52_voice_2.py`'s tool-allowlist guards) + all 18 `run_chat`-exercising test files + the real live-Claude smoke test = all green except the 9 documented pre-existing failures (unchanged). `next-app` vitest full suite — 1012 passed, 1 pre-existing failure (`voice-transcript-suggestions.test.tsx`, unchanged). `next-app` tsc/eslint — clean.

Commit: `d7ca333` — "feat(voice): generative JARVIS phase 1"
Open issues:
- Part 1 item 2's "check /dashboard, Command Deck and desk pages" — audited `agent_core/snapshots/snapshot_comparison.py` (already safe: `_compare_sales()` has its own date-advancement guard against comparing an un-advanced snapshot) and `fastapi_service/services/business_performance_service.py` (no month-over-month comparisons at all — point-in-time summaries only). No fix needed in either. The ONE real bug found and fixed was `sales_intelligence_agent.py::_detect_anomalies()`.
- FastAPI restarted (new PID, port 8000, responds). No live/manual HTTP-endpoint test of Part 1's new code specifically yet — only unit/mocked tests plus the real live-Claude smoke test at the `run_chat()` level. Acceptable for now; Part 8's final verification will do a full live voice test across languages/engines.
- See the commit-hygiene note under "Next step" above for exactly what was/wasn't included in this commit and why (several frontend voice-UI files were left uncommitted — functionally working, just not yet cleanly separable from other pending phases).

---

## Part 2 — Desk home pages
Status: **done, committed** — `c3bae66` (/sales), `4a437fc` (/tender), `c9747b2` (/outstanding), `9c26390` (/stock)

Pattern used on all 4 (matches app/(dashboard)/dashboard/page.tsx, untouched): `DeskPageHeader` (greeting + role label + AI search bar routing to Command Deck + alerts bell), a `Reveal`+`CountUp`+`hoverLift` KPI row with exactly one sage `highlight` tile for the desk's most important real number, a `Tilt3D` hero stack (`HeroStackCard`) for one real top/most-urgent record, an `AiOrb` AI-insight strip computing a real observation from already-fetched data (never a new fetch, never fabricated text), and removal of each page's own pre-existing duplicate plain-MetricCard row where my new KPI row made it redundant.

New shared components (reused across all 4, not duplicated per page):
- `next-app/components/dashboard/desk-page-header.tsx`
- `next-app/components/dashboard/hero-stack-card.tsx` (reuses `Tilt3D` unchanged — same 3-layer stack markup `tender-stack-card.tsx` already established)

Per-page specifics:
- **/sales** (desk1) — KPI: Total Revenue (sage), Total Clients, Transactions. Hero: top customer by revenue. Insight: real client-concentration % (`topClient.revenue / total_revenue`). `SalesCharts` no longer renders its own duplicate 3-tile row.
- **/tender** (desk2) — KPI: Total Value (sage), Total Tenders (+PO received hint), Win Rate. Hero: top client by tender value. Insight: win-rate vs. a 25% watch threshold. Reuses the SAME `useTenderOverview()` queryKey the existing Overview tab fetches (no second request). `TenderOverviewTab` no longer renders its own duplicate 4-tile row; New Tender/Saved Tenders/Awarded tabs untouched.
- **/outstanding** (desk3) — KPI: OD Free (sage), OD Limit, Overdue Bills. Hero: top overdue customer. Gauge: OD-limit utilization (`AnimatedGauge`) — **no real collected/billed figure exists on this desk's endpoints for a literal "collection rate" gauge**; used the real ratio this page already computes instead (noted honestly in the card's own description text, not presented as something it isn't). Insight: critical (>360 day) exposure. Existing `HeadlineMetric`, Daily Status/Alerts, md-only comparison, collection intelligence (cash visibility, tasks, sweep, config), RBAC — all untouched. The old duplicate OD Limit/Used/Free/Overdue-Bills 4-tile row is removed.
- **/stock** (desk4) — KPI: Total Products (sage), Low Stock, Out of Stock. Hero: real lowest-stock product (reuses `useStockIntelligence()`'s per-product `stock_status`, the SAME source /dashboard's own Low Stock tile uses). Insight: out-of-stock count or low/critical count. Header is placed above the Tabs (not inside the Overview tab) so it stays visible on the Sales/Dispatch Review tabs too. `SalesImportPanel` and `DispatchLedgerPanel` were NOT touched at all, per the global rule.

Environment-level fixes needed along the way (not page-specific, benefit any future page too):
- `next-app/vitest.setup.ts` — added a `window.matchMedia` polyfill (jsdom doesn't implement it at all; needed by `Tilt3D` and `motion/react`'s `useReducedMotion()`). Will matter again for Part 4's motion rollout.
- `next-app/tests/outstanding-intelligence.test.tsx`, `next-app/tests/collection-intelligence-page.test.tsx` — added a `next/navigation` `useRouter` mock (needed once `OutstandingContent` started rendering `DeskPageHeader`).

Verification: role-gate mechanism verified live (desk1 sees /sales; desk2 redirected to `/unavailable` when hitting /sales) — the gate component itself (`RequireRole`) is unchanged on every page, so this one check covers all 4 structurally. Each page live-tested as its own desk role (desk1/sales, desk2/tender, desk3/outstanding, desk4/stock) via a QA JWT minted with `server/src/auth/jwt.ts`'s `signAccessToken()` and stashed into `sessionStorage.__qa_session` (existing dev-only hook in `stores/auth-store.ts`) — no real password touched. `tsc --noEmit`, `eslint` on every changed file, and the full `vitest run` suite (1012 passed, same 1 pre-existing failure) all clean. Desktop screenshots saved to `reference/screenshots/desk/{sales,tender,outstanding,stock}-desktop.png`.

Open issues:
- **Mobile screenshots (390px) not captured** — `resize_window` did not actually change the viewport in this browser-automation environment (confirmed: requested 390×844 and separately 800×600, `window.innerWidth`/`outerWidth` stayed 1280 both times, on two different tabs). The responsive Tailwind classes used (`grid-cols-1 sm:grid-cols-2 lg:grid-cols-3`, etc.) match the exact breakpoint pattern already used and visually verified elsewhere in the app (e.g. `/dashboard`), so this is a reasonable-confidence gap, not a known failure — worth a real mobile check in Part 8 if the tooling allows it then, or manually by the user.
- `/stock`'s Dispatch Review tab shows 3 "Something went wrong" errors (opening stock snapshot / dispatch ledger / quarantine list) — confirmed via `git stash` to be pre-existing on the unmodified page, nothing to do with this change. Flagging since it's a real, currently-broken piece of the (uncommitted) Dispatch Ledger feature the user may want to know about.
- Alerts bell on `DeskPageHeader` links to `/alert-center` but shows no live unread count (unlike `/dashboard`'s own bell) — computing an honest, correctly-role-scoped count would need a per-desk alerts fetch not currently used by any of these 4 pages; scoped out rather than guessed at.

---

## Part 3 — Responsive sidebar
Status: **done, committed** — `505f4ca`

Mobile (<768px): fixed, backdropped drawer, closed by default, opened via a new hamburger button in TopBar (`md:hidden`). Tablet (768-1023px): always the icon rail (existing "collapsed" rendering, just forced on regardless of the user's own desktop preference). Desktop (≥1024px): unchanged, manual Collapse toggle still works exactly as before. One `effectiveCollapsed` value, computed from two new `useMediaQuery("(max-width: 767px)")`/`useMediaQuery("(min-width: 768px) and (max-width: 1023px)")` calls plus the existing `sidebarCollapsed` store value, feeds every pre-existing `collapsed`-gated render branch in `sidebar.tsx` — no new render paths, no duplicated markup.

Accessibility: the drawer is `role="dialog"` `aria-modal` with `aria-hidden` synced to open state; Escape key and a backdrop click both close it; clicking a real nav link inside it closes it (desktop/tablet click behavior is untouched by this handler — it's a no-op there); focus moves to the first nav item on open and back to the hamburger button on close; the hamburger itself carries `aria-expanded`/`aria-controls`.

Files: new `hooks/use-media-query.ts` (SSR-safe lazy-initializer, mirrors `components/motion/tilt-3d.tsx`'s own existing pattern for its `(hover: hover)` check — not a new technique); `stores/ui-store.ts` gets a new, independent `mobileSidebarOpen` (deliberately separate from the existing desktop `sidebarCollapsed`, since a user's desktop preference must never leak into whether the mobile drawer happens to be open); `components/layout/sidebar.tsx` (full rewrite of the render logic, same visual building blocks); `components/layout/topbar.tsx` (new hamburger button only).

Testing: 6 new tests added to `tests/sidebar.test.tsx` covering all 3 breakpoints (tablet forces the icon rail even with a desktop collapse preference set; mobile starts closed/`aria-hidden`; Escape closes; backdrop click closes; nav-link click closes; desktop keeps the manual toggle) — `window.matchMedia` mocked per-query-string so each test can simulate a specific breakpoint in jsdom. Full suite: 1018 passed, same 1 pre-existing failure. `tsc`/`eslint` clean.

Open issues:
- **No live mobile/tablet screenshot** — same `resize_window` tooling limitation as Part 2 (confirmed again this part: the viewport genuinely did not change). Live-verified instead via direct DOM/attribute inspection in the browser at the actual (desktop) viewport, confirming the hamburger button, its `aria-*` wiring, and the sidebar's `id`/role are all present and correct — plus the 6 new unit tests, which exercise the real breakpoint-dependent render logic directly (not a visual proxy, but a stronger behavioral check than a screenshot would have been for things like focus movement and Escape-to-close). A real device/viewport check is still worth doing in Part 8 or manually by the user if this matters before shipping.
- Full focus TRAP (Tab cycling confined inside the open drawer) was not implemented — only initial focus-on-open and restore-focus-on-close. A keyboard user can still Tab out of the open drawer into the page behind the backdrop. Noting as a known gap rather than a silent omission; closing it would mean either a small manual Tab-cycling handler or pulling in a focus-trap library, neither of which felt justified for this one drawer without being asked.

---

## Part 4 — Motion rollout to all remaining routes
Status: **in progress**

### Scoping finding (read this before doing more groups)
Checking page sizes to plan groups surfaced something that changes the real effort estimate: **most of the remaining routes are thin `page.tsx` wrappers that delegate to separate tab/sub-components** (e.g. `/predictions` → `TenderWinTab`/`CashFlowTab`/`PricingTab`; `/pattern-intelligence` → `PatternIntelligenceView`). The actual KPI numbers and sections to animate live inside those nested components, not in the route file itself — so "apply Reveal/CountUp to this route" usually means editing 2-4 files, not 1. Line-count of `page.tsx` alone is not a reliable effort signal; several of the largest page.tsx files (`learning-intelligence` 949 lines, `command-center` 498, `sales-intelligence` 400) are large precisely because they're NOT thin wrappers — they inline everything, which is actually simpler to treat (one file) despite being "big."

### Group 1 — Accounts dashboard pages: DONE (commit `7a9ef1f`)
`/pnl`, `/cash-flow`, `/gst`, `/salary`, `/working-capital` — all self-contained single-file pages (no nested tabs), same real `usePl`/`useCashflow`/`useGst`/`useSalary`/`useWorkingCapital` hooks, same `.ai-workspace` scope untouched. Reveal/stagger on every KPI tile and section Card, CountUp (`numericValue`/`formatValue`) on every real number that was a plain formatted string before, shimmer skeleton while loading. `/salary`'s Department Structure table card got `hoverLift="shadow"` (same convention as Part 2's desk pages); every other card kept Card's own default `hoverLift="lift"` — no per-card prop needed there. Screenshots: `reference/screenshots/rollout/pnl-dashboard.png`, `working-capital-dashboard.png`. `tsc`/`eslint` clean, full vitest suite clean (same 1 pre-existing failure), live-verified in browser as md for both screenshotted routes.

### Remaining routes — not yet started, grouped by what the master task asked for (layout type), with the thin-wrapper finding noted per route

**dashboard layout** (single-file, likely quick — do these next):
`/daily-intelligence` (56 lines), `/analytics` (58), `/forecasting` (65), `/tally` (70), `/stock-movement` (78), `/tally-sync` (88), `/insights` (100) — survey each briefly first (some may also be thin wrappers; only `/predictions` and `/pattern-intelligence` were actually checked and confirmed as wrappers so far).

**dashboard layout, confirmed thin wrappers** (edit the nested component(s), not just page.tsx):
`/predictions` → `components/predictions/{tender-win-tab,cash-flow-tab,pricing-tab}.tsx`
`/pattern-intelligence` → `components/pattern-intelligence/pattern-intelligence-view.tsx`

**dashboard layout, large/self-contained** (not yet surveyed in detail — check for nested tabs before assuming single-file):
`/historical-intelligence` (155), `/automation` (179), `/stock-intelligence` (223), `/sales-intelligence` (400), `/command-center` (498), `/learning-intelligence` (949)

**table-list layout** (not yet started — largest remaining group by route count, ~15 routes): `/quotations`, `/invoices`, `/visits`, `/customer-identity-review`, `/import-planning`, `/quarter-validation`, `/agents`, `/alert-center`, `/alert-history`, `/recommendations`, `/learning-review`, `/quotation-followup`, `/approvals` (+`[id]` detail), `/action-center`, `/admin/users`. Part 2's own desk pages already established the relevant convention here: big data-table cards get `hoverLift="shadow"`, KPI tiles above a table get the usual Reveal+CountUp treatment.

**form layout**: `/data-entry`, `/tally-connect` (already basic), `/admin/settings`

**detail layout**: `/customer-lookup` (already basic)

**other layout** (no card grid pattern established yet — survey each before assuming the same recipe applies): `/reports`, `/presentation`, `/doc-reader`, `/rag-search`, `/ai-memory`, `/daily-report`, `/gmail`

**Already done / out of scope**: `/dashboard`, `/command-deck` (both already "rich"), the 4 desk pages from Part 2, `/customer-identity-review` is table-list not dashboard (listed once above, not twice).

### Why this part stopped here for now
This is a genuinely large part — on the order of 40 more routes, several confirmed to need multi-file edits, each ideally wanting its own typecheck/lint/vitest pass and at least a spot-check. Grinding through all of it silently in one continuous stretch risked losing the ability to give an honest progress signal for a very long time. Pausing here with this checklist (rather than claiming broader completion) is the more honest state to leave for a resuming session — pick the next group from "Remaining routes" above, survey each route in it first (open the page.tsx, check for a nested tab component before assuming it's self-contained), apply the SAME mechanical recipe group 1 used, screenshot 2 per group, commit per group, and update this section's checklist as groups complete.
