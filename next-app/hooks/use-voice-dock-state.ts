"use client";
import { usePathname } from "next/navigation";
import { useMediaQuery } from "@/hooks/use-media-query";
import { useVoiceStore } from "@/stores/voice-store";

export const VOICE_DOCK_WIDTH_QUERY = "(min-width: 1440px)";
// Matches the docked panel's own right-6 gap (24px) + w-[380px] width
// (components/voice/voice-assistant.tsx's docked <aside>) — one shared
// constant so a page's own reflow and the panel's real footprint can
// never drift apart.
export const VOICE_DOCK_GUTTER_PX = 404;

// Live-review fix — single source of truth for "is the JARVIS panel
// currently docked (reflowing the page), right now," read independently
// by the panel itself (voice-assistant.tsx, to decide aside vs Dialog)
// and by every page that needs to reserve the matching gutter (the
// shared dashboard layout's <main>). Previously each read a DIFFERENT
// partial signal — the dashboard page checked only viewport width, the
// panel checked width + pathname + its own local close toggle — which
// could disagree in a real session (the dashboard kept its gutter
// reserved even after the panel was explicitly closed, since its own
// check never looked at the close toggle at all). One hook, same real
// inputs (assistantOpen/dockClosed already live in the shared voice
// store), called wherever needed — no new synced state required.
export function useVoiceDockState() {
  const pathname = usePathname();
  const open = useVoiceStore((s) => s.assistantOpen);
  const dockClosed = useVoiceStore((s) => s.dockClosed);
  const isDockWidth = useMediaQuery(VOICE_DOCK_WIDTH_QUERY);
  // /dashboard keeps its original Part B behavior — docked open by
  // default at this width, unless explicitly closed. Every other page
  // only docks once the user has actually opened the assistant
  // (floating button, wake word, etc.) — docking there is additive,
  // never automatic, since those pages never promised a default-open
  // panel.
  const wantsOpen = pathname === "/dashboard" ? !dockClosed : open;
  const isDocked = isDockWidth && wantsOpen;
  return { isDocked, isDockWidth, dockClosed, pathname };
}
