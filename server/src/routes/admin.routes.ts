import bcrypt from "bcrypt";
import { Router } from "express";
import { z } from "zod";
import { createUser, deleteUser, loadUsers, renameUser, updateUser } from "../auth/users";
import { clearHistory, getHistory } from "../auth/loginHistory";
import { requireAuth, requireMd } from "../middleware/auth";
import { validate } from "../middleware/validate";

const router = Router();
router.use(requireAuth);

// Only the MD role can manage other users / view login history / clear it.
// requireMd is the shared middleware/auth.ts implementation (Phase 14, Part 4
// — consolidated from 4 identical duplicate copies).

router.get("/users", requireMd, (_req, res) => {
  const users = loadUsers();
  const safe = Object.fromEntries(
    Object.entries(users).map(([username, u]) => [username, { role: u.role, name: u.name, desk: u.desk }])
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

router.put("/users/:username", requireMd, validate(editUserSchema), (req, res, next) => {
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

router.delete("/users/:username", requireMd, (req, res) => {
  const { username } = req.params;
  if (username === req.user?.username) return res.status(400).json({ error: "Cannot delete yourself" });
  deleteUser(username);
  res.json({ status: "ok" });
});

const resetPasswordSchema = z.object({ newPassword: z.string().min(8) });

router.post("/users/:username/reset-password", requireMd, validate(resetPasswordSchema), async (req, res, next) => {
  try {
    const { username } = req.params;
    const { newPassword } = req.body as z.infer<typeof resetPasswordSchema>;
    const hash = await bcrypt.hash(newPassword, 12);
    updateUser(username, { password: hash, hashAlg: "bcrypt", needsReset: false });
    res.json({ status: "ok" });
  } catch (err) {
    next(err);
  }
});

router.get("/login-history", requireMd, (_req, res) => {
  res.json({ history: getHistory().slice().reverse() });
});

router.delete("/login-history", requireMd, (_req, res) => {
  clearHistory();
  res.json({ status: "ok" });
});

export default router;
