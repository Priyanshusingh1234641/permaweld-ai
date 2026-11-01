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
          <main className="flex-1 overflow-y-auto p-6 pb-24">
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
