import bcrypt from "bcrypt";
import { Router } from "express";
import { z } from "zod";
import { createUser, deleteUser, loadUsers, renameUser, resetUserPassword, setUserActive, updateUser } from "../auth/users";
import { clearHistory, getHistory } from "../auth/loginHistory";
import { listDevices, revokeAllDevices, revokeDevice } from "../auth/trustedDevices";
import { requireAuth, requireMd } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { recordAudit as recordAdminAudit } from "../services/auditLog";

const router = Router();
router.use(requireAuth);

// Only the MD role can manage other users / view login history / clear it.
// requireMd is the shared middleware/auth.ts implementation (Phase 14, Part 4
// — consolidated from 4 identical duplicate copies).

router.get("/users", requireMd, (_req, res) => {
  const users = loadUsers();
  const safe = Object.fromEntries(
    Object.entries(users).map(([username, u]) => [username, { role: u.role, name: u.name, desk: u.desk, email: u.email ?? "", active: u.active !== false }])
  );
  res.json({ users: safe });
});

// Empty string means "no email set" (never sent as an actual recipient —
// auth.routes.ts's /login treats that as the "no email on file" case),
// so it must be allowed alongside a real address, not just .email().
const emailField = z.union([z.string().email(), z.literal("")]);

const addUserSchema = z.object({
  username: z.string().min(1),
  password: z.string().min(8),
  name: z.string().min(1),
  role: z.string().min(1),
  desk: z.string().min(1),
  email: emailField.optional(),
});

router.post("/users", requireMd, validate(addUserSchema), async (req, res, next) => {
  try {
    const body = req.body as z.infer<typeof addUserSchema>;
    const hash = await bcrypt.hash(body.password, 12);
    createUser(body.username, {
      password: hash, role: body.role, name: body.name, desk: body.desk,
      email: body.email || undefined,
      hashAlg: "bcrypt", needsReset: false,
    });
    res.json({ status: "ok" });
  } catch (err) {
    next(err);
  }
});

const editUserSchema = z.object({
  newUsername: z.string().min(1).optional(),
  name: z.string().min(1).optional(),
  role: z.string().min(1).optional(),
  desk: z.string().min(1).optional(),
  email: emailField.optional(),
});

router.put("/users/:username", requireMd, validate(editUserSchema), async (req, res, next) => {
  try {
    const { username } = req.params;
    const { newUsername, ...patch } = req.body as z.infer<typeof editUserSchema>;
    const before = loadUsers()[username];
    updateUser(username, patch);
    if (newUsername && newUsername !== username) renameUser(username, newUsername);
    // Audited separately from every other field — an md-set email is the
    // one and only address LOGIN_EMAIL_CODE_MODE will ever send this
    // user's login code to (auth.routes.ts's /login), so who changed it
    // and when matters distinctly from a name/desk/role edit.
    if (patch.email !== undefined && patch.email !== (before?.email ?? "")) {
      await recordAdminAudit(req.user!.username, "user.email_changed", {
        target_username: newUsername || username,
        old_email: before?.email ?? "",
        new_email: patch.email,
      });
    }
    res.json({ status: "ok" });
  } catch (err) {
    next(err);
  }
});

router.delete("/users/:username", requireMd, async (req, res) => {
  const { username } = req.params;
  if (username === req.user?.username) return res.status(400).json({ error: "Cannot delete yourself" });

  const users = loadUsers();
  const target = users[username];
  if (!target) return res.status(404).json({ error: "User not found" });

  // Never leave the system with zero md users — that would permanently
  // lock out user management itself (no role can grant md back without
  // one already existing).
  if (target.role === "md") {
    const mdCount = Object.values(users).filter((u) => u.role === "md").length;
    if (mdCount <= 1) return res.status(400).json({ error: "Cannot delete the last MD user" });
  }

  deleteUser(username);
  await recordAdminAudit(req.user!.username, "user.deleted", { target_username: username, target_role: target.role });
  res.json({ status: "ok" });
});

// RBAC audit fix (2026-11-19, Fix 2) — a reversible alternative to delete
// for a user who should temporarily (or indefinitely) lose access without
// losing their account/history. Mirrors delete's own two guard rails
// exactly (never yourself, never the last one) but scoped to ACTIVE md
// users for the second rule — a disabled md user doesn't count as the
// one remaining admin, since they themselves can no longer administer
// anything (see auth/users.ts's setUserActive() and the active checks in
// routes/auth.routes.ts's /login, /reset-password, /refresh, and
// middleware/auth.ts's requireAuth for where this actually takes effect).
const setActiveSchema = z.object({ active: z.boolean() });

router.post("/users/:username/active", requireMd, validate(setActiveSchema), async (req, res) => {
  const { username } = req.params;
  const { active } = req.body as z.infer<typeof setActiveSchema>;

  if (!active && username === req.user?.username) {
    return res.status(400).json({ error: "Cannot disable yourself" });
  }

  const users = loadUsers();
  const target = users[username];
  if (!target) return res.status(404).json({ error: "User not found" });

  if (!active && target.role === "md") {
    const activeMdCount = Object.values(users).filter((u) => u.role === "md" && u.active !== false).length;
    if (activeMdCount <= 1) return res.status(400).json({ error: "Cannot disable the last active MD user" });
  }

  setUserActive(username, active);
  await recordAdminAudit(req.user!.username, active ? "user.enabled" : "user.disabled", { target_username: username, target_role: target.role });
  res.json({ status: "ok" });
});

const resetPasswordSchema = z.object({ newPassword: z.string().min(8) });

router.post("/users/:username/reset-password", requireMd, validate(resetPasswordSchema), async (req, res, next) => {
  try {
    const { username } = req.params;
    const { newPassword } = req.body as z.infer<typeof resetPasswordSchema>;
    const hash = await bcrypt.hash(newPassword, 12);
    // resetUserPassword() is the ONE place a password is ever changed —
    // also bumps tokenVersion, invalidating any refresh token the target
    // user already holds (auth.routes.ts's /refresh checks this). Never
    // the password itself in the audit entry below — only who/what/when.
    resetUserPassword(username, hash);
    await recordAdminAudit(req.user!.username, "user.password_reset", { target_username: username });
    res.json({ status: "ok" });
  } catch (err) {
    next(err);
  }
});

// Trusted devices (LOGIN_EMAIL_CODE_MODE=new_device) — md-visible and
// revocable. Never exposes a device's token hash (listDevices already
// strips it); revoking one simply removes it from the user's record, so
// its cookie (if still held by a browser) stops passing
// trustedDevices.ts's isTrustedDevice() check on the user's very next
// login, without affecting any OTHER device the same user has trusted.
router.get("/users/:username/devices", requireMd, (req, res) => {
  const { username } = req.params;
  if (!loadUsers()[username]) return res.status(404).json({ error: "User not found" });
  res.json({ devices: listDevices(username) });
});

router.delete("/users/:username/devices/:deviceId", requireMd, async (req, res) => {
  const { username, deviceId } = req.params;
  if (!loadUsers()[username]) return res.status(404).json({ error: "User not found" });
  if (!revokeDevice(username, deviceId)) return res.status(404).json({ error: "Device not found" });
  await recordAdminAudit(req.user!.username, "user.device_revoked", { target_username: username, device_id: deviceId });
  res.json({ status: "ok" });
});

router.post("/users/:username/devices/revoke-all", requireMd, async (req, res) => {
  const { username } = req.params;
  if (!loadUsers()[username]) return res.status(404).json({ error: "User not found" });
  revokeAllDevices(username);
  await recordAdminAudit(req.user!.username, "user.devices_revoked_all", { target_username: username });
  res.json({ status: "ok" });
});

router.get("/login-history", requireMd, (_req, res) => {
  res.json({ history: getHistory().slice().reverse() });
});

router.delete("/login-history", requireMd, (_req, res) => {
  clearHistory();
  res.json({ status: "ok" });
});

export default router;
