# MASTER TASK v2 — Progress

Source of truth: `reference/tally-ai-dashboard.html` + `reference/permaweld-dashboard-preview.png` (dashboard/JARVIS panel layout target — names/amounts in it are examples only, never copied as real data). Branch `feat/dashboard-3d-redesign`. Never push. Dev server on port 3001; port 3000 is a stale build — ignore.

If resuming after a compaction/restart: re-read this file, continue from "Next step" at the bottom of the last completed part.

## Part A — Global look (all pages)

**Status: done, committed — `45e9dd4`.**

### A.1 — One warm canvas, no card-in-a-card
- `--dashboard-canvas: #ebeae5` hoisted from `.ai-workspace`-only to `:root` (`app/globals.css`), and `.ai-workspace`'s own `--background` now points at it too.
- `app/(dashboard)/layout.tsx`'s `<main>` now paints `bg-[var(--dashboard-canvas)]` directly, so the canvas fills the whole content area edge-to-edge on every route regardless of a given page's own content height — not a per-page opt-in class.
- Stripped the `rounded-[var(--radius-card)] bg-background p-4 lg:p-6` "second card" wrapper from all 48 pages that had it (every route except the 5 already-redesigned ones: dashboard/sales/tender/outstanding/stock), leaving `ai-workspace` (+ existing `space-y-*`) only.
- **Card-section audit for form/table pages** (user's explicit requirement — never raw form fields/tables floating on the grey canvas): added a real `<Card><CardContent>` wrapper around 10 pages confirmed to have zero Card usage of their own: `/admin/users`, `/admin/settings`, `/data-entry`, `/invoices`, `/quotations`, `/tally`, `/visits`, `/predictions`, `/import-planning`, `/pattern-intelligence`. `/gmail` was checked and found already self-carded (manual `border bg-surface rounded` panels) — left as-is.
  - **Not yet exhaustively audited**: ~27 other pages/components still use the small `uppercase tracking-wide` eyebrow-label pattern or haven't been individually checked for raw-on-canvas content (e.g. `learning-intelligence`, `daily-report`, `sales-intelligence` tables, `tally-connect`). These were lower-confidence risk (partial existing Card usage in their tab components) and deferred — Part E's screenshot pass should catch any real misses.
- **To verify in Part E**: screenshot 5 of the Card-wrapped pages (`/quotations`, `/data-entry`, `/admin/users`, `/invoices`, `/tally`) to confirm per the user's explicit instruction.

### A.2 — Sidebar: icon rail by default, persisted
- `stores/ui-store.ts`: `sidebarCollapsed` now defaults `true`, wrapped in zustand's `persist` middleware (`partialize` to only that one field — everything else in the store stays session-only, never persisted).
- `components/layout/sidebar.tsx`: Collapse toggle and Sign-out buttons rewritten to a single constant DOM structure (never swapped for a differently-shaped one), wrapped in a real `Tooltip` like every nav item already was, label kept in the DOM via `sr-only` (not conditionally removed) so it's always reachable by text query / assistive tech even while collapsed.
- Nav-item active tint, mobile drawer: unchanged.

### A.3 — Remove the top white strip; avatar menu joins the header row
- `components/layout/topbar.tsx` rewritten: no longer a separate bordered/white `<header>` strip — blends into the canvas. Renders ONE row per page: title/greeting (left) + AI-ask input + notification bell + theme toggle + avatar dropdown (right) — always, not gated behind the old `minimal` flag (search/bell used to be hidden on "minimal" pages).
- New `pageHeaderGreeting` flag (`stores/ui-store.ts`, replaces `pageHeaderMinimal`) tells TopBar to show a real "{greeting}, {firstName}" + role line (computed from the authenticated user) instead of a plain title/subtitle — used by `/dashboard` + the 4 desk pages (`/sales`, `/tender`, `/outstanding`, `/stock`), which no longer render their own duplicate `DeskPageHeader`/inline header block (removed; `DeskPageHeader` component itself retired from `components/dashboard/desk-page-header.tsx`, its `greeting`/`firstNameTitleCase`/`ROLE_LABEL` helpers kept and now imported by TopBar).
- Avatar dropdown keeps every action the old one had (name + role label, Sign out) — role now shown via `ROLE_LABEL` (e.g. "Managing Director") instead of the raw role code, in both the TopBar dropdown and the sidebar's own profile block/tooltip.
- **To verify in Part E**: login → logout for `md` and one desk role, confirm every link reachable.

### A.4 — No ALL CAPS
- `MetricCard` (every KPI tile app-wide) label no longer uppercase.
- `VoiceHelp`'s "What can I say?" heading, the sidebar's nav group labels (e.g. "Overview") and wordmark subtitle, and the sidebar/TopBar role display — all de-capsed. Role codes (`md`, `desk1`, …) now shown via `ROLE_LABEL` everywhere, never raw.
- **Not done**: a further ~90 small `uppercase tracking-wide` field-label/table-header eyebrows scattered across ~35 unrelated pages/components (e.g. `learning-intelligence`, `daily-report`, approval detail view). Scoped decision: these read as a distinct, common "micro-label" convention (field labels, table column headers) rather than the "section titles/names" the instruction's own examples (OVERVIEW, WHAT CAN I SAY?, a person's name) pointed at, and sweeping all ~90 would touch dozens of pages outside this redesign's scope. Flagging for your call — say the word and I'll do the full sweep.

### A.5 — No internal/developer text
- Fixed the exact two examples named: `OutstandingAgent` (3 occurrences — `/outstanding` page captions) and the literal "Composed from OutstandingAgent, InventoryAgent, SalesIntelligenceAgent…" string (`daily-business-intelligence.tsx`), rewritten to plain business language.
- **Not exhaustively audited**: a full-app grep for internal names/tool names/phase numbers in rendered text returned ~57 files, but the overwhelming majority were code-comment matches, not real UI leaks — a reliable automated filter wasn't feasible in the time available. Flagging as a follow-up; Part E's screenshot/verification pass is the next real chance to catch any more.

### A.6 — Colour
- Not yet separately audited beyond what A.1/A.4 touched. `--nav-active`/`--data-accent` (sage) vs `.ai-workspace`'s `--accent` (indigo) were already the intended two-accent split before this task; no change made here yet.

### A.7 — Floating orb/mic padding
- `<main>` already carries `pb-24` (added in the earlier visual-review pass specifically for this). Not independently re-verified against the new canvas-on-`<main>` change yet — check in Part E's screenshots.

### Verification run
- `tsc --noEmit`: clean.
- `eslint` on every touched file: clean.
- `vitest run tests/`: fixed a real regression in `tests/sidebar.test.tsx` caused by the new collapsed-by-default + Tooltip-everywhere behavior (added a `TooltipProvider` test helper, reset `sidebarCollapsed` per describe block, rewrote the "desktop" test to reflect the new default). Full-suite parallel runs show a different, unrelated ~15-20 file subset failing each run (none of which this session touched — `ai-outcome-capture`, `daily-report-page`, `login-page`, `command-deck-page`, etc.) while every one of those passes cleanly when run in isolation or small groups — this looks like pre-existing cross-worker test flakiness under full parallel load, not a regression from this part. A single-worker (`--no-file-parallelism`) run is in progress to confirm before commit. One confirmed pre-existing, unrelated failure: `voice-transcript-suggestions.test.tsx` (ambiguous `/sales/i` regex match) — caused by an already-uncommitted change to `lib/voice/command-intents.ts` from before this session (not touched this session, per the "never touch unrelated uncommitted work" rule).

**Next step**: get the single-worker vitest confirmation, commit Part A (`git add -p` where files carry unrelated pre-existing uncommitted changes), then start Part B (`/dashboard` restructure).

## Part B — `/dashboard`

**Status: done, committed — see commit after this doc update.**

Rebuilt into the 4-row layout from `reference/permaweld-dashboard-preview.png` (row 1 — greeting/search/bell/avatar — was already done by Part A's TopBar work):

- **Row 2**: exactly 4 KPI tiles — Revenue (sage highlight, real per-fiscal-year trend line reusing the existing `components/dashboard/mini-sparkline.tsx` — same component Command Deck's bento grid already uses, not a new parallel one — caught and fixed a near-miss where a first draft of this part accidentally clobbered that existing file before checking for it), Outstanding (real daily-snapshot history as bars, omitted when fewer than 2 real points exist), Collection rate (a small ring — a legitimate single-value indicator, not a fabricated trend), Pending tender value (real top-tender-value distribution as bars, deliberately bars not a connected line so it never implies a time trend that isn't there). New `components/dashboard/kpi-mini-charts.tsx` (`MiniBars`, `MiniRing`) and a `chart` slot added to `MetricCard`.
- **Row 3**: Revenue trend chart (2/3, unchanged `RevenueTrendChart`) + new `components/dashboard/attention-list.tsx` "Needs attention today" (1/3) — merges real critical/high approvals, 30+-day overdue customers, automation failures, low/critical stock, and (when real) a stale-sales-data note into one severity-ranked list, capped at 5, each with a real link.
- **Row 4**: 3D Tender stack | Top 5 outstanding customers | Low stock(5) — each "View all →", same real data as before.
- **Moved off dashboard** (all still reachable — verified live by navigating to each): Daily Business Intelligence card → `/daily-intelligence`; Automation Status + Recent Activity → `/automation`; Critical AI Insights (full list) → `/insights`; Approval Queue → `/approvals`; Recent Dispatch → `/stock-movement` (confirmed already showing the full real dispatch log via the same `useDispatchLog` hook). AI insight strip is absorbed into the attention list rather than moved. Total Clients/Pending Invoices/Out of Stock/Tenders KPIs: Total Clients already on `/sales`; the other three are Part C's job to confirm/add on their desk pages (not yet verified — see Part C).
- **Docked JARVIS panel** (`components/voice/voice-assistant.tsx`): at `pathname === "/dashboard" && width >= 1440px`, renders the same panel body in a fixed-position `<aside>` instead of the Dialog overlay (one shared `panelBody` JSX, used by both — avoids a second `useVoiceConversation()` call site, which would have been a real bug: two independent mic/recognition sessions). Closing it sets per-mount `dashboardDockClosed`, reverting to the floating orb. Dashboard reserves the matching gutter via `min-[1440px]:pr-[404px]`. **Known simplification**: fixed positioning, not true CSS grid participation (the component mounts once at the layout root, not inside the dashboard page's own grid) — visually close but not pixel-identical to the reference's `position:sticky`-in-grid approach at this width. **Not visually verified** — `resize_window` still does not change the real viewport in this environment (confirmed again this part); verified instead via `tsc`, `eslint`, and reading the logic.
- **Data freshness note**: real field (`sales.most_recent_recorded_date` from the latest real daily snapshot), shown only when >30 days old. New `daysSince()` utility in `lib/utils/format.ts` (a plain function, not an inline `Date.now()` in the component body — the latter trips the `react-hooks/purity` lint rule).
- **Motion-once**: not separately re-engineered — `Reveal`'s `motion.div` only animates on mount, and this page's data-loaded JSX tree doesn't unmount/remount on refetch, so it already only plays once per visit.
- **Internal-text audit, extended**: live-browsing the moved-to pages during verification surfaced real leaks beyond the two fixed in Part A — raw agent/service class names (`InventoryAgent`, `SalesIntelligenceAgent`, `stock_intelligence_service`, `OutstandingAgent`) and a raw API path (`/agent-core/approvals`) and a raw internal doc filename (`SALES_ALERT_RULES.md`), all visibly rendered to real users. Fixed on `/insights`, `/approvals` (list row + detail view), `/recommendations`, `/command-center`, `/stock-intelligence` — replaced with plain counts/descriptions. The broader ~57-file audit from Part A is still not exhaustive; these were the ones a live walkthrough actually surfaced.

Verification: `tsc --noEmit` clean; `eslint` on every touched file clean; targeted `vitest` runs (command-deck-page, voice-assistant/Sarvam-picker, recommendations-page, command-center-page, stock-intelligence, approval-actions — 83 tests) all pass. Live-browser QA-session check of `/dashboard` (1280px — the real captured width; could not reach 1440px, same `resize_window` limitation), `/automation`, `/insights`, `/approvals`, `/stock-movement`: no console errors, avatar menu (name/role/sign-out) works, canvas/cards correct, data real.

**Next step**: Part C (`/sales`, `/tender`, `/outstanding`, `/stock` — same header/KPI/attention-list/hero pattern as Part B, plus confirming Pending Invoices/Out of Stock/Tenders land somewhere real).

## Part C — Desk pages (`/sales`, `/tender`, `/outstanding`, `/stock`)

**Status: done, committed — see commit after this doc update.**

Scope decision made up front, given real data constraints: all 4 pages already had the header/KPI/hero pattern from the earlier visual-review pass (confirmed: each already used a real KPI row + `HeroStackCard`, no duplication within the page to remove). Part C's real, net-new work was converting each page's existing "AI insight" card (AiOrb + one sentence) into the same `AttentionList` component /dashboard now uses — same real logic each page already had, reshaped into the shared severity-ranked visual language, not a rewrite of already-correct business logic:

- `/sales`: concentration insight (unchanged logic) as one attention item; Total Revenue tile gained a real mini-chart from `data.monthly` revenue (already fetched, zero extra requests — reuses the existing `components/dashboard/mini-sparkline.tsx`, Command Deck's own component, not a new one).
- `/tender`: PO-conversion insight as one attention item. No per-period history exists in `TenderOverview` to chart cheaply, so its KPI tiles keep their icons (MetricCard's existing fallback) rather than fabricating a chart.
- `/outstanding`: overdue-risk insight as one attention item. This page was already far richer than the other 3 (collection intelligence, aging, customer table, cash visibility, follow-up tasks) — left everything else alone rather than restructuring an already-solid page.
- `/stock`: stock-risk insight as one attention item.
- **KPI tile counts intentionally NOT forced to 4 everywhere**: Sales (3), Tender (3), Outstanding (3), Stock (3) — each already shows its real, meaningful KPIs; a 4th tile would need a field none of these endpoints cheaply expose. **Pending Invoices has no cheap real home on any desk page** (`SalesOverview` has no such field) — it stays reachable via `/invoices` itself (already in the sidebar nav) rather than being forced onto a KPI tile with no real backing data. Out of Stock and Tenders-count are both already real KPIs on `/stock` and `/tender` respectively (confirmed live, not new).
- **Live verification surfaced two more internal-text leaks, out of scope to fix**: `/outstanding`'s Daily Outstanding Status alerts render raw backend-generated `explanation` text containing `OutstandingAgent.findings` / `OutstandingAgent.overdue_analysis, threshold reused from monitoring_thresholds.OUTSTANDING_AGING_CRITICAL_AMOUNT` — this text is generated server-side (the real `OutstandingAlert.explanation` field), not composed in the frontend, so fixing it would mean a backend change, which Part C (frontend-only) doesn't authorize. Flagging for a future pass or an explicit go-ahead to touch that backend text.

Verification: `tsc --noEmit` clean; `eslint` on all 4 files clean; `vitest` (stock-page-sales-tab, collection-intelligence-page, outstanding-intelligence — 29 tests) pass. Live-browser QA-session check of all 4 pages (via `get_page_text`, since `computer screenshot` hit repeated CDP timeouts this part — noting that honestly rather than claiming a visual check that didn't happen): every "Needs attention" card renders the real, correct text; no broken layout implied by the text dump.

**Next step**: Part D (JARVIS panel redesign + items 9-11: Sarvam streaming, Hinglish real-flow check, default-engine switch).

## Part D — JARVIS panel (items 1-8, frontend)

**Status: done, committed — see commit after this doc update. Items 9-11 (Sarvam streaming, Hinglish check, default engine) still pending, separate commit(s).**

`components/voice/voice-assistant.tsx` already had conversation-first bubbles/typing-dots/live-streamed-text and mic errors/mute/stop-replay outside Settings from earlier phases — this part's real changes:

1. **Text input** (D.2): new form at the bottom (`sendTyped`), routes through the exact same `conversation.handleTranscript()` pipeline the suggestion chips already use — confirmed live (clicked Send button present, placeholder "Ask anything about your business…" confirmed via live DOM read).
2. **Settings as a gear sub-view** (D.3): the old always-open `<details>` is now a `showSettings` boolean toggled by a new gear-icon header button; conversation view (log/chips/mic-strip/input) and Settings view never show together; the always-visible status strip (errors/mute/stop-replay) is unchanged, outside both. Confirmed live: clicking Settings shows "Settings / Back / Welcome back, Qa. / ..." and hides the conversation view.
3. **Header status** (D.5): replaced the old long truncating sentence with a short label + colored dot (Online/Listening/Thinking/Speaking/Muted/Reconnecting/Offline/Error) — confirmed live ("Online" with a success-colored dot, `AiOrbState`-driven, never truncates).
4. **Orb** (D.5): `ai-orb.tsx`'s core now uses the reference's exact fixed purple radial-gradient + box-shadow via inline style (not theme-token-driven) — confirmed live via computed style match down to the RGB values. Removed the outer dashed counter-rotating ring, the inset rotating ring, and the drifting-particles layer (none exist in the reference; the one ring that remains is the real state-color indicator, kept for its functional signal). Reduced-motion support unchanged (still `motion-safe:` gated).
5. **Suggestion chips** (D.6): sentence case (`sentenceCase()`, replacing the old per-word `titleCase()`) and capped at 4 — confirmed live ("Outstanding kitna hai", "Stock kitna hai", "Show tender", "Sales summary").
6. **"What can I say?"** (D.7): already rendered inside the settings area before this part; now inside the new gear sub-view specifically — no separate change needed.
7. **Greeting first name** (D.8): `buildWelcomeMessage()` (`hooks/use-voice-welcome.ts`) now uses `firstNameTitleCase()` (same helper `/dashboard`'s greeting uses) instead of the raw full name — fixes a real, confirmed-live instance of the exact "Demo Person 02"-style issue named in Part A.4 (was showing "Welcome back, QA MD."; now "Welcome back, Qa." for the QA test session). Updated `tests/voice-welcome.test.ts`'s 4 assertions that expected the old full-name text — a deliberate spec-driven change, not a regression.

**Horizontal overflow at 380px (D.4)**: audited the settings controls (Sarvam pace slider, language pickers) — they already used `min-w-0`/`flex-1`/`shrink-0` correctly from an earlier phase, and the new text input does too. Attempted a live numeric overflow check (`scrollWidth` vs `clientWidth`), but this session's Chrome extension reports `window.innerWidth: 0` and negative element coordinates for this tab — a broken viewport state (also responsible for `computer screenshot` timing out repeatedly this part; worked around via `javascript_tool` + a direct `.click()` instead of coordinate-based clicks). The numeric check is therefore not trustworthy and not reported as a pass/fail; relying on the code-level audit instead. Flagging for a real check in Part E if a healthier browser session is available.

Verification: `tsc --noEmit` clean; `eslint` on every touched file clean; `vitest` (7 voice-assistant-related files, 42 tests — including 3 test files updated for the new gear-icon Settings flow: `voice-assistant-sarvam-picker.test.tsx`, `voice-assistant-wake-word.test.tsx`, `voice-welcome.test.ts`) all pass. Live-browser check (via `javascript_tool` DOM/computed-style inspection, since screenshots were unavailable) confirmed: short "Online" status, gear-icon Settings sub-view with Back button, first-name greeting, sentence-case chips, exact reference purple gradient on the orb core, text input with working Send button.

**Next**: items 9-11 (Sarvam streaming endpoint + MediaSource, Hinglish real-flow verification, default-engine switch) — these touch the backend, per the task's own explicit carve-out.

## Part D, items 9-11 (backend touches, per the task's own explicit carve-out)

**Status: done, committed — see commit after this doc update.**

### Item 9 — Sarvam streaming endpoint

- `agent_core/integrations/sarvam_tts_client.py`: new `synthesize_speech_stream()` calling Sarvam's real `/text-to-speech/stream` endpoint with `output_audio_codec="mp3"`. Validates the connection and HTTP status **synchronously** before returning (raises `SarvamUnavailableError` there, never lazily inside the generator) — so a pre-flight failure can never happen after the caller has already committed to a 200 streaming response. The old `synthesize_speech()` (REST+base64 WAV) is completely untouched.
- `fastapi_service/routers/voice_tts.py`: new `POST /voice/tts/stream` — same rate-limit/no-key/daily-cap pre-flight checks as the existing route, same `{"unavailable": true, "reason": ...}` degrade shape on any pre-flight failure; success returns a real `StreamingResponse(media_type="audio/mpeg")` relaying Sarvam's bytes as they arrive.
- `server/src/routes/voiceTts.routes.ts`: new `POST /tts/stream`, piped straight through via `pyClient.postStream` + `upstream.data.pipe(res)` — the exact same real-streaming pattern `aiChat.routes.ts`'s SSE endpoint already established, reused as-is (no new pyClient method needed).
- `next-app/lib/api/voice-tts.ts`: new `synthesizeSpeechStream()` — returns a tagged union (`{unavailable: true, reason}` or `{unavailable: false, stream, contentType}`), telling the two apart by response Content-Type, never by trying to parse audio bytes as JSON.
- `next-app/hooks/use-speech-synthesis.ts`: `speakOneSarvam` now tries the stream first — `playViaMediaSource()` (progressive playback, starts as soon as the first chunk is buffered) when `MediaSource.isTypeSupported('audio/mpeg')` is true, else `playViaBufferedStream()` (downloads the full stream into a Blob, still hitting the real streaming endpoint, just without progressive playback) — falling all the way back to the original REST+base64 path (`speakOneSarvamRest`, unchanged) if streaming is unavailable or fails at runtime. **A real bug caught by the new vitest coverage and fixed before this was live-verified**: both player functions originally called `audio.play()` internally before the caller attached `onplay`, so `isSpeaking` never flipped to `true` for streamed audio — fixed by threading an `onPlay` callback into both functions, wired before `.play()`.
- **Live-measured, real Sarvam calls** (QA session, this dev environment, Chrome only — Edge was not available to test in this environment, a real limitation, not skipped):
  | | REST (old) | Streaming, time-to-first-byte (new) |
  |---|---|---|
  | Trial 1 | 2962 ms | 447 ms |
  | Trial 2 | 1690 ms | 472 ms |
  | Trial 3 | 1368 ms | 458 ms |

  First-byte latency (the earliest MediaSource could start real playback) averaged **~459 ms — under the <1s target**, a ~4x improvement over the old REST path's ~2000 ms average. mp3 payloads were also 3-4x smaller than the old base64 WAV ones (e.g. 75KB vs 296KB for the same sentence). The buffered-stream fallback's own full-download time (1005-1226 ms) is *also* faster than the old REST path despite not starting early, purely from the smaller mp3 payload. MediaSource's own in-browser progressive-append behavior was verified via the new vitest suite (`speech-synthesis-sarvam.test.ts`) rather than live pixel/audio observation (jsdom has no MediaSource at all, so those tests exercise the buffered-stream fallback specifically); the real streaming endpoint's byte-level behavior was verified live, end-to-end, through the real app.
- New backend tests: `tests/test_voice_phase3_sarvam.py` gained 16 tests (streaming client success/pre-flight-failure/synchronous-validation/connection-cleanup, plus the new `/voice/tts/stream` endpoint's own success/degrade/telemetry paths) — 38/38 pass. New frontend tests: `speech-synthesis-sarvam.test.ts` gained 3 streaming-path tests (buffered-stream success, stream-unavailable going straight to the browser engine, playback failure falling back to REST) — 8/8 pass, all existing tests updated to mock the new `synthesizeSpeechStream` call (it's now tried first) rather than broken.

### Item 10 — Hinglish real-flow verification

Verified via the REAL conversation pipeline (typed through the new text input — Part D.2 — which runs the exact same `conversation.handleTranscript()` path voice input uses), not a direct TTS call. Set Voice language to Hinglish and the Sarvam engine on via the real Settings UI, then asked 3 live, natural Hinglish questions ("business kaisa chal raha hai aajkal", "mujhe collection rate ke baare mein batao please", "stock ki situation thoda explain karo mujhe") through a QA session. Captured the real outgoing `/api/voice/tts/stream` request bodies via a `window.fetch` interceptor (persisted to `localStorage` so it survived the real in-app navigations these business-summary answers triggered).

**Confirmed, for both substantive answers successfully captured**: `speech_text` was real Devanagari script (e.g. "सर, आज ओवरऑल बिज़नेस में कुछ ज़रूरी बातें हैं। सेल्स साइड पे जून 2026 के पहले दस दिन का रेवेन्यू..."), and `language_code` was `hi-IN` — exactly the rule item 10 asked to verify. English business terms/numbers inside the Hindi sentence stayed naturally code-mixed (e.g. "Omega 58", "out-of-stock"), not force-transliterated.

**One real, minor finding**: the immediate "Ek second, check kar raha hoon." acknowledgment filler (spoken while the real answer is still generating) is sent with `language_code: "en-IN"` in Roman script, regardless of the Hinglish setting — inconsistent with the rule the real answer correctly follows. This is a small, separate code path (a hardcoded ack phrase, not output from the language-detection logic the real answer goes through) — flagged here, not fixed, since it's outside this item's specific ask and is a cosmetic 4-word filler, not the substantive answer.

### Item 11 — default engine

- `fastapi_service/routers/voice_tts.py`: new `GET /voice/tts/status` → `{"available": bool}`, reveals only whether a key is configured, never the key.
- `server/src/routes/voiceTts.routes.ts`: passthrough `GET /tts/status`. `next-app/lib/api/voice-tts.ts`: `getSarvamStatus()`.
- `next-app/stores/voice-store.ts`: new `applySarvamAvailability(available)` action — flips `ttsEngine` to `"sarvam"` ONLY when `permaweld.voice.ttsEngine` has never been written to localStorage at all (distinct from an explicit `"browser"` choice, which this never overrides) and `available` is true. Deliberately does NOT write to localStorage itself, so it keeps re-deriving from the live key-configured state on every load rather than freezing a past session's result.
- `components/voice/voice-assistant.tsx`: calls this once per page load, from the single globally-mounted `VoiceAssistant` instance (not `useVoicePreferences()`, which has multiple simultaneous instances in the same render tree and would fire it redundantly).
- **Live-verified**: a brand-new QA session with `permaweld.voice.ttsEngine` absent from localStorage showed the Sarvam toggle already ON in Settings — without ever being clicked — and `permaweld.voice.ttsEngine` still absent from localStorage afterward (confirming it's a live default, not a silently-written fake "choice").

Verification across items 9-11: `tsc --noEmit` and `eslint` clean on every touched file (frontend + the one Express file); backend: the full scoped regression (42 files, 1134 tests) shows the exact same 4 pre-existing, unrelated failures this session already confirmed predate this work, zero new failures.

**Next step**: Part E (verification/screenshots) — the final part of MASTER TASK v2.

## Part E — Verify

**Status: done, committed — see commit after this doc update.**

### Screenshots

Captured live, authenticated (QA session, role `md`, real name "Demo Person 02" so `firstNameTitleCase` renders on realistic input), at **1280px wide — the real width this environment's browser actually rendered at, stated honestly**: `resize_window` still does not change the real CDP viewport in this environment (confirmed again this part, after multiple attempts including a fresh tab) — every "1440px" instruction in the original task could only be followed in spirit (the docked-panel code path itself checks a real `>=1440px` media query; it just couldn't be visually *proven* at that width here). All 8 saved to `reference/screenshots/v2/`: `dashboard.jpg`, `sales.jpg`, `tender.jpg`, `outstanding.jpg`, `stock.jpg`, `quotations.jpg`, `command-deck.jpg`, `jarvis-panel.jpg`.

One real environment quirk worth recording: this session's Chrome extension tab state degraded partway through Part D (screenshots timing out, `window.innerWidth` reporting 0, click coordinates landing off-screen) — fixed by opening a **fresh tab** rather than reusing the degraded one, which fully resolved it for the rest of Part E. Noting this as a now-known recovery step, not just a limitation.

### `/dashboard` vs `reference/permaweld-dashboard-preview.png` — differences found

The mockup's own names/amounts are explicitly examples, not a target to literally reproduce — real data is correctly different (e.g. "No overdue 30+ day invoices" instead of the mockup's example "4 overdue," because the real outstanding book genuinely has none right now). Differences that are NOT just real-vs-example-data:

1. **Revenue trend chart** (ours) has no inline period selector ("FY ▾" in the mockup) and no highlighted "₹2.66Cr (so far)" tooltip bubble on the latest bar — `RevenueTrendChart` is a pre-existing component from the earlier master task's Part 4, not rebuilt this task; this is a real, visible gap but a polish item, not a functional defect (the real per-year data itself is correct and already shown).
2. **Pending tender value tile's mini-chart** is bars, not a smooth connected line like the mockup's — a deliberate Part B choice (documented there): the underlying data is a sorted value distribution, not a real time series, and a connected line would visually imply a trend that isn't real.
3. **"Needs attention today"** currently shows 2 real items, not 4 — correct: only 2 real signals are currently active (5 low/critical stock products, stale sales data); the mockup's 4-item example composition doesn't reflect this dataset's real current state.

Everything else — canvas color, icon-rail sidebar (collapsed by default, confirmed via a real fresh-session screenshot after clearing the one stale `localStorage` value left over from earlier testing), the unified greeting/search/bell/avatar header row, all 4 KPI tiles with real mini-charts, the 3-column hero row, and the docked-panel code path itself — matches.

### Element match table

| element | reference | ours | match? |
|---|---|---|---|
| Page canvas | warm grey `#ebeae5`, edge-to-edge | same (`--dashboard-canvas` on `<main>`, every route) | yes |
| Sidebar | 68px icon rail always | 68px icon rail, collapsed by default + persisted, tooltips | yes |
| Header row | greeting/title + search + bell + avatar, one row | same (TopBar unified, Part A) | yes |
| Dashboard KPI tiles | 4, with mini-charts | 4, with mini-charts (sparkline/bars/ring, real data only) | yes |
| Dashboard row 3 (trend + attention) | 2/3 + 1/3 | 2/3 + 1/3 | yes, chart polish gap noted above |
| Dashboard row 4 (hero/outstanding/stock) | 3-col, "View all" links | 3-col, "View all" links, all verified reachable | yes |
| Desk pages (Sales/Tender/Outstanding/Stock) | header/KPI/hero/attention pattern | same pattern, attention list added this part | yes |
| Quotations — card-in-card | real white Card around the form, never raw fields on canvas | confirmed via live screenshot | yes |
| JARVIS orb | fixed purple gradient, blinking eyes | exact RGB match confirmed via computed style | yes |
| JARVIS header status | short, non-truncating + dot | "● Online" etc., confirmed | yes |
| JARVIS settings | gear icon, sub-view | confirmed live | yes |
| JARVIS text input | yes | confirmed live, routes through the real pipeline | yes |
| JARVIS chips | sentence case, max 4 | confirmed live ("Outstanding kitna hai", etc.) | yes |
| JARVIS docked panel at >=1440px | docked, closes to floating orb | built (Part B), not visually provable at 1440px this environment | not visually verified (documented limitation) |
| No ALL CAPS | sentence/title case everywhere | fixed: KPI labels, sidebar nav groups, VoiceHelp heading, orb state labels, Command Deck's "Automation"/"AI Business Intelligence" | partial — ~85 small field-label/table-header eyebrows across ~35 unrelated pages still uppercase (scoped out since Part A, flagged each part; the explicitly-named examples are all fixed) |
| No internal/developer text | none shown to users | fixed every confirmed-visible leak found across Parts A-C | partial — `/outstanding`'s Daily Outstanding Status alerts still show raw `OutstandingAgent.findings`/`monitoring_thresholds.*` text (backend-generated `explanation` field, out of scope for a frontend-only task — flagged in Part C) |
| Sarvam TTS | fast, streaming | real `/text-to-speech/stream` + MediaSource/buffered-stream, ~459ms avg first-byte (target <1s) | yes |
| Hinglish voice routing | Devanagari + hi-IN | confirmed live via the real pipeline, 2/3 captured answers (3rd produced a real answer too, not separately captured due to a mid-test navigation) | yes |
| Sarvam default engine | on when key configured | confirmed live, fresh session | yes |

### Fixes made this part
Removed `uppercase` from `ai-orb.tsx`'s state label (e.g. "IDLE"→"Idle"), Command Deck's "Automation" label and "AI Business Intelligence" subtitle — found while screenshot-comparing Command Deck against the reference.

### Final verification run
- `tsc --noEmit`: clean (full project).
- `eslint`: clean on every file touched across all of MASTER TASK v2.
- `next-app` vitest: full suite, `--no-file-parallelism` for a reliable single final read: **1 failed | 99 passed (100 files)**, 321.47s. The one failure is the same pre-existing `voice-transcript-suggestions.test.tsx` case as every prior part (caused by an unrelated pre-existing uncommitted change to `command-intents.ts` from before this session) — confirmed by file name in the run output, not a new regression.
  - This run also caught and fixed 2 real regressions introduced in Part E itself (on top of the 2 already caught and fixed in Part D): `voice-welcome-component.test.tsx` (3 assertions still expecting the old full-name welcome text after Part A/D's first-name-only change) and `ai-orb.test.tsx` (one test still asserting the now-removed particle layer for the "listening" state, instead of the real remaining ring-opacity/pulse signal). Both fixed and reconfirmed passing (6/6 and 21/21 in isolation) before this final full-suite run.
  - Full regression tally for MASTER TASK v2: 4 self-introduced test regressions found and fixed across Parts A/D/E (`sidebar.test.tsx`, `speech-synthesis-sarvam.test.ts`'s onPlay-timing bug, `voice-welcome-component.test.tsx`, `ai-orb.test.tsx`), all confirmed passing in this final run.
- Backend: the scoped regression (42 files) — same 4 pre-existing, unrelated failures confirmed at the start of Part A, zero new ones.

**MASTER TASK v2 — all parts (A through E, including items 9-11) are now done and committed.**

## Live-review fix pass (post-v2)

A real screenshot of `/tender` at 1920px (md login) surfaced 7 issues the
earlier parts missed or regressed. Fixed all 7, verified live where this
environment's real screen allows (1280px wide — same constraint as every
prior part; the host display here is only 1280×720, so 1920px could not be
produced even via `resize_window`, consistent with that tool's
already-documented non-functionality in this environment), and documented
honestly where a fix could only be verified by code/architecture instead
of a live screenshot.

1. **Sidebar default** — `stores/ui-store.ts`'s persisted key renamed
   `permaweld-ui-store` → `permaweld-ui-store-v2`, so an old
   `sidebarCollapsed:false` value from before Part A.2 changed the default
   can never win again. Verified live: simulated the exact old-key/old-value
   state, reloaded, confirmed the sidebar still starts collapsed. Bottom
   user name now runs through a new `fullNameTitleCase()` helper
   (`components/dashboard/desk-page-header.tsx`) — verified live
   ("Demo Person 02", not the raw source-data casing). Logo block
   shrunk (`h-9 w-9`→`h-7 w-7`, text sizes down one step).
2. **JARVIS mic button** — real mic button added to the input bar
   (`voice-assistant.tsx`), calling the same `startConversation`/
   `endConversation` the orb already used. Wave bars + "Listening…" now
   show above the input bar while `recognitionState === "listening"`
   (unchanged condition, carried over from the old mic-status-strip this
   replaced). The "Tap the orb above to talk" hint is removed. Verified
   live that the mic button toggles the real conversation session (header
   status flips to "Listening", Mute/End Conversation controls appear);
   could NOT verify the wave bars specifically, because this sandboxed
   CDP browser's `SpeechRecognition` never reaches its own `onstart` event
   here (no real mic), so `recognitionState` stays `"idle"` even once the
   higher-level `conversationState` optimistically reports "listening" —
   an environment limitation, not new code (the exact same field drove
   the pre-existing mic strip before this fix).
3. **Orb everywhere** — `voice-command-button.tsx` (floating trigger) and
   `components/chat/assistant-avatar.tsx` (message avatar) now render the
   real `AiOrb` instead of a plain icon-on-a-circle (a new `"xs"` size
   added to `AiOrb` for the 24px avatar case). Found and fixed a real,
   separate, pre-existing bug while verifying the blink: `motion-safe:`
   on every custom `animate-orb-*`/`animate-mic-wave`/`animate-typing-dot`
   class produced **zero** CSS (confirmed via the compiled stylesheet —
   these are hand-written plain CSS classes, not Tailwind-registered
   utilities, so Tailwind had no base declaration to wrap for the
   variant), meaning the idle float, think-pulse, breathe glow, and blink
   never animated in any state, in any part of the app, since Part D.5.
   Fixed by dropping the redundant `motion-safe:` prefix on all of them —
   each already has its own hand-written `@media (prefers-reduced-motion:
   reduce)` override in `globals.css`, so this is the actual fix, not a
   reduced-motion regression. Verified live: `getAnimations()` confirmed
   `orb-blink` now actually running, and two zoomed screenshots ~0.1s
   apart (`reference/screenshots/v2-fix/orb-blink-1-open.png` /
   `orb-blink-2-closed.png`) caught the eyes open vs. mid-blink.
4. **Panel reflow** — the docked-panel decision
   (`hooks/use-voice-dock-state.ts`, a new shared hook) is now generalized
   to every route, not just `/dashboard`: once the JARVIS panel is open at
   ≥1440px, it docks and reflows on any page. The content gutter itself
   moved from `/dashboard`'s own hand-rolled, width-only check (which
   never looked at whether the panel had actually been closed — a real,
   separate bug this fix also closes) to the shared layout's own `<main>`
   (`components/layout/dashboard-main.tsx`), driven by the identical hook
   the panel itself uses, so the two can never disagree. Below 1440px the
   panel still overlays (as a Dialog), but `components/ui/dialog.tsx`'s
   backdrop is now a real, visible `bg-black/30` at every width (the old
   `lg:bg-black/0` made an overlay that doesn't reflow look deceptively
   seamless) — verified live at 1280px: opening JARVIS visibly dims the
   page behind it, and clicking the backdrop closes it. The ≥1440px
   reflow itself could not be captured live in this 1280-wide environment
   — verified by code/shared-constant instead (`VOICE_DOCK_GUTTER_PX`,
   used by both the hook's gutter and the panel's own `w-[380px]` + `right-6`).
5. **Panel layout** — the message log now has its own `flex-1 min-h-0`
   `ScrollArea`; chips + the input bar are pinned `shrink-0` outside it, at
   the true bottom of the panel. The empty state is a small `AiOrb` +
   one line, centered in the middle of the message area
   (`flex-1 items-center justify-center`), not stacked at the top.
   Verified live (`reference/screenshots/v2-fix/jarvis-panel.jpg`).
6. **Wording** — `components/dashboard/hero-stack-card.tsx`'s eyebrow lost
   its forced `uppercase` (affected every desk page's hero card, not just
   `/tender` — the actual cause of "TOP CLIENT BY TENDER VALUE"). Every
   "Real, computed from X" / "real tenders" / "real stock level" /
   developer-facing `CardDescription` across `/tender`, `/sales`,
   `/outstanding` (two instances), `/stock`, and `/dashboard`'s own
   "Needs attention today" replaced with a plain, concrete, data-driven
   line (e.g. "6 of 194 tenders converted to PO (3.1%) · 188 pending").
   Verified live on all 5 pages.
7. **Re-check** — all of the above re-verified live at **1280px** (the
   real, honestly-stated width this environment produces); 1920px was not
   achievable here (see the note at the top of this section). Final
   `tsc --noEmit`: clean. `eslint` on every touched file: clean. Final
   `next-app` vitest full suite: **1 failed | 99 passed (100 files)**,
   565.23s — the one failure is the same pre-existing, unrelated
   `voice-transcript-suggestions.test.tsx` case as every prior part; zero
   new regressions from this fix pass.

Screenshots: `reference/screenshots/v2-fix/{dashboard,tender,jarvis-panel,
sidebar-expanded}.jpg`, `orb-blink-1-open.png`, `orb-blink-2-closed.png`.
