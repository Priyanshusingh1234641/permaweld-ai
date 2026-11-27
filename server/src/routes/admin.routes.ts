import bcrypt from "bcrypt";
import { Router } from "express";
import rateLimit from "express-rate-limit";
import { z } from "zod";
import { createUser, deleteUser, loadUsers, renameUser, resetUserPassword, setUserActive, updateUser } from "../auth/users";
import { addPerson, getPerson, removePerson, updatePerson } from "../auth/people";
import { issueBypassCode } from "../auth/loginBypass";
import { clearHistory, getHistory } from "../auth/loginHistory";
import { listDevices, revokeAllDevices, revokeDevice } from "../auth/trustedDevices";
import { requireAuth, requireMd } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { recordAudit as recordAdminAudit } from "../services/auditLog";

const router = Router();
router.use(requireAuth);

// Admin-issued one-time login bypass (owner request, 2026-11-27) — a
// route-specific limiter, same style as app.ts's own loginLimiter, since
// this is a sensitive action worth capping independently of the global
// /api limiter even though it's already md-gated below.
const loginBypassLimiter = rateLimit({
  windowMs: 15 * 60 * 1000,
  limit: 10,
  message: { error: "Too many bypass codes requested — try again later" },
});

// Only the MD role can manage other users / view login history / clear it.
// requireMd is the shared middleware/auth.ts implementation (Phase 14, Part 4
// — consolidated from 4 identical duplicate copies).

router.get("/users", requireMd, (_req, res) => {
  const users = loadUsers();
  const safe = Object.fromEntries(
    Object.entries(users).map(([username, u]) => [
      username,
      {
        role: u.role,
        name: u.name,
        desk: u.desk,
        people: (u.people ?? []).map((p) => ({ id: p.id, name: p.name, email: p.email ?? "" })),
        active: u.active !== false,
      },
    ])
  );
  res.json({ users: safe });
});

const addUserSchema = z.object({
  username: z.string().min(1),
  password: z.string().min(8),
  name: z.string().min(1),
  role: z.string().min(1),
  desk: z.string().min(1),
});

router.post("/users", requireMd, validate(addUserSchema), async (req, res, next) => {
  try {
    const body = req.body as z.infer<typeof addUserSchema>;
    const hash = await bcrypt.hash(body.password, 12);
    createUser(body.username, {
      password: hash, role: body.role, name: body.name, desk: body.desk,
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
});

router.put("/users/:username", requireMd, validate(editUserSchema), async (req, res, next) => {
  try {
    const { username } = req.params;
    const { newUsername, ...patch } = req.body as z.infer<typeof editUserSchema>;
    updateUser(username, patch);
    if (newUsername && newUsername !== username) renameUser(username, newUsername);
    res.json({ status: "ok" });
  } catch (err) {
    next(err);
  }
});

// Multi-person accounts — each account's own list of real people, each
// with an optional email (the ONLY address a login code is ever sent to
// for THAT person; auth.routes.ts's /login never uses a shared/account
// address). md-only, audited.
// Empty string means "no email set yet" — allowed alongside a real
// address, not just .email(), matching the prior email-field convention.
const emailField = z.union([z.string().email(), z.literal("")]);

const addPersonSchema = z.object({ name: z.string().min(1), email: emailField.optional() });

router.post("/users/:username/people", requireMd, validate(addPersonSchema), async (req, res) => {
  const { username } = req.params;
  if (!loadUsers()[username]) return res.status(404).json({ error: "User not found" });
  const { name, email } = req.body as z.infer<typeof addPersonSchema>;
  const person = addPerson(username, name, email);
  await recordAdminAudit(req.user!.name, "person.added", { target_username: username, person_id: person.id, person_name: name });
  res.json({ person: { id: person.id, name: person.name, email: person.email ?? "" } });
});

const updatePersonSchema = z.object({ name: z.string().min(1).optional(), email: emailField.optional() });

router.put("/users/:username/people/:personId", requireMd, validate(updatePersonSchema), async (req, res) => {
  const { username, personId } = req.params;
  const before = getPerson(username, personId);
  if (!before) return res.status(404).json({ error: "Person not found" });
  const patch = req.body as z.infer<typeof updatePersonSchema>;
  const updated = updatePerson(username, personId, patch)!;
  // Diff-only-when-changed, mirroring the prior user.email_changed
  // convention — a no-op edit (e.g. only the name field submitted,
  // unchanged) doesn't spam the audit log.
  if ((patch.name !== undefined && patch.name !== before.name) || (patch.email !== undefined && patch.email !== (before.email ?? ""))) {
    await recordAdminAudit(req.user!.name, "person.updated", {
      target_username: username,
      person_id: personId,
      old_name: before.name,
      new_name: updated.name,
      old_email: before.email ?? "",
      new_email: updated.email ?? "",
    });
  }
  res.json({ person: { id: updated.id, name: updated.name, email: updated.email ?? "" } });
});

router.delete("/users/:username/people/:personId", requireMd, async (req, res) => {
  const { username, personId } = req.params;
  const person = getPerson(username, personId);
  if (!person) return res.status(404).json({ error: "Person not found" });
  removePerson(username, personId);
  await recordAdminAudit(req.user!.name, "person.removed", { target_username: username, person_id: personId, person_name: person.name });
  res.json({ status: "ok" });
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
  await recordAdminAudit(req.user!.name, "user.deleted", { target_username: username, target_role: target.role });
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
  await recordAdminAudit(req.user!.name, active ? "user.enabled" : "user.disabled", { target_username: username, target_role: target.role });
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
    await recordAdminAudit(req.user!.name, "user.password_reset", { target_username: username });
    res.json({ status: "ok" });
  } catch (err) {
    next(err);
  }
});

// Trusted devices (LOGIN_EMAIL_CODE_MODE=new_device) — per PERSON, md-
// visible and revocable. Never exposes a device's token hash (listDevices
// already strips it); revoking one simply removes it from that person's
// record, so its cookie (if still held by a browser) stops passing
// trustedDevices.ts's isTrustedDevice() check on that person's very next
// login, without affecting any OTHER device (that person's, or anyone
// else's on the same shared account) already trusted.
router.get("/users/:username/people/:personId/devices", requireMd, (req, res) => {
  const { username, personId } = req.params;
  if (!getPerson(username, personId)) return res.status(404).json({ error: "Person not found" });
  res.json({ devices: listDevices(username, personId) });
});

router.delete("/users/:username/people/:personId/devices/:deviceId", requireMd, async (req, res) => {
  const { username, personId, deviceId } = req.params;
  if (!getPerson(username, personId)) return res.status(404).json({ error: "Person not found" });
  if (!revokeDevice(username, personId, deviceId)) return res.status(404).json({ error: "Device not found" });
  await recordAdminAudit(req.user!.name, "person.device_revoked", { target_username: username, person_id: personId, device_id: deviceId });
  res.json({ status: "ok" });
});

router.post("/users/:username/people/:personId/devices/revoke-all", requireMd, async (req, res) => {
  const { username, personId } = req.params;
  if (!getPerson(username, personId)) return res.status(404).json({ error: "Person not found" });
  revokeAllDevices(username, personId);
  await recordAdminAudit(req.user!.name, "person.devices_revoked_all", { target_username: username, person_id: personId });
  res.json({ status: "ok" });
});

// Admin-issued one-time login bypass (server/src/auth/loginBypass.ts) —
// md-only, rate-limited. Generates a fresh 15-minute single-use code for
// this one person and returns its plaintext exactly once, here, for the
// md user to share by phone — never persisted or logged in plaintext
// anywhere. Audited with who issued it, for whom, and when — never the
// code itself.
router.post("/users/:username/people/:personId/login-bypass", loginBypassLimiter, requireMd, async (req, res) => {
  const { username, personId } = req.params;
  const person = getPerson(username, personId);
  if (!person) return res.status(404).json({ error: "Person not found" });
  const { code, expiresAt } = await issueBypassCode(username, personId);
  await recordAdminAudit(req.user!.name, "person.login_bypass_issued", { target_username: username, person_id: personId, person_name: person.name });
  res.json({ code, expiresAt });
});

router.get("/login-history", requireMd, (_req, res) => {
  res.json({ history: getHistory().slice().reverse() });
});

router.delete("/login-history", requireMd, (_req, res) => {
  clearHistory();
  res.json({ status: "ok" });
});

export default router;
