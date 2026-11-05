"use client";
import * as React from "react";
import { Sun, X } from "lucide-react";
import { useUiStore } from "@/stores/ui-store";
import { ensureSarvamAvailabilityChecked } from "@/stores/voice-store";
import { useMorningBriefing } from "@/hooks/use-morning-briefing";
import { useSpeechSynthesis } from "@/hooks/use-speech-synthesis";
import { cn } from "@/lib/utils/cn";

const STORAGE_KEY = "permaweld.morningBriefing.announcedForDate";

function hasAnnouncedForDate(date: string): boolean {
  try {
    return window.localStorage.getItem(STORAGE_KEY) === date;
  } catch {
    return false; // storage unavailable (private mode etc.) — show the banner rather than silently skip it
  }
}

function markAnnouncedForDate(date: string): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, date);
  } catch {
    // ignore — worst case the briefing speaks once more in a storage-restricted browser
  }
}

// MASTER TASK v3, Part 6 — MD Morning Briefing (8:30am, Sarvam voice with
// browser fallback). Mounted once in app/(dashboard)/layout.tsx, alongside
// VoiceWelcome — same "auto-speak once" pattern, but keyed on the real
// `date` the backend returns (localStorage, not sessionStorage: once per
// CALENDAR DAY regardless of how many times the MD logs in that day,
// unlike the welcome greeting's once-per-SESSION rule).
//
// "Browser fallback" is satisfied two ways: (1) useSpeechSynthesis()'s own
// Sarvam-then-browser-TTS engine selection (unchanged, reused verbatim —
// no new TTS integration here), and (2) this banner always shows the full
// spoken_text as readable text regardless of whether any voice plays at
// all, so a browser with no speech support, or a muted/background tab,
// still lets the MD read today's briefing.
export function MorningBriefingAnnouncer() {
  const { data } = useMorningBriefing();
  const synthesis = useSpeechSynthesis();
  const sidebarCollapsed = useUiStore((s) => s.sidebarCollapsed);
  const [visible, setVisible] = React.useState(false);
  const hasRunSideEffectsRef = React.useRef<string | null>(null);

  React.useEffect(() => {
    if (!data || hasRunSideEffectsRef.current === data.date) return;
    hasRunSideEffectsRef.current = data.date;

    if (hasAnnouncedForDate(data.date)) return;
    markAnnouncedForDate(data.date);
    void ensureSarvamAvailabilityChecked().then(() => {
      synthesis.speak(data.spoken_text);
      setVisible(true);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data?.date]);

  if (!visible || !data) return null;

  return (
    <div
      className={cn(
        "fixed bottom-24 left-6 z-50 flex max-w-[calc(100vw-7rem)] items-start gap-3 rounded-[var(--radius-card)] border border-accent/30 bg-surface p-4 shadow-card animate-page-in sm:max-w-sm",
        sidebarCollapsed ? "sm:left-[88px]" : "sm:left-[272px]"
      )}
    >
      <Sun className="mt-0.5 size-5 shrink-0 text-accent" />
      <div className="flex-1">
        <p className="text-sm font-medium text-foreground">Today&rsquo;s Morning Briefing</p>
        <p className="mt-1 text-xs text-muted-foreground">{data.spoken_text}</p>
      </div>
      <button
        onClick={() => setVisible(false)}
        aria-label="Dismiss morning briefing"
        className="rounded-[var(--radius-control)] p-1 text-muted-foreground hover:bg-surface-muted"
      >
        <X className="size-3.5" />
      </button>
    </div>
  );
}
