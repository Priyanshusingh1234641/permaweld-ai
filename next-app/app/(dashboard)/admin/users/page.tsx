"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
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
  );
}

export default function AdminUsersPage() {
  return (
    <RequireRole allow={ADMIN_ROLES}>
      <AdminUsersContent />
    </RequireRole>
  );
}
