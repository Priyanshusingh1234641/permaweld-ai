"use client";
import * as React from "react";
import { useAuthStore } from "@/stores/auth-store";
import { useSpeechSynthesis } from "./use-speech-synthesis";
import { useVoicePreferences } from "./use-voice-preferences";
import { firstNameTitleCase } from "@/components/dashboard/desk-page-header";

// Smart Features Phase 6 — Personalized Voice Welcome. `message` is built
// only from the real authenticated user's own `name` field (the same
// field TopBar already uses for the account-menu label and avatar
// initials) — never a hardcoded person's name, and never guessed when the
// name is unavailable (falls back to a plain "Welcome back.").
//
// This hook is intentionally side-effect-free and safe to call from
// multiple components (the once-per-session auto-speak banner AND the
// Voice Assistant panel's "Play Welcome" button both need `message`/
// `speakWelcome`) — the ONE-TIME "auto-speak on session start" side
// effect lives only in components/voice/voice-welcome.tsx, which is
// mounted exactly once in the dashboard layout, so it can never fire
// twice just because two components both called this hook.
// MASTER TASK v2, Part A.4/D — "first name only in greetings," same
// rule /dashboard's own greeting already follows (firstNameTitleCase) —
// "Welcome back, Demo Person 02." read as a dumped legacy-record
// name, not a greeting. Still built only from the real authenticated
// user's own name — never a hardcoded or guessed one.
export function buildWelcomeMessage(name: string | undefined | null): string {
  const trimmed = name?.trim();
  return trimmed ? `Welcome back, ${firstNameTitleCase(trimmed)}.` : "Welcome back.";
}

export function useVoiceWelcome() {
  const user = useAuthStore((s) => s.user);
  const synthesis = useSpeechSynthesis();
  const { autoGreetingEnabled, setAutoGreetingEnabled } = useVoicePreferences();

  const message = buildWelcomeMessage(user?.name);

  const speakWelcome = React.useCallback(() => {
    synthesis.speak(message);
  }, [synthesis, message]);

  return {
    message,
    userAvailable: Boolean(user),
    speakWelcome,
    autoGreetingEnabled,
    setAutoGreetingEnabled,
    speechSupported: synthesis.isSupported,
    voicePreferenceLabel: synthesis.preference.label,
  };
}
