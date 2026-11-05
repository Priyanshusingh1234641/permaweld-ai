import { AuthGuard } from "@/components/shared/auth-guard";
import { Sidebar } from "@/components/layout/sidebar";
import { TopBar } from "@/components/layout/topbar";
import { CommandBar } from "@/components/layout/command-bar";
import { DashboardMain } from "@/components/layout/dashboard-main";
import { VoiceAssistant } from "@/components/voice/voice-assistant";
import { VoiceWelcome } from "@/components/voice/voice-welcome";
import { MorningBriefingAnnouncer } from "@/components/voice/morning-briefing-announcer";

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return (
    <AuthGuard>
      <div className="flex h-screen bg-background">
        <Sidebar />
        <div className="flex min-w-0 flex-1 flex-col">
          <TopBar />
          {/* Visual review pass — VoiceCommandButton (components/voice/
              voice-command-button.tsx) is a viewport-fixed circle at
              bottom-6 right-6 (56px, 24px inset), rendered globally by
              <VoiceAssistant/> below on every route. Without extra bottom
              clearance here, scrolling a page to its end could leave its
              last card sitting directly underneath that fixed button. */}
          {/* MASTER TASK v2, Part A.1 — the reference's single warm-grey
              canvas (--dashboard-canvas), now painted here directly so it
              fills the whole content area edge-to-edge on every route
              regardless of a given page's own content height — not a
              per-page opt-in class any more (see globals.css). Live-
              review fix — also reserves the docked JARVIS panel's own
              gutter here (see DashboardMain), so every route reflows
              correctly, not just the one page that used to do this
              itself. */}
          <DashboardMain>{children}</DashboardMain>
        </div>
      </div>
      <CommandBar />
      <VoiceAssistant />
      <VoiceWelcome />
      <MorningBriefingAnnouncer />
    </AuthGuard>
  );
}
