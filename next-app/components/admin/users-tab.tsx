"use client";
import * as React from "react";
import { FormStatus, nativeSelectClass, type SaveStatus } from "@/components/shared/form-field";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter, DialogClose } from "@/components/ui/dialog";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { useAdminUserMutations, useAdminUsers, useDeviceMutations, useDevices, useLoginBypassMutation, usePeopleMutations } from "@/hooks/use-admin";
import { useAuthStore } from "@/stores/auth-store";
import { ROLE_LABELS, type AdminUserRow, type EditUserFormState, type NewUserFormState, type PersonRow } from "@/types/admin";
import { describeError } from "@/lib/utils/error";
import { generateRecoveryCodes } from "@/lib/api/auth";

// md backup recovery codes — self-service only (an md generates their OWN
// codes; server/src/routes/auth.routes.ts's /recovery-codes/generate is
// requireRole("md") but has no concept of "for which user" beyond the
// caller themself). Shown exactly once per generation, never retrievable
// again — the same one-time-reveal idea DeleteUserDialog's confirmation
// step borrows structure from, not styling.
function RecoveryCodesDialog() {
  const [open, setOpen] = React.useState(false);
  const [codes, setCodes] = React.useState<string[] | null>(null);
  const [pending, setPending] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  async function handleGenerate() {
    setPending(true);
    setError(null);
    try {
      const res = await generateRecoveryCodes();
      setCodes(res.codes);
    } catch (err) {
      setError(describeError(err).description);
    } finally {
      setPending(false);
    }
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) {
          setCodes(null);
          setError(null);
        }
      }}
    >
      <Button size="sm" variant="outline" onClick={() => setOpen(true)}>
        Recovery codes
      </Button>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Backup recovery codes</DialogTitle>
          <DialogDescription>
            {codes
              ? "Save these now — they are shown only this once. Any previously generated codes stop working."
              : "Generates 10 one-time codes you can use to sign in instead of an emailed login code. Generating a new batch replaces any existing unused codes."}
          </DialogDescription>
        </DialogHeader>
        {codes && (
          <ul className="grid grid-cols-2 gap-1 rounded-[var(--radius-control)] border border-border bg-accent-soft/40 p-3 font-mono text-sm">
            {codes.map((code) => (
              <li key={code}>{code}</li>
            ))}
          </ul>
        )}
        {error && <p className="text-sm text-danger">{error}</p>}
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="outline">Close</Button>
          </DialogClose>
          {!codes && (
            <Button disabled={pending} onClick={handleGenerate}>
              {pending ? "Generating…" : "Generate codes"}
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

// Trusted devices (LOGIN_EMAIL_CODE_MODE=new_device) — per PERSON, md-only
// view + revoke. Opened from a person's own row inside PeopleDialog below,
// not once per account — a shared login's people each get their own trust.
// Structurally mirrors DeleteUserDialog below (open state + a focused list
// of one person's own data), not its destructive-confirmation styling.
function DevicesDialog({ username, personId, personName }: { username: string; personId: string; personName: string }) {
  const [open, setOpen] = React.useState(false);
  const { data, isLoading, isError } = useDevices(open ? username : null, open ? personId : null);
  const { revoke, revokeAll } = useDeviceMutations(username, personId);

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <Button size="sm" variant="outline" onClick={() => setOpen(true)}>
        Devices
      </Button>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Trusted devices — {personName}</DialogTitle>
          <DialogDescription>
            Devices that skip the login code under LOGIN_EMAIL_CODE_MODE=new_device for THIS person only. Revoking
            one requires that device to pass the code again on its next login.
          </DialogDescription>
        </DialogHeader>
        {isLoading && <p className="text-sm text-muted-foreground">Loading…</p>}
        {isError && <p className="text-sm text-danger">Could not load devices.</p>}
        {data && data.devices.length === 0 && <p className="text-sm text-muted-foreground">No trusted devices.</p>}
        {data && data.devices.length > 0 && (
          <div className="space-y-2">
            {data.devices.map((d) => (
              <div key={d.id} className="flex items-center justify-between gap-2 rounded-[var(--radius-control)] border border-border p-2 text-sm">
                <div>
                  <div className="font-medium text-foreground">{d.label}</div>
                  <div className="text-xs text-muted-foreground">
                    Last used {new Date(d.lastUsedAt).toLocaleString()} — expires {new Date(d.expiresAt).toLocaleDateString()}
                  </div>
                </div>
                <Button size="sm" variant="outline" disabled={revoke.isPending} onClick={() => revoke.mutate(d.id)}>
                  Revoke
                </Button>
              </div>
            ))}
          </div>
        )}
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="outline">Close</Button>
          </DialogClose>
          {data && data.devices.length > 0 && (
            <Button variant="destructive" disabled={revokeAll.isPending} onClick={() => revokeAll.mutate()}>
              Revoke all
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

// Admin-issued one-time login bypass (owner request, 2026-11-27) — a
// 15-minute single-use code for THIS person, for md to share by phone
// when they're stuck (e.g. a desk terminal with no personal email access
// handy, or an undeliverable login code). Using it lets them complete
// login once and trusts that device. Mirrors RecoveryCodesDialog's own
// "shown exactly once, never retrievable again" structure.
function LoginBypassDialog({ username, personId, personName }: { username: string; personId: string; personName: string }) {
  const [open, setOpen] = React.useState(false);
  const [result, setResult] = React.useState<{ code: string; expiresAt: number } | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const { issue } = useLoginBypassMutation(username, personId);

  async function handleIssue() {
    setError(null);
    try {
      const res = await issue.mutateAsync();
      setResult(res);
    } catch (err) {
      setError(describeError(err).description);
    }
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) {
          setResult(null);
          setError(null);
        }
      }}
    >
      <Button size="sm" variant="outline" onClick={() => setOpen(true)}>
        Login bypass
      </Button>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>One-time login bypass — {personName}</DialogTitle>
          <DialogDescription>
            {result
              ? "Share this code with them by phone now. It is shown only this once, works one time, and expires in 15 minutes."
              : "Creates a single-use code that lets this person complete login once without an emailed code, then trusts their device. Use this when they cannot check their email right now."}
          </DialogDescription>
        </DialogHeader>
        {result && (
          <div className="rounded-[var(--radius-control)] border border-border bg-accent-soft/40 p-3 text-center">
            <div className="font-mono text-2xl font-semibold tracking-widest text-foreground">{result.code}</div>
            <div className="mt-1 text-xs text-muted-foreground">Expires at {new Date(result.expiresAt).toLocaleTimeString()}</div>
          </div>
        )}
        {error && <p className="text-sm text-danger">{error}</p>}
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="outline">Close</Button>
          </DialogClose>
          {!result && (
            <Button disabled={issue.isPending} onClick={handleIssue}>
              {issue.isPending ? "Generating…" : "Generate code"}
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

// Multi-person accounts — each account's own list of real people, each
// with an optional email (the ONLY address a login code is ever sent to
// for THAT person). md-only add/remove, each audited server-side
// (admin.routes.ts). One dialog per account row, replacing the single
// account-level email field a prior pass added.
function PeopleDialog({ username, people }: { username: string; people: PersonRow[] }) {
  const [open, setOpen] = React.useState(false);
  const [newName, setNewName] = React.useState("");
  const [newEmail, setNewEmail] = React.useState("");
  const [error, setError] = React.useState<string | null>(null);
  const { add, remove } = usePeopleMutations(username);

  async function handleAdd(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await add.mutateAsync({ name: newName, email: newEmail || undefined });
      setNewName("");
      setNewEmail("");
    } catch (err) {
      setError(describeError(err).description);
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <Button size="sm" variant="outline" onClick={() => setOpen(true)}>
        People {people.length > 0 ? `(${people.length})` : ""}
      </Button>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>People — {username}</DialogTitle>
          <DialogDescription>
            Everyone who logs in as &quot;{username}&quot;. A login code is sent only to the specific person chosen
            at sign-in, never a shared address.
          </DialogDescription>
        </DialogHeader>
        {people.length === 0 && <p className="text-sm text-muted-foreground">No people added yet.</p>}
        <div className="space-y-2">
          {people.map((p) => (
            <div key={p.id} className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-control)] border border-border p-2 text-sm">
              <div>
                <div className="font-medium text-foreground">{p.name}</div>
                <div className="text-xs text-muted-foreground">{p.email || "No email set yet"}</div>
              </div>
              <div className="flex gap-2">
                <DevicesDialog username={username} personId={p.id} personName={p.name} />
                <LoginBypassDialog username={username} personId={p.id} personName={p.name} />
                <Button size="sm" variant="destructive" disabled={remove.isPending} onClick={() => remove.mutate(p.id)}>
                  Remove
                </Button>
              </div>
            </div>
          ))}
        </div>
        <form onSubmit={handleAdd} className="flex flex-wrap items-end gap-2 border-t border-border pt-3">
          <Input placeholder="Name" value={newName} onChange={(e) => setNewName(e.target.value)} className="w-32" />
          <Input type="email" placeholder="Email (optional)" value={newEmail} onChange={(e) => setNewEmail(e.target.value)} className="w-48" />
          <Button type="submit" size="sm" disabled={add.isPending || !newName.trim()}>
            {add.isPending ? "Adding…" : "Add person"}
          </Button>
        </form>
        {error && <p className="text-sm text-danger">{error}</p>}
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="outline">Close</Button>
          </DialogClose>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function emptyNewUser(): NewUserFormState {
  return { username: "", password: "", name: "", role: "desk1", desk: "" };
}

// The real backend rule — server/src/routes/admin.routes.ts's own
// `resetPasswordSchema` (`z.string().min(8)`), also reused by `addUserSchema`
// for a brand-new user's own password. One constant, not two numbers that
// could silently drift apart.
const PASSWORD_MIN_LENGTH = 8;

function passwordRuleError(password: string): string | null {
  if (password.length === 0) return null;
  if (password.length < PASSWORD_MIN_LENGTH) {
    return `Password must be at least ${PASSWORD_MIN_LENGTH} characters (currently ${password.length}).`;
  }
  return null;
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

// Delete is irreversible and, for an MD account, can genuinely lock the
// whole team out of user management — a plain yes/no confirm() is too
// easy to click through without reading. Requires typing the exact
// username before "Confirm delete" enables, the same friction a real
// destructive-action dialog elsewhere in this app would use. The two
// hard rules (never yourself, never the last md) are enforced for real
// server-side (server/src/routes/admin.routes.ts) — this dialog disables
// the trigger button itself for the same two cases as defense in depth,
// and still surfaces the backend's own error if either check is ever
// reached with stale client state (e.g. another admin deleted the
// second-to-last md moments earlier).
function DeleteUserDialog({ username, disabledReason, onConfirm }: { username: string; disabledReason: string | null; onConfirm: () => Promise<unknown> }) {
  const [open, setOpen] = React.useState(false);
  const [typed, setTyped] = React.useState("");
  const [error, setError] = React.useState<string | null>(null);
  const [pending, setPending] = React.useState(false);

  async function handleConfirm() {
    setError(null);
    setPending(true);
    try {
      await onConfirm();
      setOpen(false);
    } catch (err) {
      setError(describeError(err).description);
    } finally {
      setPending(false);
    }
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) {
          setTyped("");
          setError(null);
        }
      }}
    >
      <Button
        size="sm"
        variant="destructive"
        disabled={Boolean(disabledReason)}
        title={disabledReason ?? "Delete this user"}
        onClick={() => setOpen(true)}
      >
        Delete
      </Button>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Delete user &quot;{username}&quot;?</DialogTitle>
          <DialogDescription>
            This permanently removes their account and login access. To confirm, type the username{" "}
            <span className="font-mono font-semibold text-foreground">{username}</span> exactly below.
          </DialogDescription>
        </DialogHeader>
        <Input
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
          placeholder={username}
          autoComplete="off"
          autoFocus
        />
        {error && <p className="mt-2 text-sm text-danger">{error}</p>}
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button variant="destructive" onClick={handleConfirm} disabled={typed !== username || pending}>
            {pending ? "Deleting…" : "Confirm delete"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

// Port of web/src/pages/Admin.tsx's UsersTab — full user CRUD +
// password reset, exactly as the legacy page. Every write is a real,
// live action against users.json.
export function UsersTab() {
  const { data, isLoading, isError, refetch } = useAdminUsers();
  const { add, remove, resetPassword, setActive } = useAdminUserMutations();
  const currentUsername = useAuthStore((s) => s.user?.username);
  const [newUser, setNewUser] = React.useState<NewUserFormState>(emptyNewUser);
  const [resetTarget, setResetTarget] = React.useState<string | null>(null);
  const [editTarget, setEditTarget] = React.useState<string | null>(null);
  const [newPassword, setNewPassword] = React.useState("");
  const [resetError, setResetError] = React.useState<string | null>(null);
  const [status, setStatus] = React.useState<SaveStatus>(null);

  const mdCount = data ? Object.values(data.users).filter((u) => u.role === "md").length : 0;
  // RBAC audit fix (2026-11-19, Fix 2) — scoped to ACTIVE md users only,
  // matching admin.routes.ts's own POST /users/:username/active guard
  // exactly (an already-disabled md doesn't count as the one remaining
  // admin). Deliberately a separate count from mdCount above, which
  // delete's own, unrelated guard still uses unchanged.
  const activeMdCount = data ? Object.values(data.users).filter((u) => u.role === "md" && u.active).length : 0;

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

  // Never yourself, never the last md — enforced for real in
  // server/src/routes/admin.routes.ts; this is the client-side mirror so
  // the Delete button is disabled (with an explanation) before a request
  // is even sent, not just rejected after the fact.
  function deleteDisabledReason(username: string, role: string): string | null {
    if (username === currentUsername) return "You cannot delete your own account.";
    if (role === "md" && mdCount <= 1) return "Cannot delete the last MD user.";
    return null;
  }

  // RBAC audit fix (2026-11-19, Fix 2) — same mirroring convention as
  // deleteDisabledReason() above, for the new reversible Disable action.
  // Only ever applies to the DISABLE direction — re-enabling a user is
  // never blocked.
  function disableDisabledReason(username: string, role: string): string | null {
    if (username === currentUsername) return "You cannot disable your own account.";
    if (role === "md" && activeMdCount <= 1) return "Cannot disable the last active MD user.";
    return null;
  }

  async function handleToggleActive(username: string, nextActive: boolean) {
    try {
      await setActive.mutateAsync({ username, active: nextActive });
      setStatus({ type: "success", text: `${username} ${nextActive ? "enabled" : "disabled"}` });
    } catch (err) {
      setStatus({ type: "error", text: describeError(err).description });
    }
  }

  async function handleResetPassword(username: string) {
    setResetError(null);
    try {
      await resetPassword.mutateAsync({ username, newPassword });
      setStatus({ type: "success", text: `Password reset for ${username}` });
      setResetTarget(null);
      setNewPassword("");
    } catch (err) {
      setResetError(describeError(err).description);
    }
  }

  if (isLoading) return <SectionSkeleton rows={5} />;
  if (isError || !data) return <ErrorState description="Could not load users." onRetry={() => refetch()} />;

  const passwordError = passwordRuleError(newPassword);
  const resetDisabled = resetPassword.isPending || newPassword.length < PASSWORD_MIN_LENGTH;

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
                {!u.active && (
                  <span className="rounded-full bg-danger/10 px-2 py-0.5 text-xs font-medium text-danger">Disabled</span>
                )}{" "}
                <span className="text-muted-foreground">
                  — {u.name} ({ROLE_LABELS[u.role] ?? u.role}, {u.desk})
                </span>
              </div>
              <div className="flex flex-wrap items-start gap-2">
                {resetTarget === username ? (
                  <div className="flex flex-col gap-1">
                    <div className="flex items-center gap-2">
                      <Input
                        type="password"
                        placeholder="New password"
                        className="w-40"
                        value={newPassword}
                        onChange={(e) => {
                          setNewPassword(e.target.value);
                          setResetError(null);
                        }}
                        autoFocus
                      />
                      <Button size="sm" variant="outline" onClick={() => handleResetPassword(username)} disabled={resetDisabled}>
                        {resetPassword.isPending ? "Saving…" : "Save"}
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => {
                          setResetTarget(null);
                          setNewPassword("");
                          setResetError(null);
                        }}
                      >
                        Cancel
                      </Button>
                    </div>
                    {/* The real rule — server/src/routes/admin.routes.ts's
                        resetPasswordSchema — always visible here, not
                        just on failure: this is the bug fix (Save stayed
                        disabled with no explanation at all before). */}
                    <p className="text-xs text-muted-foreground">Minimum {PASSWORD_MIN_LENGTH} characters.</p>
                    {passwordError && <p className="text-xs text-danger">{passwordError}</p>}
                    {resetError && <p className="text-xs text-danger">{resetError}</p>}
                  </div>
                ) : (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      setResetTarget(username);
                      setNewPassword("");
                      setResetError(null);
                    }}
                  >
                    Reset Password
                  </Button>
                )}
                <Button size="sm" variant="outline" onClick={() => setEditTarget(username)}>
                  Edit
                </Button>
                <PeopleDialog username={username} people={u.people} />
                {username === currentUsername && u.role === "md" && <RecoveryCodesDialog />}
                <Button
                  size="sm"
                  variant="outline"
                  title={u.active ? disableDisabledReason(username, u.role) ?? "Disable this user" : "Re-enable this user"}
                  disabled={(u.active && Boolean(disableDisabledReason(username, u.role))) || setActive.isPending}
                  onClick={() => handleToggleActive(username, !u.active)}
                >
                  {u.active ? "Disable" : "Enable"}
                </Button>
                <DeleteUserDialog
                  username={username}
                  disabledReason={deleteDisabledReason(username, u.role)}
                  onConfirm={() => remove.mutateAsync(username)}
                />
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
