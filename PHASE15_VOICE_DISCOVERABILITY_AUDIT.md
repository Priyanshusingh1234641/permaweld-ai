# Phase 15, Part 7 — Voice Feature Discoverability Audit

## Visibility

`VoiceAssistant` (a floating mic button + dialog) is mounted once in `app/(dashboard)/layout.tsx`, alongside `CommandBar` — every authenticated user on every dashboard page has it visible. No visibility gap found.

## Welcome behavior

`useVoiceWelcome()` shows a real, once-per-session greeting using the actual signed-in user's name (locked in by `tests/voice-welcome-component.test.tsx`, pre-existing and unchanged this phase). Auto-play-on-login is an opt-in toggle, off by default — a reasonable default for a feature that speaks audibly.

## Role-aware commands

`checkVoicePermission()` (`lib/voice/voice-permissions.ts`) reuses `intent.roles`, which is always one of `lib/domain/roles.ts`'s existing exported arrays — the exact same arrays gating the destination page. Re-verified this phase via a new exhaustive test (`tests/voice-help.test.ts`'s "matches checkVoicePermission's allow decision for every real intent and role" — iterates all 5 roles × all 24 non-blocked intents). No voice intent can grant access a click on the same page wouldn't.

## Finding (fixed) — "what can I say" was reactive-only and role-blind

**Before this phase**, the only discoverability aid was `SUGGESTED_COMMANDS` (`lib/voice/command-matcher.ts`) — a static, hardcoded 5-item list (`"Open Sales"`, `"Show Outstanding"`, `"Open Stock"`, `"Today's Business Summary"`, `"Open Quotations"`) shown **only after a failed match** (`VoiceTranscript`'s `state === "unknown"` branch), and identical for every role regardless of what that role can actually do. A desk4 (Stock-only) user would have to first fail a command to see suggestions, and those suggestions include items like "Show Outstanding" and "Today's Business Summary" that desk4 cannot access at all — actively misleading, not just unhelpful.

**Fixed** — added a proactive "What can I say?" panel:
- `getAvailableVoiceIntents(role)` (new export, `lib/voice/command-intents.ts`) filters the real `VOICE_INTENTS` array down to what a role can actually use, excluding the 6 `kind: "blocked"` demonstration intents (those represent commands the system will always refuse, not something to suggest as usable). No new intent, no new permission — filters using the same `roles` arrays `checkVoicePermission` already checks.
- `VoiceHelp` (new component, `components/voice/voice-help.tsx`) — a collapsed-by-default, expandable section inside the Voice Assistant dialog, shown regardless of whether any command has been tried yet (proactive, not reactive-only). Lists each available intent's first trigger phrase and label, e.g. `"open sales" — Sales`.
- Wired into `VoiceAssistant` (`components/voice/voice-assistant.tsx`) between the voice-preference toggles and the command-history section.

This is purely additive UI reading existing data — no new voice action, no new business action, no permission bypass, matching Part 7's explicit instruction that a lightweight command-help UI may be added if genuinely missing.

## Remaining minor inconsistency (documented, not fixed — Category B)

`SUGGESTED_COMMANDS`'s static, role-blind 5-item list is still shown on an unrecognized command (`VoiceTranscript`, unchanged this phase) — it now sits alongside the new role-aware `VoiceHelp` panel rather than being the only discoverability surface, so a user who fails a command still sees the correct, role-aware list elsewhere in the same dialog. Making the failure-state suggestions themselves role-aware (reusing `getAvailableVoiceIntents`) would be a natural, low-risk follow-up, but was left as a Category B (minor, non-user-blocking) item rather than bundled into this phase's change, since `VoiceTranscript`/`SUGGESTED_COMMANDS` already has its own passing test suite (`tests/voice-command-matcher.test.ts`) asserting the exact static list, and changing that behavior deserves its own deliberate pass rather than a drive-by edit.

## Blocked-command and unsupported-command safety

Both are honest, not faked: `kind: "blocked"` intents always return a real `blockedReason` (e.g. "Voice cannot send emails.") rather than silently failing or pretending to succeed; an unrecognized transcript returns `status: "unknown"`, never a guessed intent. Neither behavior was changed this phase — confirmed still correct via the existing `tests/voice-safety.test.ts` and `tests/voice-command-matcher.test.ts`, both passing unchanged.

## Tests added

- `tests/voice-help.test.ts` — 6 tests: undefined role → empty; no `blocked` intent ever surfaces for any role; md sees every non-blocked intent; desk1 sees Sales but not Dashboard/Admin Users; every role sees the `roles: []` Alert Center/History intents; exhaustive cross-check against `checkVoicePermission` for all 5 roles × all real intents.
- `tests/voice-help-component.test.tsx` — 4 tests: starts collapsed; expands to the correct role-filtered list on click; never shows desk1 the md-only Dashboard command; does show it to md.

All 10 pass; the full pre-existing voice suite (`voice-command-matcher`, `voice-permissions`, `voice-query-responses`, `voice-safety`, `voice-welcome`, `voice-welcome-component`) passes unchanged.
