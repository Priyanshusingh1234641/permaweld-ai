"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Card, CardContent } from "@/components/ui/card";
import { ADMIN_ROLES } from "@/lib/domain/roles";
import { UsersTab } from "@/components/admin/users-tab";
import { LoginHistoryTab } from "@/components/admin/login-history-tab";
import { BackupTab } from "@/components/admin/backup-tab";

// Port of web/src/pages/Admin.tsx — md-only (custom requireMd() checks on
// server/src/routes/admin.routes.ts and requireRole("md") on
// server/src/routes/backup.routes.ts). Every write (add/edit/delete user,
// password reset, clear history, run backup) is real — none were
// exercised during this migration's own verification.
function AdminUsersContent() {
  usePageHeader("Users", "User accounts, login history, and backups");

  return (
    // UI-match pass (app-wide sweep, batch 17 — final) — same
    // `.ai-workspace` token scope as every other page. Purely a
    // token-cascade change; every write (add/edit/delete user,
    // password reset, clear history, run backup) is untouched and
    // none was exercised during this pass's own verification, same
    // as the original migration's own stated practice above.
    <div className="ai-workspace">
      {/* MASTER TASK v2, Part A.1 — TabsContent itself carries no surface
          styling (components/ui/tabs.tsx), and the page's own old
          bg-background wrapper (removed) used to be the only thing giving
          these tabs a white surface. A real Card now does that job instead
          of a second canvas-coloured wrapper div. */}
      <Card>
        <CardContent className="p-5 sm:p-6">
          <Tabs defaultValue="users">
            <TabsList>
              <TabsTrigger value="users">Users</TabsTrigger>
              <TabsTrigger value="history">Login History</TabsTrigger>
              <TabsTrigger value="backup">Backup</TabsTrigger>
            </TabsList>
            <TabsContent value="users">
              <UsersTab />
            </TabsContent>
            <TabsContent value="history">
              <LoginHistoryTab />
            </TabsContent>
            <TabsContent value="backup">
              <BackupTab />
            </TabsContent>
          </Tabs>
        </CardContent>
      </Card>
    </div>
  );
}

export default function AdminUsersPage() {
  return (
    <RequireRole allow={ADMIN_ROLES}>
      <AdminUsersContent />
    </RequireRole>
  );
}
