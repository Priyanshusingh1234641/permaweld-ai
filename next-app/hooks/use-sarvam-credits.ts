"use client";
import { useQuery } from "@tanstack/react-query";
import { getSarvamCreditState } from "@/lib/api/voice-tts";

// Owner request, 2026-12-14 — voice must not stop silently. The email
// alert rides on health_monitor.py's 5-minute poll; this is the other
// half, so the state is visible on screen without waiting for mail.
//
// Polled every 2 minutes rather than on mount only: an out-of-credits
// condition starts mid-session, exactly while someone is using voice.
export function useSarvamCredits() {
  return useQuery({
    queryKey: ["sarvam-credits"],
    queryFn: getSarvamCreditState,
    refetchInterval: 120_000,
    // getSarvamCreditState() resolves to an "unknown" state instead of
    // throwing, so a retry would only re-fetch a value we already have.
    retry: false,
  });
}
