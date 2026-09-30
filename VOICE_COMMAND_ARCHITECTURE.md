# Voice Command System & Personalized Voice Welcome — Architecture Audit

Read-only audit. No voice-related code exists anywhere in this repository today (`web/` or `next-app/`) — this document designs the safest architecture on top of existing pages/data, it does not describe something already built.

## Part 1 — Voice Command System

### 1. Browser speech recognition support

The Web Speech API's `SpeechRecognition` (`webkitSpeechRecognition` in Chromium) is supported in Chrome and Edge, **not supported in Firefox**, and only partially/inconsistently supported in Safari. This is a hard browser-capability constraint, not something a backend change can work around. The frontend must feature-detect:

```js
const supported = 'webkitSpeechRecognition' in window || 'SpeechRecognition' in window;
```

and degrade gracefully (hide the mic control, or show "voice commands aren't supported in this browser") rather than crash or silently fail.

### 2. Browser text-to-speech support

`speechSynthesis` / `SpeechSynthesisUtterance` has materially broader support (Chrome, Edge, Safari, Firefox) than recognition. The available **voice list**, however, is OS/browser-dependent and only reliably available after `speechSynthesis.getVoices()` fires — sometimes asynchronously via the `voiceschanged` event — so it cannot be assumed populated on first render.

### 3. Are backend changes necessary?

**No**, not for the 6 listed commands ("show today's outstanding," "show current stock," "show low stock items," "create quotation," "show today's sales," "open automation center"). Every one of them maps onto a page and data-fetch that already exists and is already reachable via existing REST endpoints. The voice layer only needs to:

1. Recognize a spoken phrase client-side.
2. Match it against a small, fixed set of intents (a simple client-side keyword/pattern matcher is sufficient for 6 fixed commands — no new NLP backend is needed).
3. Either navigate (`next/navigation` router push) to the matching page, or trigger the data-fetch hook that page already uses.

No new API route and no new Python module are required for this initial command set.

### 4. Role and permission enforcement

The voice layer must reuse the **exact same** `RequireRole` gates each target page already enforces (e.g. Outstanding is `ACCOUNTS_ROLES`-gated; a desk4-only user's spoken "show today's outstanding" must be refused/hidden exactly as clicking that nav link already is). Concretely: before navigating or fetching on a recognized intent, check the intent's target route's required-role array (`lib/domain/roles.ts`) against the logged-in user's role, client-side, in the voice-command handler itself — the voice layer must never become a side-channel around the role checks the backend already enforces as the real authorization boundary.

### 5. Confirmation requirements for sensitive actions

Of the 6 commands, 5 are pure reads/navigation and need no special confirmation. "**Create quotation**" is the one action-adjacent command. It must only ever pre-fill/navigate to the existing Quotation form for human review and an explicit click on the existing Generate button — never auto-submit a generated quotation by voice alone. This mirrors both `SMART_QUOTATION_AUDIT.md`'s "human review before `/generate`" finding and the Safe Action Framework's general principle (`agent_core/actions/`) that a recommendation is never the same thing as an executed action — nothing in this codebase auto-executes a business-affecting action without an explicit human step, and voice input should not become the first exception to that rule.

## Part 2 — Personalized Voice Welcome

### 6. Source of the user's name

The greeting's name **must** come from the authenticated user's own profile data — the same `name` field already used throughout the app (confirmed real and per-user in `data/users.json` via `next-app/components/admin/users-tab.tsx`, e.g. `u.name`) — never a hardcoded literal string. "Welcome back, Raghvendra Sir" must be templated as `Welcome back, ${user.name}` (or similar), reading from whatever user object the existing auth guard already exposes. Do not hardcode any specific person's name anywhere in the implementation.

On the honorific ("Sir"/"Ma'am"): the user profile in this codebase does not carry a gender/salutation field. Appending a guessed honorific is guessing a real person's gender from a name, which is exactly the kind of assumption this session avoids — recommend omitting the honorific entirely (just "Welcome back, {name}") unless the user explicitly asks for a specific, per-user-configured salutation field to be added.

### 7. Indian English voice preference

After `speechSynthesis.getVoices()` resolves, filter for `voice.lang === 'en-IN'`. This is a **"prefer if available," not a guarantee** — some OS/browser combinations (particularly some Firefox installs) ship zero `en-IN` voices. UI copy must never promise an Indian-accented voice; it should simply be preferred silently when present.

### 8. Fallback voice handling

If no `en-IN` voice exists: fall back to any `en-*` voice; if none of those exist either, fall back to the browser/OS default (`utterance.voice = null`). The greeting must still speak in every case — it must never fail silently just because the ideal voice is unavailable.

### 9. Respecting user settings — this is new, additive surface

The existing Admin Settings page (Batch 6) covers only WhatsApp, Email, and Scheduled Jobs — there is no existing settings field for a voice greeting. This requires **new** per-user preference storage with an explicit on/off toggle, and per the user's own instruction the greeting must be possible to turn off. Given this is a personal UI preference rather than a shared business record, the simplest correct implementation is a per-browser `localStorage` flag (consistent with how this class of preference is generally handled) defaulting to **off** until the user explicitly opts in — do not default it to on and rely on the user finding a way to disable it.
