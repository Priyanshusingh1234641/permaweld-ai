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

// Pages where the panel defaults to docked-open at dock width, unless the
// user has explicitly closed it this session (dockClosed) — every other
// page only docks once the assistant has actually been opened (floating
// button, wake word, header bar, etc.), additive, never automatic.
// Exported so voice-assistant.tsx's own closePanel() can check the exact
// same list when deciding whether "close" means setDockClosed(true) (a
// page-default toggle) or setAssistantOpen(false) (actually closing the
// panel) — one list, never two copies that could drift (the same reason
// this whole hook exists, per the comment below).
export const DEFAULT_OPEN_DOCK_PATHS = ["/dashboard", "/command-deck"];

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
  const wantsOpen = DEFAULT_OPEN_DOCK_PATHS.includes(pathname) ? !dockClosed : open;
  const isDocked = isDockWidth && wantsOpen;
  return { isDocked, isDockWidth, dockClosed, pathname };
}
