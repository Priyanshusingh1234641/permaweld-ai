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
          <main className="flex-1 overflow-y-auto p-6">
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
