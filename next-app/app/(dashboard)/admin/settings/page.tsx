"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { ADMIN_ROLES } from "@/lib/domain/roles";
import { WhatsAppTab } from "@/components/settings/whatsapp-tab";
import { EmailTab } from "@/components/settings/email-tab";
import { ScheduleTab } from "@/components/settings/schedule-tab";

// Port of web/src/pages/Settings.tsx — md-only (custom requireMd() checks
// on server/src/routes/settings.routes.ts, server/src/routes/scheduler.routes.ts).
function SettingsContent() {
  usePageHeader("Settings", "WhatsApp, email, and scheduled job configuration");

  return (
    // UI-match pass (app-wide rollout, batch 5) — same `.ai-workspace`
    // token scope as the other named pages. Purely a token-cascade
    // change; every tab's config logic below is untouched.
    <div className="ai-workspace rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <Tabs defaultValue="whatsapp">
        <TabsList>
          <TabsTrigger value="whatsapp">WhatsApp</TabsTrigger>
          <TabsTrigger value="email">Email</TabsTrigger>
          <TabsTrigger value="schedule">Scheduled Jobs</TabsTrigger>
        </TabsList>
        <TabsContent value="whatsapp">
          <WhatsAppTab />
        </TabsContent>
        <TabsContent value="email">
          <EmailTab />
        </TabsContent>
        <TabsContent value="schedule">
          <ScheduleTab />
        </TabsContent>
      </Tabs>
    </div>
  );
}

export default function SettingsPage() {
  return (
    <RequireRole allow={ADMIN_ROLES}>
      <SettingsContent />
    </RequireRole>
  );
}
