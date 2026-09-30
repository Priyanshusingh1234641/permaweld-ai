"use client";
import { Button } from "@/components/ui/button";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { useBackupList, useBackupStats, useRunBackupMutation } from "@/hooks/use-admin";

// Port of web/src/pages/Admin.tsx's BackupTab.
export function BackupTab() {
  const stats = useBackupStats();
  const list = useBackupList();
  const runBackup = useRunBackupMutation();

  if (stats.isLoading || list.isLoading) return <SectionSkeleton rows={4} />;
  if (stats.isError || list.isError || !stats.data || !list.data) {
    return <ErrorState description="Could not load backup information." onRetry={() => { stats.refetch(); list.refetch(); }} />;
  }

  return (
    <div>
      <div className="mb-4 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
        <div className="rounded-[var(--radius-control)] border border-border p-3 text-foreground">
          Total: <b>{stats.data.total_backups}</b>
        </div>
        <div className="rounded-[var(--radius-control)] border border-border p-3 text-foreground">
          Latest: <b>{stats.data.latest_backup}</b>
        </div>
        <div className="rounded-[var(--radius-control)] border border-border p-3 text-foreground">
          Size: <b>{stats.data.total_size_mb} MB</b>
        </div>
        <div className="rounded-[var(--radius-control)] border border-border p-3 text-foreground">
          Manual/Auto: <b>{stats.data.manual_count}/{stats.data.auto_count}</b>
        </div>
      </div>
      <Button onClick={() => runBackup.mutate()} disabled={runBackup.isPending} className="mb-4">
        {runBackup.isPending ? "Running…" : "Run Backup Now"}
      </Button>
      <div className="space-y-2">
        {list.data.backups.map((b) => (
          <div key={b.name} className="rounded-[var(--radius-control)] border border-border p-3 text-sm text-foreground">
            {b.name} — {b.size_kb} KB — {b.date} {b.time} ({b.type})
          </div>
        ))}
      </div>
    </div>
  );
}
