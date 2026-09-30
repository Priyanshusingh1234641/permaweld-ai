# Phase 16, Part 3 — "Daily Briefing" Naming Collision Audit

Three real UI surfaces use the literal label "Daily Briefing." Each audited for purpose, data source, user action, and role access — re-traced this phase from source, not carried over from Phase 15's description.

## Occurrence 1 — Main Dashboard, "Good Morning — Daily Briefing"

- **File**: `components/dashboard/daily-business-intelligence.tsx:104`.
- **Purpose**: a compact, at-a-glance morning summary embedded in the Main Dashboard, covering Sales/Outstanding/Stock/Risks in 4 short sections.
- **Data source**: `useDailySummary()` → `POST /api/agent-core-test/daily-summary` → `fastapi_service/routers/agent_core_test.py` dispatches 4 real `agent_core` agents (sales, outstanding, stock, risk) and composes the result via `services/daily_summary.py::build_daily_briefing()` — **deterministic, template-composed text**, explicitly commented in that file as "NOT an LLM call." Every line traces to a field already present in one of the 4 dispatched agent results.
- **User action**: read-only; no button, no send action on this widget itself (a separate "Send Daily Briefing" button elsewhere reuses the same data — see Occurrence 2's page).
- **Role access**: md-only (`/dashboard` is `roles: ["md"]`).

## Occurrence 2 — Command Center, "Daily Briefing" section

- **File**: `app/(dashboard)/command-center/page.tsx:429` (section header), data fetched at line 56.
- **Purpose**: the same morning summary, shown within Command Center's broader one-page aggregation view, plus a "Send Daily Briefing" email button (`components/dashboard/send-daily-briefing-button.tsx`) that emails this exact content.
- **Data source**: **identical call** — `getDailySummary()` → the same `/api/agent-core-test/daily-summary` endpoint as Occurrence 1. Confirmed by reading the import (`app/(dashboard)/command-center/page.tsx:16`) and the query key (`["daily-summary"]`, line 56) — not two different implementations, the literal same query.
- **User action**: read-only display, plus the one real action in the whole "Daily Briefing" family: clicking "Send Daily Briefing" triggers a real email (md-only, already gated, unrelated to naming).
- **Role access**: md-only (`/command-center` is `roles: ["md"]`).

**Occurrences 1 and 2 are not actually in conflict with each other** — same label, same data, same trust model (deterministic), just surfaced on two different pages. A user who has seen one and then sees the other correctly infers "same kind of thing." This pairing was misclassified by Phase 15's initial higher-level description as one of "3 different mechanisms"; re-traced this phase, it is exactly 1 mechanism shown twice.

## Occurrence 3 — `/daily-intelligence` page, "Daily Briefing" tab

- **File**: `app/(dashboard)/daily-intelligence/page.tsx:19` (`<TabsTrigger value="briefing">Daily Briefing</TabsTrigger>`).
- **Purpose**: a longer-form, narrative daily business briefing as its own dedicated page/tab (this page's other tabs cover Dollar Intelligence and related views).
- **Data source**: `getDailyBriefing()` → `GET /api/command-center/daily-briefing` → `agents/orchestrator.py` — **LLM-generated** free-form text, a genuinely different generation mechanism from Occurrences 1/2 (confirmed via `lib/api/daily-intelligence.ts`'s own doc comment distinguishing the two).
- **User action**: read-only, with a manual "force refresh" option (`forceRefresh` param) to regenerate.
- **Role access**: md-only (`INTELLIGENCE_ROLES = ["md"]`).

## The actual collision

Only Occurrence 3 vs. {1, 2} is a real problem: identical label, genuinely different trust model. A user has no way to know, from the label "Daily Briefing" alone, that the version on `/daily-intelligence` can synthesize free-form language (and could in principle phrase something imprecisely, even if grounded in real numbers) while the version on Dashboard/Command Center can only recombine numbers already visible elsewhere on the same screen via a fixed template.

## Proposed naming options (not implemented — see decision below)

- **Option A**: keep "Daily Briefing" for the LLM version (`/daily-intelligence`, since narrative synthesis is that page's whole identity); rename Occurrences 1/2 to **"Business Summary"** or **"Today at a Glance."**
- **Option B**: keep "Daily Briefing" for the deterministic version (arguably the safer default given this project's consistent anti-hallucination stance — every other "briefing"-like feature in this app is deterministic); rename Occurrence 3 to **"AI Daily Narrative"** or **"AI Summary"** to make the different trust model explicit in the label itself.

## Decision: DOCUMENT ONLY — not auto-renamed

Per this phase's own rule ("DO NOT rename automatically unless the meaning is objectively duplicate/confusing **AND** no product decision is required"): the confusion is objectively real (verified above), but **which surface keeps the "Daily Briefing" name is a product/brand decision**, not a mechanical fix. Two equally defensible conventions exist (Option A treats the richer narrative as the "real" briefing; Option B treats the verifiably-grounded one as the "real" briefing and re-labels the LLM one to flag its different trust model) with no objectively correct answer this audit can pick unilaterally. The code change itself, once a direction is chosen, is a one-line JSX string edit in each of the 2-3 affected files — trivial to implement the moment a decision is made.

**Recommendation for the user/MD**: Option B is the closest fit to this project's own established pattern of always labeling which figures are deterministic vs. AI-composed (e.g., `SourceBadge` "REAL"/data_quality tags used throughout Outstanding/Stock/Command Center) — but this is a recommendation, not an implemented decision.
