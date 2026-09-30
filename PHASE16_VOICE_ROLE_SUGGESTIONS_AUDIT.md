# Phase 16, Part 6 — Voice Role-Aware Suggestions

## 1. Where suggestions were defined

`lib/voice/command-matcher.ts`'s `SUGGESTED_COMMANDS` — a static, hardcoded array (`["Open Sales", "Show Outstanding", "Open Stock", "Today's Business Summary", "Open Quotations"]`), rendered in `components/voice/voice-transcript.tsx` only when `state === "unknown"` (a failed voice command). Identical for every role.

## 2. Existing role-aware voice permission system (reused, not replaced)

`checkVoicePermission()` (`lib/voice/voice-permissions.ts`) evaluates `intent.roles.includes(role)`, where `intent.roles` is always one of `lib/domain/roles.ts`'s existing exported arrays — the same arrays gating the destination page. Phase 15 already built `getAvailableVoiceIntents(role)` (`lib/voice/command-intents.ts`) on top of this exact system, filtering the real `VOICE_INTENTS` array down to what a role can use and excluding every `kind: "blocked"` demonstration intent. This phase reuses that same function — no new permission logic was written.

## 3. Existing command intents (reused, not replaced)

`VOICE_INTENTS` (`lib/voice/command-intents.ts`) — 24 real non-blocked intents plus 6 `kind: "blocked"` ones. Unchanged this phase.

## Fix implemented

`components/voice/voice-transcript.tsx` now accepts a `role` prop and computes its suggestion list as `getAvailableVoiceIntents(role).slice(0, 5).map(intent => titleCase(intent.triggers[0]))`, replacing the static `SUGGESTED_COMMANDS` import entirely for the on-screen suggestion UI. `components/voice/voice-assistant.tsx` now reads the signed-in role from `useAuthStore` and passes it down to both `VoiceTranscript` render sites (`unsupported` and normal states). If no role is known (should not happen in practice — `VoiceAssistant` only mounts inside the authenticated `(dashboard)` layout), the "Try one of these" section simply does not render, rather than falling back to a role-blind list.

**No new voice command was added. No new permission was added. No role check was bypassed** — `getAvailableVoiceIntents()` is a pure filter over the existing, unmodified `VOICE_INTENTS` array using the existing, unmodified `roles` arrays.

## Blocked commands never appear as suggestions

Guaranteed by construction: `getAvailableVoiceIntents()` filters out every `intent.kind === "blocked"` entry before any role check runs (Phase 15's original implementation, unchanged). Verified again this phase with a dedicated test (`tests/voice-transcript-suggestions.test.tsx`, "never suggests a blocked command ... to any role").

## `SUGGESTED_COMMANDS` — left in place, now unused in production (documented, not deleted)

The static constant and its own dedicated test (`tests/voice-command-matcher.test.ts`'s "SUGGESTED_COMMANDS matches the exact required list from Part 3") were left untouched — that test locks in a specific list a prior phase's own spec required verbatim, and this phase's instructions asked only to make the *displayed* suggestions role-aware, not to remove a historical artifact. `SUGGESTED_COMMANDS` is no longer imported by any production file (confirmed via a full-codebase grep) — it is dead code as of this phase, kept only so its own historical test keeps passing. Flagged here for transparency rather than silently left in ambiguous state; a future phase may choose to remove both together if that constant is ever formally retired.

## Tests

New: `tests/voice-transcript-suggestions.test.tsx` (5 tests) — desk1 sees a Sales suggestion, never the md-only Dashboard command; no blocked command ever appears for any role; desk4 never sees Outstanding; no suggestions render when role is unknown; suggestions never render outside the `unknown` state. All pass. Full pre-existing voice suite (91 tests across `voice-command-matcher`, `voice-help`, `voice-help-component`, `voice-permissions`, `voice-safety`, `voice-query-responses`) re-run and passes unchanged.
