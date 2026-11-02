import { AuthGuard } from "@/components/shared/auth-guard";
import { Sidebar } from "@/components/layout/sidebar";
import { TopBar } from "@/components/layout/topbar";
import { CommandBar } from "@/components/layout/command-bar";
import { VoiceAssistant } from "@/components/voice/voice-assistant";
import { VoiceWelcome } from "@/components/voice/voice-welcome";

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
              per-page opt-in class any more (see globals.css). */}
          <main className="flex-1 overflow-y-auto bg-[var(--dashboard-canvas)] p-6 pb-24">
            <div className="mx-auto max-w-[1600px] animate-page-in">{children}</div>
          </main>
        </div>
      </div>
      <CommandBar />
      <VoiceAssistant />
      <VoiceWelcome />
    </AuthGuard>
  );
}
