# Phase 17, Part 5 — Voice Code Cleanup

## Audit performed before any deletion

Searched the entire repository (not just `next-app`) for every usage of `SUGGESTED_COMMANDS`:

```
grep -rn "SUGGESTED_COMMANDS" --include="*.ts" --include="*.tsx" --include="*.js" --include="*.jsx" .
```

Result: 1 definition (`next-app/lib/voice/command-matcher.ts`), 1 real usage (its own dedicated assertion inside `next-app/tests/voice-command-matcher.test.ts`), 3 comment-only references explaining history. Zero production imports. `web/` (the legacy Vite app) does not reference this symbol at all — it predates the Next.js voice system entirely.

## Classification: C — genuinely dead code

`SUGGESTED_COMMANDS` was Phase 16's starting point (a static, role-blind 5-item suggestion list) but Phase 16 itself already replaced its one real production use — the failure-state "Try one of these" list in `components/voice/voice-transcript.tsx` — with `getAvailableVoiceIntents(role)`. After that change, the constant had no remaining caller anywhere except its own historical test. This phase's repo-wide search (above) confirms that is still true and found nothing new referencing it.

## Action: removed safely

- Deleted the `export const SUGGESTED_COMMANDS` declaration from `lib/voice/command-matcher.ts`.
- Removed its one dedicated test case from `tests/voice-command-matcher.test.ts` (and the now-unused import), leaving every other test in that file — which exercises the real `matchIntent`/`normalizeTranscript` matcher logic, unrelated to this constant — untouched.
- Updated 3 explanatory comments (`voice-transcript.tsx`, `command-intents.ts`, `voice-transcript-suggestions.test.tsx`) that referenced the now-deleted symbol by name, so none of them dangle-reference something that no longer exists.

## Verification — nothing else was affected

- **`getAvailableVoiceIntents()`**: unmodified. Confirmed via test — `tests/voice-help.test.ts`'s existing "matches checkVoicePermission's allow decision for every real intent and role" (exhaustive, all 5 roles × all 24 non-blocked intents) still passes.
- **Voice failure state**: unmodified logic, only its comments updated. `tests/voice-transcript-suggestions.test.tsx` (5 tests, from Phase 16) re-run and passes unchanged.
- **Command suggestions role-awareness**: unaffected — re-verified via the same test file: desk1 never sees the md-only Dashboard command, desk4 never sees Outstanding.
- **Blocked commands never appear as suggestions**: re-verified — `getAvailableVoiceIntents()` still filters `kind !== "blocked"` before any role check (unchanged code), and the dedicated test ("never suggests a blocked command … to any role") still passes.
- **No voice intent disappeared**: `VOICE_INTENTS` (`command-intents.ts`) — the actual array of 24 real + 6 blocked intents — was not touched in this cleanup at all (only a comment above `getAvailableVoiceIntents()` was edited for accuracy). Confirmed via `tests/voice-command-matcher.test.ts`'s "matches every intent's own first trigger exactly" test, which iterates the full `VOICE_INTENTS` array and still passes with the same count.
- **Existing permission architecture**: `checkVoicePermission()` (`lib/voice/voice-permissions.ts`) was not touched. Its own full test suite (`tests/voice-permissions.test.ts`) passes unchanged.

## No new voice command was added

Confirmed by inspection — this phase's voice-related changes are exactly: 1 deletion (a dead constant), 1 test removal (for that dead constant), 3 comment updates. `VOICE_INTENTS`'s length and content are identical before and after.

## Test results

Full voice suite re-run after the cleanup: `voice-command-matcher`, `voice-help`, `voice-help-component`, `voice-permissions`, `voice-safety`, `voice-query-responses`, `voice-transcript-suggestions` — **95 tests across 7 files, all passing**. The count is exactly 1 lower than immediately before this cleanup (the one deleted `SUGGESTED_COMMANDS` assertion) — no other test was added, removed, or changed by this cleanup.
