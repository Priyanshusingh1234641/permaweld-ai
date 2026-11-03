"use client";
import { useVoiceDockState, VOICE_DOCK_GUTTER_PX } from "@/hooks/use-voice-dock-state";

// Live-review fix — the docked JARVIS panel's own content gutter used to
// be reserved per-page (only app/(dashboard)/dashboard/page.tsx did it,
// and even there only from the viewport width, never checking whether the
// panel was actually closed) — meaning every other page's real content
// rendered right underneath the fixed docked panel the moment it opened
// at a wide enough viewport. Lifted here, to the one <main> every
// dashboard-section page already renders inside
// (app/(dashboard)/layout.tsx), driven by the same real, shared signal
// (hooks/use-voice-dock-state.ts) the panel itself uses to decide whether
// it's docked in the first place — so the two can never disagree again.
export function DashboardMain({ children }: { children: React.ReactNode }) {
  const { isDocked } = useVoiceDockState();
  return (
    <main
      className="flex-1 overflow-y-auto bg-[var(--dashboard-canvas)] p-6 pb-24 transition-[padding-right] duration-200"
      style={isDocked ? { paddingRight: VOICE_DOCK_GUTTER_PX } : undefined}
    >
      <div className="mx-auto max-w-[1600px] animate-page-in">{children}</div>
    </main>
  );
}
