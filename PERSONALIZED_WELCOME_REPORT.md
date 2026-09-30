# Personalized Voice Welcome — Report

## How the greeting is built

`hooks/use-voice-welcome.ts::buildWelcomeMessage(name)` is a pure function:

```ts
export function buildWelcomeMessage(name: string | undefined | null): string {
  const trimmed = name?.trim();
  return trimmed ? `Welcome back, ${trimmed}.` : "Welcome back.";
}
```

The `name` argument is always `useAuthStore((s) => s.user)?.name` — the real authenticated session's own `name` field, the identical field `components/layout/topbar.tsx` already uses for the account-menu label and avatar initials. **No name is ever hardcoded anywhere in this code path.** If no user is signed in, or the user record has no name, the greeting falls back to the plain "Welcome back." — it never invents or guesses a name.

Verified by `tests/voice-welcome.test.ts` (asserts the message tracks whatever name a test session sets, that a *different* real user's name produces a *different* greeting, and that `buildWelcomeMessage(undefined)` never contains "raghvendra" or "md") and `tests/voice-welcome-component.test.tsx` (mounts the real `<VoiceWelcome />` component against a live `useAuthStore` session and asserts the on-screen text).

## Pronunciation (en-IN preference)

`lib/voice/speech-utils.ts::pickVoicePreference(voices)` prefers a genuine installed `en-IN` `SpeechSynthesisVoice`; if none exists on the current OS/browser, it falls back to any English voice, then to the system default — and the returned `label` always honestly states which one is active (e.g. "Indian English (Microsoft Heera)" vs "English (Google US English)" vs "Default system voice"). It never claims Indian English is active when it isn't. `speechSynthesis`'s voice list loads asynchronously; `hooks/use-speech-synthesis.ts` re-reads it on the browser's `voiceschanged` event so the preference reflects reality rather than an empty list read too early.

## Greeting frequency — once per login/session

The auto-speak side effect lives in exactly one place: `components/voice/voice-welcome.tsx`, mounted exactly once in `app/(dashboard)/layout.tsx`. It uses `window.sessionStorage` (key `permaweld.voice.welcomedThisSession`), not a plain in-memory flag or `localStorage`:

- **Not a plain render-time flag** — `useAuthStore` is a client-only Zustand store that resets on every full page reload (the session is re-derived from the refresh-token cookie by `AuthGuard`), so an in-memory-only flag would re-trigger the greeting on every reload.
- **Not `localStorage`** — a persistent-forever flag would mean the greeting never plays again after the very first login on a given browser, even in a genuinely new day-later session.
- **`sessionStorage`** survives reloads within the same browser tab session and clears when that session ends — exactly "once per login/session" as specified.

The component's initial `visible` state is computed once via a `useState` lazy initializer (`() => !hasWelcomedThisSession()`), and the one-time side effect (`markWelcomedThisSession()`, the optional `speakWelcome()` call, and the auto-dismiss timer) is guarded by both a `useRef` latch and that same initial `visible` value — so it can never re-fire from a re-render, a route navigation, a component remount, or a dashboard reload within the same session.

Confirmed **not** to fire on:
- **Page refresh mid-session** — `tests/voice-welcome-component.test.tsx`: "renders nothing at all if sessionStorage already recorded a welcome (e.g. a page refresh mid-session)."
- **Route navigation / component remount** — `tests/voice-welcome-component.test.tsx`: "does not render again on a subsequent mount within the same session (simulates a route navigation remount)" — unmounts and remounts `<VoiceWelcome />` within one `sessionStorage` lifetime and asserts the banner does not reappear.

## User-controlled toggle

`hooks/use-voice-preferences.ts` persists `autoGreetingEnabled` in `localStorage` (key `permaweld.voice.autoGreetingEnabled`), **defaulting to `false`** — an unprompted audio greeting the instant a page loads is a surprise the user did not ask for, so it stays silent (visual banner only) until the user opts in via the Switch in the Voice Assistant panel ("Auto-play greeting on login"). The "Play Welcome" button in the same panel always works regardless of this toggle (an explicit user action, never a surprise). Verified in `tests/voice-welcome.test.ts` ("autoGreetingEnabled defaults to off," "the auto-greeting toggle is user-controlled and persists via localStorage").

## Browser-unsupported handling

If `window.speechSynthesis` does not exist, `useSpeechSynthesis().isSupported` is `false`; the Voice Assistant panel then shows "Text-to-speech is not available in this browser." instead of the voice-preference label, and both the "Play Welcome" button and the auto-greeting Switch are disabled (`components/voice/voice-assistant.tsx`). The visual welcome banner (`<VoiceWelcome />`) still renders normally in this case — the personalization is not lost, only the audio.

## Live/audio verification status

**NOT LIVE VERIFIED.** As documented in `SMART_PHASE6_IMPLEMENTATION_REPORT.md` §6, the Claude-in-Chrome browser extension was not connected in this session, so no real `speechSynthesis` audio output and no real authenticated in-browser session were available to confirm the spoken greeting audibly. What was verified instead: the pure message-building logic, the real-session-name binding, the once-per-session `sessionStorage` gating, and the toggle's default/persistence behavior — all via `tests/voice-welcome.test.ts` and `tests/voice-welcome-component.test.tsx`, run against a real (test) `useAuthStore` session and a real jsdom `sessionStorage`/`localStorage`, all passing.
