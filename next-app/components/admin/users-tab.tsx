"use client";
import * as React from "react";
import { FormStatus, nativeSelectClass, type SaveStatus } from "@/components/shared/form-field";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { useAdminUserMutations, useAdminUsers } from "@/hooks/use-admin";
import { ROLE_LABELS, type AdminUserRow, type EditUserFormState, type NewUserFormState } from "@/types/admin";
import { describeError } from "@/lib/utils/error";

function emptyNewUser(): NewUserFormState {
  return { username: "", password: "", name: "", role: "desk1", desk: "" };
}

// Port of web/src/pages/Admin.tsx's EditUserRow — inline edit form for one
// user row.
function EditUserRow({ username, user, onDone }: { username: string; user: AdminUserRow; onDone: () => void }) {
  const [form, setForm] = React.useState<EditUserFormState>({ newUsername: username, name: user.name, role: user.role, desk: user.desk });
  const { edit } = useAdminUserMutations();
  const [error, setError] = React.useState("");

  async function handleSave() {
    setError("");
    try {
      await edit.mutateAsync({ username, patch: form });
      onDone();
    } catch {
      setError("Save failed — check the username is not already taken");
    }
  }

  return (
    <div className="rounded-[var(--radius-control)] border border-primary/30 bg-accent-soft/40 p-3">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Input placeholder="Username" value={form.newUsername} onChange={(e) => setForm({ ...form, newUsername: e.target.value })} />
        <Input placeholder="Full Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
        <select className={nativeSelectClass} value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
          {Object.entries(ROLE_LABELS).map(([r, label]) => (
            <option key={r} value={r}>
              {label}
            </option>
          ))}
        </select>
        <Input placeholder="Desk" value={form.desk} onChange={(e) => setForm({ ...form, desk: e.target.value })} />
      </div>
      <div className="mt-2 flex gap-2">
        <Button size="sm" onClick={handleSave} disabled={edit.isPending}>
          {edit.isPending ? "Saving…" : "Save Changes"}
        </Button>
        <Button size="sm" variant="outline" onClick={onDone}>
          Cancel
        </Button>
      </div>
      {error && <p className="mt-2 text-xs text-danger">{error}</p>}
    </div>
  );
}

// Port of web/src/pages/Admin.tsx's UsersTab — full user CRUD +
// password reset, exactly as the legacy page. Every write is a real,
// live action against users.json.
export function UsersTab() {
  const { data, isLoading, isError, refetch } = useAdminUsers();
  const { add, remove, resetPassword } = useAdminUserMutations();
  const [newUser, setNewUser] = React.useState<NewUserFormState>(emptyNewUser);
  const [resetTarget, setResetTarget] = React.useState<string | null>(null);
  const [editTarget, setEditTarget] = React.useState<string | null>(null);
  const [newPassword, setNewPassword] = React.useState("");
  const [status, setStatus] = React.useState<SaveStatus>(null);

  async function handleAdd(e: React.FormEvent) {
    e.preventDefault();
    try {
      await add.mutateAsync(newUser);
      setStatus({ type: "success", text: `User ${newUser.username} added` });
      setNewUser(emptyNewUser());
    } catch (err) {
      setStatus({ type: "error", text: describeError(err).description });
    }
  }

  async function handleDelete(username: string) {
    if (!window.confirm(`Delete user ${username}?`)) return;
    await remove.mutateAsync(username);
  }

  async function handleResetPassword(username: string) {
    await resetPassword.mutateAsync({ username, newPassword });
    setStatus({ type: "success", text: `Password reset for ${username}` });
    setResetTarget(null);
    setNewPassword("");
  }

  if (isLoading) return <SectionSkeleton rows={5} />;
  if (isError || !data) return <ErrorState description="Could not load users." onRetry={() => refetch()} />;

  return (
    <div>
      <h3 className="font-display mb-2 text-sm font-semibold text-foreground">All Users</h3>
      <div className="mb-6 space-y-2">
        {Object.entries(data.users).map(([username, u]) =>
          editTarget === username ? (
            <EditUserRow key={username} username={username} user={u} onDone={() => setEditTarget(null)} />
          ) : (
            <div key={username} className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-control)] border border-border p-3 text-sm">
              <div>
                <b className="text-foreground">{username}</b>{" "}
                <span className="text-muted-foreground">
                  — {u.name} ({ROLE_LABELS[u.role] ?? u.role}, {u.desk})
                </span>
              </div>
              <div className="flex flex-wrap gap-2">
                {resetTarget === username ? (
                  <>
                    <Input type="password" placeholder="New password" className="w-40" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} />
                    <Button size="sm" variant="outline" onClick={() => handleResetPassword(username)} disabled={resetPassword.isPending || newPassword.length < 8}>
                      Save
                    </Button>
                  </>
                ) : (
                  <Button size="sm" variant="outline" onClick={() => setResetTarget(username)}>
                    Reset Password
                  </Button>
                )}
                <Button size="sm" variant="outline" onClick={() => setEditTarget(username)}>
                  Edit
                </Button>
                <Button size="sm" variant="destructive" onClick={() => handleDelete(username)}>
                  Delete
                </Button>
              </div>
            </div>
          )
        )}
      </div>

      <h3 className="font-display mb-2 text-sm font-semibold text-foreground">Add User</h3>
      <form onSubmit={handleAdd} className="grid max-w-xl grid-cols-2 gap-3">
        <Input placeholder="Username" value={newUser.username} onChange={(e) => setNewUser({ ...newUser, username: e.target.value })} />
        <Input type="password" placeholder="Password (min 8 chars)" value={newUser.password} onChange={(e) => setNewUser({ ...newUser, password: e.target.value })} />
        <Input placeholder="Full Name" value={newUser.name} onChange={(e) => setNewUser({ ...newUser, name: e.target.value })} />
        <Input placeholder="Desk" value={newUser.desk} onChange={(e) => setNewUser({ ...newUser, desk: e.target.value })} />
        <select className={nativeSelectClass} value={newUser.role} onChange={(e) => setNewUser({ ...newUser, role: e.target.value })}>
          {Object.entries(ROLE_LABELS).map(([r, label]) => (
            <option key={r} value={r}>
              {label}
            </option>
          ))}
        </select>
        <Button type="submit" disabled={add.isPending}>
          {add.isPending ? "Adding…" : "Add User"}
        </Button>
      </form>
      <FormStatus status={status} />
    </div>
  );
}
