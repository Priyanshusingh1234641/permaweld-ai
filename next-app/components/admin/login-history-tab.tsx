"use client";
import * as React from "react";
import { nativeSelectClass } from "@/components/shared/form-field";
import { Button } from "@/components/ui/button";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { useClearLoginHistoryMutation, useLoginHistory } from "@/hooks/use-admin";
import type { LoginHistoryRow } from "@/types/admin";
import { downloadBlob } from "@/lib/utils/download";

function downloadCsv(rows: LoginHistoryRow[]) {
  const cols: (keyof LoginHistoryRow)[] = ["date", "time", "username", "name", "role", "status"];
  const csv = [cols.join(","), ...rows.map((r) => cols.map((c) => `"${String(r[c] ?? "").replace(/"/g, '""')}"`).join(","))].join("\n");
  downloadBlob(new Blob([csv], { type: "text/csv" }), "login_history.csv");
}

// Port of web/src/pages/Admin.tsx's LoginHistoryTab — same filters, CSV
// export, and destructive "Clear All History" (confirm preserved).
export function LoginHistoryTab() {
  const { data, isLoading, isError, refetch } = useLoginHistory();
  const clearHistory = useClearLoginHistoryMutation();
  const [userFilter, setUserFilter] = React.useState("All");
  const [statusFilter, setStatusFilter] = React.useState("All");
  const [showN, setShowN] = React.useState("50");

  async function handleClear() {
    if (!window.confirm("Clear all login history? This cannot be undone.")) return;
    await clearHistory.mutateAsync();
  }

  if (isLoading) return <SectionSkeleton rows={6} />;
  if (isError || !data) return <ErrorState description="Could not load login history." onRetry={() => refetch()} />;

  const history = data.history;
  const usersList = ["All", ...Array.from(new Set(history.map((h) => h.username))).sort()];
  let filtered = history;
  if (userFilter !== "All") filtered = filtered.filter((h) => h.username === userFilter);
  if (statusFilter !== "All") filtered = filtered.filter((h) => h.status === statusFilter);
  const shown = showN === "All" ? filtered : filtered.slice(0, Number(showN));

  const totalLogins = history.filter((h) => h.status === "success").length;
  const failedLogins = history.filter((h) => h.status === "failed").length;
  const uniqueUsers = new Set(history.map((h) => h.username)).size;
  const failedRecent = history.slice(0, 20).filter((h) => h.status === "failed").length;

  // Per-person breakdown ("usage report") — multi-person accounts mean
  // `name` is the PERSON who actually logged in (not the shared account),
  // so this is a real per-person count, not just per-account. Only
  // successful logins are counted — a failed password attempt happens
  // before any person is chosen, so its `name` is still the account's own
  // shared name, not a specific person's.
  const loginsByPerson = Array.from(
    history.filter((h) => h.status === "success").reduce((counts, h) => counts.set(h.name, (counts.get(h.name) ?? 0) + 1), new Map<string, number>())
  ).sort((a, b) => b[1] - a[1]);

  return (
    <div>
      {failedRecent >= 3 && (
        <div className="mb-4 rounded-[var(--radius-control)] border border-danger/50 bg-danger-soft px-4 py-2.5 text-sm text-foreground">
          Warning: {failedRecent} failed login attempts in the last 20 records!
        </div>
      )}

      <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-[var(--radius-control)] border border-border bg-surface p-3 text-sm shadow-sm">
          Total Logins: <b className="tabular-nums text-foreground">{totalLogins}</b>
        </div>
        <div className="rounded-[var(--radius-control)] border border-border bg-surface p-3 text-sm shadow-sm">
          Failed Attempts: <b className={`tabular-nums ${failedLogins > 0 ? "text-danger" : "text-foreground"}`}>{failedLogins}</b>
        </div>
        <div className="rounded-[var(--radius-control)] border border-border bg-surface p-3 text-sm shadow-sm">
          Unique Users: <b className="tabular-nums text-foreground">{uniqueUsers}</b>
        </div>
        <div className="rounded-[var(--radius-control)] border border-border bg-surface p-3 text-sm shadow-sm">
          Total Records: <b className="tabular-nums text-foreground">{history.length}</b>
        </div>
      </div>

      {loginsByPerson.length > 0 && (
        <div className="mb-4 rounded-[var(--radius-control)] border border-border bg-surface p-3 text-sm shadow-sm">
          <p className="mb-2 text-xs font-medium text-muted-foreground">Logins by person</p>
          <div className="flex flex-wrap gap-2">
            {loginsByPerson.map(([name, count]) => (
              <span key={name} className="rounded-full bg-surface-muted px-2.5 py-1 text-xs text-foreground">
                {name} <b className="tabular-nums">{count}</b>
              </span>
            ))}
          </div>
        </div>
      )}

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <select className={`${nativeSelectClass} w-auto`} value={userFilter} onChange={(e) => setUserFilter(e.target.value)}>
          {usersList.map((u) => (
            <option key={u}>{u}</option>
          ))}
        </select>
        <select className={`${nativeSelectClass} w-auto`} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option>All</option>
          <option value="success">success</option>
          <option value="failed">failed</option>
        </select>
        <select className={`${nativeSelectClass} w-auto`} value={showN} onChange={(e) => setShowN(e.target.value)}>
          {["25", "50", "100", "200", "All"].map((n) => (
            <option key={n}>{n}</option>
          ))}
        </select>
        <Button size="sm" variant="outline" onClick={() => downloadCsv(shown)}>
          Download CSV
        </Button>
        <Button size="sm" variant="destructive" onClick={handleClear} disabled={clearHistory.isPending}>
          Clear All History
        </Button>
      </div>

      <p className="mb-2 text-xs text-muted-foreground">
        Showing {shown.length} of {filtered.length} filtered records
      </p>

      <div className="overflow-x-auto rounded-[var(--radius-card)] border border-border">
        <table className="w-full text-left text-xs">
          <thead className="bg-surface-muted">
            <tr>
              <th className="px-3 py-2 text-muted-foreground">Date</th>
              <th className="px-3 py-2 text-muted-foreground">Time</th>
              <th className="px-3 py-2 text-muted-foreground">Username</th>
              <th className="px-3 py-2 text-muted-foreground">Name</th>
              <th className="px-3 py-2 text-muted-foreground">Role</th>
              <th className="px-3 py-2 text-muted-foreground">Status</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((h, i) => (
              <tr key={i} className="border-t border-border">
                <td className="px-3 py-1.5 text-foreground">{h.date}</td>
                <td className="px-3 py-1.5 text-foreground">{h.time}</td>
                <td className="px-3 py-1.5 text-foreground">{h.username}</td>
                <td className="px-3 py-1.5 text-foreground">{h.name}</td>
                <td className="px-3 py-1.5 text-foreground">{h.role}</td>
                <td className={`px-3 py-1.5 ${h.status === "success" ? "text-success" : "text-danger"}`}>{h.status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
