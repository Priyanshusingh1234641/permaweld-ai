import { beforeEach, describe, expect, it, vi } from "vitest";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Bug-fix verification for /admin/users: (1) the real reset-password rule
// (min 8 chars) is enforced identically here and mirrored by the
// frontend's own helper text/inline error (next-app/components/admin/
// users-tab.tsx); (2) every reset is logged to the hash-chained audit
// log, with the password itself NEVER present in the logged payload;
// (3) delete can never remove the last md user or the caller's own
// account.

const loadUsers = vi.fn();
const getUser = vi.fn();
const deleteUser = vi.fn();
const createUser = vi.fn();
const updateUser = vi.fn();
const renameUser = vi.fn();
const resetUserPassword = vi.fn();
const setUserActive = vi.fn();
const pyClientPost = vi.fn();

vi.mock("../src/auth/users", () => ({
  loadUsers: (...a: unknown[]) => loadUsers(...a),
  getUser: (...a: unknown[]) => getUser(...a),
  deleteUser: (...a: unknown[]) => deleteUser(...a),
  createUser: (...a: unknown[]) => createUser(...a),
  updateUser: (...a: unknown[]) => updateUser(...a),
  renameUser: (...a: unknown[]) => renameUser(...a),
  resetUserPassword: (...a: unknown[]) => resetUserPassword(...a),
  setUserActive: (...a: unknown[]) => setUserActive(...a),
}));

vi.mock("../src/auth/loginHistory", () => ({
  getHistory: vi.fn(() => []),
  clearHistory: vi.fn(),
}));

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: (...a: unknown[]) => pyClientPost(...a), get: vi.fn() },
}));

const issueBypassCode = vi.fn();

vi.mock("../src/auth/loginBypass", () => ({
  issueBypassCode: (...a: unknown[]) => issueBypassCode(...a),
}));

function tokenFor(username: string, role: string) {
  return signAccessToken({ username, role, name: `Test ${username}` });
}

function usersFixture() {
  return {
    md1: { password: "h1", role: "md", name: "MD One", desk: "Office" },
    md2: { password: "h2", role: "md", name: "MD Two", desk: "Office" },
    desk4: { password: "h3", role: "desk4", name: "Desk Four", desk: "Stock", tokenVersion: 1 },
  };
}

async function makeApp() {
  const { default: routes } = await import("../src/routes/admin.routes");
  const { default: express } = await import("express");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  app.use(express.json());
  app.use("/api/admin", routes);
  app.use(errorHandler);
  return app;
}

describe("admin routes — reset-password rule, audit log, delete safety", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientPost.mockResolvedValue({ status: "ok" });
  });

  describe("POST /users/:username/reset-password", () => {
    it("rejects a password under 8 characters with a clean 400, matching the frontend's own rule", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/admin/users/desk4/reset-password")
        .set("Authorization", `Bearer ${tokenFor("md1", "md")}`)
        .send({ newPassword: "short1" }); // 6 chars

      expect(res.status).toBe(400);
      expect(resetUserPassword).not.toHaveBeenCalled();
    });

    it("accepts exactly 8 characters — the real boundary, not 9", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/admin/users/desk4/reset-password")
        .set("Authorization", `Bearer ${tokenFor("md1", "md")}`)
        .send({ newPassword: "exactly8" });

      expect(res.status).toBe(200);
      expect(resetUserPassword).toHaveBeenCalledWith("desk4", expect.any(String));
    });

    it("hashes the password with bcrypt before ever calling resetUserPassword — never the raw password", async () => {
      const app = await makeApp();
      await request(app)
        .post("/api/admin/users/desk4/reset-password")
        .set("Authorization", `Bearer ${tokenFor("md1", "md")}`)
        .send({ newPassword: "myrealpassword" });

      const storedValue = resetUserPassword.mock.calls[0][1];
      expect(storedValue).not.toBe("myrealpassword");
      expect(storedValue).toMatch(/^\$2[aby]\$/); // real bcrypt hash format
    });

    it("writes a real audit log entry recording who/what/when — the password itself never appears anywhere in it", async () => {
      const app = await makeApp();
      await request(app)
        .post("/api/admin/users/desk4/reset-password")
        .set("Authorization", `Bearer ${tokenFor("md1", "md")}`)
        .send({ newPassword: "myrealpassword" });

      expect(pyClientPost).toHaveBeenCalledWith("/audit-log/record?role=md", {
        actor: "Test md1",
        action: "user.password_reset",
        details: { target_username: "desk4" },
      });
      expect(JSON.stringify(pyClientPost.mock.calls[0])).not.toContain("myrealpassword");
    });

    it("a failed audit-log write never blocks or masks the real reset's own success", async () => {
      pyClientPost.mockRejectedValue(new Error("FastAPI unreachable"));
      const app = await makeApp();
      const res = await request(app)
        .post("/api/admin/users/desk4/reset-password")
        .set("Authorization", `Bearer ${tokenFor("md1", "md")}`)
        .send({ newPassword: "myrealpassword" });

      expect(res.status).toBe(200);
      expect(resetUserPassword).toHaveBeenCalled();
    });

    it("returns 403 for a non-md role, never reaching resetUserPassword", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/admin/users/desk4/reset-password")
        .set("Authorization", `Bearer ${tokenFor("desk1", "desk1")}`)
        .send({ newPassword: "somepassword" });

      expect(res.status).toBe(403);
      expect(resetUserPassword).not.toHaveBeenCalled();
    });
  });

  describe("DELETE /users/:username", () => {
    it("refuses to delete the caller's own account", async () => {
      loadUsers.mockReturnValue(usersFixture());
      const app = await makeApp();
      const res = await request(app)
        .delete("/api/admin/users/md1")
        .set("Authorization", `Bearer ${tokenFor("md1", "md")}`);

      expect(res.status).toBe(400);
      expect(res.body).toEqual({ error: "Cannot delete yourself" });
      expect(deleteUser).not.toHaveBeenCalled();
    });

    it("refuses to delete the last remaining md user", async () => {
      loadUsers.mockReturnValue({ md1: { password: "h", role: "md", name: "MD One", desk: "Office" }, desk4: usersFixture().desk4 });
      const app = await makeApp();
      const res = await request(app)
        .delete("/api/admin/users/md1")
        .set("Authorization", `Bearer ${tokenFor("md2", "md")}`); // a different md is doing the deleting

      expect(res.status).toBe(400);
      expect(res.body).toEqual({ error: "Cannot delete the last MD user" });
      expect(deleteUser).not.toHaveBeenCalled();
    });

    it("allows deleting an md user when at least one other md remains", async () => {
      loadUsers.mockReturnValue(usersFixture()); // md1 + md2
      const app = await makeApp();
      const res = await request(app)
        .delete("/api/admin/users/md2")
        .set("Authorization", `Bearer ${tokenFor("md1", "md")}`);

      expect(res.status).toBe(200);
      expect(deleteUser).toHaveBeenCalledWith("md2");
    });

    it("allows deleting a non-md user freely", async () => {
      loadUsers.mockReturnValue(usersFixture());
      const app = await makeApp();
      const res = await request(app)
        .delete("/api/admin/users/desk4")
        .set("Authorization", `Bearer ${tokenFor("md1", "md")}`);

      expect(res.status).toBe(200);
      expect(deleteUser).toHaveBeenCalledWith("desk4");
    });

    it("returns 404 for a user that does not exist, never reaching deleteUser", async () => {
      loadUsers.mockReturnValue(usersFixture());
      const app = await makeApp();
      const res = await request(app)
        .delete("/api/admin/users/not_a_real_user")
        .set("Authorization", `Bearer ${tokenFor("md1", "md")}`);

      expect(res.status).toBe(404);
      expect(deleteUser).not.toHaveBeenCalled();
    });

    it("writes an audit log entry for a real deletion", async () => {
      loadUsers.mockReturnValue(usersFixture());
      const app = await makeApp();
      await request(app).delete("/api/admin/users/desk4").set("Authorization", `Bearer ${tokenFor("md1", "md")}`);

      expect(pyClientPost).toHaveBeenCalledWith("/audit-log/record?role=md", {
        actor: "Test md1",
        action: "user.deleted",
        details: { target_username: "desk4", target_role: "desk4" },
      });
    });

    it("returns 403 for a non-md role, never reaching deleteUser", async () => {
      const app = await makeApp();
      const res = await request(app)
        .delete("/api/admin/users/desk4")
        .set("Authorization", `Bearer ${tokenFor("desk1", "desk1")}`);

      expect(res.status).toBe(403);
      expect(deleteUser).not.toHaveBeenCalled();
    });
  });

  // Multi-person accounts — md-only people CRUD, audited.
  describe("People CRUD", () => {
    function usersWithPeopleFixture() {
      return { ...usersFixture(), desk4: { ...usersFixture().desk4, people: [{ id: "p1", name: "Demo Person 04", email: "manju@permaweld.com" }] } };
    }

    describe("POST /users/:username/people", () => {
      it("adds a person and writes a person.added audit entry", async () => {
        loadUsers.mockReturnValue(usersFixture());
        const app = await makeApp();
        const res = await request(app)
          .post("/api/admin/users/desk4/people")
          .set("Authorization", `Bearer ${tokenFor("md1", "md")}`)
          .send({ name: "Demo Person 04", email: "manju@permaweld.com" });

        expect(res.status).toBe(200);
        expect(res.body.person).toMatchObject({ name: "Demo Person 04", email: "manju@permaweld.com" });
        expect(typeof res.body.person.id).toBe("string");
        expect(updateUser).toHaveBeenCalledWith("desk4", { people: [{ id: expect.any(String), name: "Demo Person 04", email: "manju@permaweld.com" }] });
        expect(pyClientPost).toHaveBeenCalledWith(
          "/audit-log/record?role=md",
          expect.objectContaining({ actor: "Test md1", action: "person.added", details: expect.objectContaining({ target_username: "desk4", person_name: "Demo Person 04" }) })
        );
      });

      it("rejects a malformed email with a clean 400, never reaching updateUser", async () => {
        loadUsers.mockReturnValue(usersFixture());
        const app = await makeApp();
        const res = await request(app)
          .post("/api/admin/users/desk4/people")
          .set("Authorization", `Bearer ${tokenFor("md1", "md")}`)
          .send({ name: "Demo Person 04", email: "not-an-email" });

        expect(res.status).toBe(400);
        expect(updateUser).not.toHaveBeenCalled();
      });

      it("allows adding a person with no email yet", async () => {
        loadUsers.mockReturnValue(usersFixture());
        const app = await makeApp();
        const res = await request(app)
          .post("/api/admin/users/desk4/people")
          .set("Authorization", `Bearer ${tokenFor("md1", "md")}`)
          .send({ name: "Demo Person 04" });

        expect(res.status).toBe(200);
        expect(res.body.person.email).toBe("");
      });

      it("404s for a user that does not exist", async () => {
        loadUsers.mockReturnValue(usersFixture());
        const app = await makeApp();
        const res = await request(app)
          .post("/api/admin/users/not_a_real_user/people")
          .set("Authorization", `Bearer ${tokenFor("md1", "md")}`)
          .send({ name: "Someone" });

        expect(res.status).toBe(404);
        expect(updateUser).not.toHaveBeenCalled();
      });

      it("returns 403 for a non-md role", async () => {
        const app = await makeApp();
        const res = await request(app)
          .post("/api/admin/users/desk4/people")
          .set("Authorization", `Bearer ${tokenFor("desk1", "desk1")}`)
          .send({ name: "Someone" });

        expect(res.status).toBe(403);
        expect(updateUser).not.toHaveBeenCalled();
      });
    });

    describe("PUT /users/:username/people/:personId", () => {
      it("updates a person's email and writes a person.updated audit entry with before/after", async () => {
        loadUsers.mockReturnValue(usersWithPeopleFixture());
        getUser.mockReturnValue(usersWithPeopleFixture().desk4);
        const app = await makeApp();
        const res = await request(app)
          .put("/api/admin/users/desk4/people/p1")
          .set("Authorization", `Bearer ${tokenFor("md1", "md")}`)
          .send({ email: "demo.person04.alt@example.com" });

        expect(res.status).toBe(200);
        expect(res.body.person.email).toBe("demo.person04.alt@example.com");
        expect(pyClientPost).toHaveBeenCalledWith("/audit-log/record?role=md", {
          actor: "Test md1",
          action: "person.updated",
          details: { target_username: "desk4", person_id: "p1", old_name: "Demo Person 04", new_name: "Demo Person 04", old_email: "manju@permaweld.com", new_email: "demo.person04.alt@example.com" },
        });
      });

      it("does NOT write an audit entry for a submitted value equal to the existing one", async () => {
        loadUsers.mockReturnValue(usersWithPeopleFixture());
        getUser.mockReturnValue(usersWithPeopleFixture().desk4);
        const app = await makeApp();
        await request(app)
          .put("/api/admin/users/desk4/people/p1")
          .set("Authorization", `Bearer ${tokenFor("md1", "md")}`)
          .send({ name: "Demo Person 04" });

        expect(pyClientPost).not.toHaveBeenCalledWith("/audit-log/record?role=md", expect.objectContaining({ action: "person.updated" }));
      });

      it("404s for a personId that doesn't exist on that account", async () => {
        loadUsers.mockReturnValue(usersWithPeopleFixture());
        getUser.mockReturnValue(usersWithPeopleFixture().desk4);
        const app = await makeApp();
        const res = await request(app)
          .put("/api/admin/users/desk4/people/not-a-real-person")
          .set("Authorization", `Bearer ${tokenFor("md1", "md")}`)
          .send({ name: "Someone" });

        expect(res.status).toBe(404);
      });

      it("returns 403 for a non-md role", async () => {
        const app = await makeApp();
        const res = await request(app)
          .put("/api/admin/users/desk4/people/p1")
          .set("Authorization", `Bearer ${tokenFor("desk1", "desk1")}`)
          .send({ name: "Someone" });

        expect(res.status).toBe(403);
      });
    });

    describe("DELETE /users/:username/people/:personId", () => {
      it("removes a person and writes a person.removed audit entry", async () => {
        loadUsers.mockReturnValue(usersWithPeopleFixture());
        getUser.mockReturnValue(usersWithPeopleFixture().desk4);
        const app = await makeApp();
        const res = await request(app)
          .delete("/api/admin/users/desk4/people/p1")
          .set("Authorization", `Bearer ${tokenFor("md1", "md")}`);

        expect(res.status).toBe(200);
        expect(updateUser).toHaveBeenCalledWith("desk4", { people: [] });
        expect(pyClientPost).toHaveBeenCalledWith("/audit-log/record?role=md", {
          actor: "Test md1",
          action: "person.removed",
          details: { target_username: "desk4", person_id: "p1", person_name: "Demo Person 04" },
        });
      });

      it("404s for a personId that doesn't exist", async () => {
        loadUsers.mockReturnValue(usersWithPeopleFixture());
        getUser.mockReturnValue(usersWithPeopleFixture().desk4);
        const app = await makeApp();
        const res = await request(app)
          .delete("/api/admin/users/desk4/people/not-a-real-person")
          .set("Authorization", `Bearer ${tokenFor("md1", "md")}`);

        expect(res.status).toBe(404);
        expect(updateUser).not.toHaveBeenCalled();
      });

      it("returns 403 for a non-md role", async () => {
        const app = await makeApp();
        const res = await request(app)
          .delete("/api/admin/users/desk4/people/p1")
          .set("Authorization", `Bearer ${tokenFor("desk1", "desk1")}`);

        expect(res.status).toBe(403);
      });
    });
  });

  // Trusted devices (LOGIN_EMAIL_CODE_MODE=new_device) — per PERSON,
  // md-visible, revocable, never exposing a device's token hash.
  describe("Trusted devices endpoints (per person)", () => {
    function deviceFixture() {
      return { id: "dev-1", tokenHash: "secrethash", label: "Chrome on Windows", createdAt: "2026-01-01T00:00:00.000Z", lastUsedAt: "2026-01-02T00:00:00.000Z", expiresAt: "2026-01-31T00:00:00.000Z" };
    }
    function personFixture(devices: ReturnType<typeof deviceFixture>[] = []) {
      return { id: "p1", name: "Demo Person 04", email: "manju@permaweld.com", trustedDevices: devices };
    }

    describe("GET /users/:username/people/:personId/devices", () => {
      it("lists devices without ever exposing the tokenHash", async () => {
        getUser.mockReturnValue({ ...usersFixture().desk4, people: [personFixture([deviceFixture()])] });
        const app = await makeApp();

        const res = await request(app).get("/api/admin/users/desk4/people/p1/devices").set("Authorization", `Bearer ${tokenFor("md1", "md")}`);

        expect(res.status).toBe(200);
        expect(res.body.devices).toEqual([{ id: "dev-1", label: "Chrome on Windows", createdAt: "2026-01-01T00:00:00.000Z", lastUsedAt: "2026-01-02T00:00:00.000Z", expiresAt: "2026-01-31T00:00:00.000Z" }]);
        expect(JSON.stringify(res.body)).not.toContain("secrethash");
      });

      it("404s for a person that does not exist", async () => {
        getUser.mockReturnValue(usersFixture().desk4);
        const app = await makeApp();

        const res = await request(app).get("/api/admin/users/desk4/people/not-a-real-person/devices").set("Authorization", `Bearer ${tokenFor("md1", "md")}`);

        expect(res.status).toBe(404);
      });

      it("returns 403 for a non-md role", async () => {
        const app = await makeApp();
        const res = await request(app).get("/api/admin/users/desk4/people/p1/devices").set("Authorization", `Bearer ${tokenFor("desk1", "desk1")}`);
        expect(res.status).toBe(403);
      });
    });

    describe("DELETE /users/:username/people/:personId/devices/:deviceId", () => {
      it("revokes one device and writes an audit entry", async () => {
        getUser.mockReturnValue({ ...usersFixture().desk4, people: [personFixture([deviceFixture()])] });
        const app = await makeApp();

        const res = await request(app).delete("/api/admin/users/desk4/people/p1/devices/dev-1").set("Authorization", `Bearer ${tokenFor("md1", "md")}`);

        expect(res.status).toBe(200);
        expect(updateUser).toHaveBeenCalledWith("desk4", { people: [personFixture([])] });
        expect(pyClientPost).toHaveBeenCalledWith("/audit-log/record?role=md", {
          actor: "Test md1",
          action: "person.device_revoked",
          details: { target_username: "desk4", person_id: "p1", device_id: "dev-1" },
        });
      });

      it("404s for a device id that doesn't exist on that person", async () => {
        getUser.mockReturnValue({ ...usersFixture().desk4, people: [personFixture([])] });
        const app = await makeApp();

        const res = await request(app).delete("/api/admin/users/desk4/people/p1/devices/not-a-real-device").set("Authorization", `Bearer ${tokenFor("md1", "md")}`);

        expect(res.status).toBe(404);
        expect(updateUser).not.toHaveBeenCalled();
      });

      it("returns 403 for a non-md role", async () => {
        const app = await makeApp();
        const res = await request(app).delete("/api/admin/users/desk4/people/p1/devices/dev-1").set("Authorization", `Bearer ${tokenFor("desk1", "desk1")}`);
        expect(res.status).toBe(403);
      });
    });

    describe("POST /users/:username/people/:personId/devices/revoke-all", () => {
      it("clears every trusted device for that person and writes an audit entry", async () => {
        getUser.mockReturnValue({ ...usersFixture().desk4, people: [personFixture([deviceFixture()])] });
        const app = await makeApp();

        const res = await request(app).post("/api/admin/users/desk4/people/p1/devices/revoke-all").set("Authorization", `Bearer ${tokenFor("md1", "md")}`);

        expect(res.status).toBe(200);
        expect(updateUser).toHaveBeenCalledWith("desk4", { people: [personFixture([])] });
        expect(pyClientPost).toHaveBeenCalledWith("/audit-log/record?role=md", {
          actor: "Test md1",
          action: "person.devices_revoked_all",
          details: { target_username: "desk4", person_id: "p1" },
        });
      });

      it("404s for a person that does not exist", async () => {
        getUser.mockReturnValue(usersFixture().desk4);
        const app = await makeApp();

        const res = await request(app).post("/api/admin/users/desk4/people/not-a-real-person/devices/revoke-all").set("Authorization", `Bearer ${tokenFor("md1", "md")}`);

        expect(res.status).toBe(404);
        expect(updateUser).not.toHaveBeenCalled();
      });

      it("returns 403 for a non-md role", async () => {
        const app = await makeApp();
        const res = await request(app).post("/api/admin/users/desk4/people/p1/devices/revoke-all").set("Authorization", `Bearer ${tokenFor("desk1", "desk1")}`);
        expect(res.status).toBe(403);
      });
    });

    // Admin-issued one-time login bypass (owner request, 2026-11-27) — md
    // generates a 15-minute single-use code for a specific person, shown
    // once in the response, for sharing by phone. Audited who/for whom/
    // when, never the code. issueBypassCode()'s own hashing/expiry/
    // single-use internals have dedicated unit tests
    // (auth.loginBypass.test.ts) — mocked here.
    describe("POST /users/:username/people/:personId/login-bypass", () => {
      // A fresh module per test, so this route's own rate limiter (a
      // module-level singleton, same pattern as app.ts's loginLimiter)
      // never carries request counts between tests — only the dedicated
      // rate-limit test below deliberately exhausts it within itself.
      beforeEach(() => {
        vi.resetModules();
      });

      it("returns a freshly generated code and expiry exactly once, never persisting or logging the code itself", async () => {
        getUser.mockReturnValue({ ...usersFixture().desk4, people: [personFixture()] });
        issueBypassCode.mockResolvedValue({ code: "482913", expiresAt: 1234567890 });
        const app = await makeApp();

        const res = await request(app)
          .post("/api/admin/users/desk4/people/p1/login-bypass")
          .set("Authorization", `Bearer ${tokenFor("md1", "md")}`);

        expect(res.status).toBe(200);
        expect(res.body).toEqual({ code: "482913", expiresAt: 1234567890 });
        expect(issueBypassCode).toHaveBeenCalledWith("desk4", "p1");
      });

      it("writes an audit entry recording who issued it, for whom, and when — never the code itself", async () => {
        getUser.mockReturnValue({ ...usersFixture().desk4, people: [personFixture()] });
        issueBypassCode.mockResolvedValue({ code: "482913", expiresAt: 1234567890 });
        const app = await makeApp();

        await request(app)
          .post("/api/admin/users/desk4/people/p1/login-bypass")
          .set("Authorization", `Bearer ${tokenFor("md1", "md")}`);

        expect(pyClientPost).toHaveBeenCalledWith("/audit-log/record?role=md", {
          actor: "Test md1",
          action: "person.login_bypass_issued",
          details: { target_username: "desk4", person_id: "p1", person_name: "Demo Person 04" },
        });
        expect(JSON.stringify(pyClientPost.mock.calls[0])).not.toContain("482913");
      });

      it("404s for a person that does not exist, never calling issueBypassCode", async () => {
        getUser.mockReturnValue(usersFixture().desk4);
        const app = await makeApp();

        const res = await request(app)
          .post("/api/admin/users/desk4/people/not-a-real-person/login-bypass")
          .set("Authorization", `Bearer ${tokenFor("md1", "md")}`);

        expect(res.status).toBe(404);
        expect(issueBypassCode).not.toHaveBeenCalled();
      });

      it("returns 403 for a non-md role, never calling issueBypassCode", async () => {
        const app = await makeApp();

        const res = await request(app)
          .post("/api/admin/users/desk4/people/p1/login-bypass")
          .set("Authorization", `Bearer ${tokenFor("desk1", "desk1")}`);

        expect(res.status).toBe(403);
        expect(issueBypassCode).not.toHaveBeenCalled();
      });

      it("rate-limits repeated issuance from the same caller", async () => {
        getUser.mockReturnValue({ ...usersFixture().desk4, people: [personFixture()] });
        issueBypassCode.mockResolvedValue({ code: "482913", expiresAt: 1234567890 });
        const app = await makeApp();
        const token = tokenFor("md1", "md");

        let lastStatus = 0;
        for (let i = 0; i < 11; i++) {
          const res = await request(app)
            .post("/api/admin/users/desk4/people/p1/login-bypass")
            .set("Authorization", `Bearer ${token}`);
          lastStatus = res.status;
        }

        expect(lastStatus).toBe(429);
      });
    });
  });

  describe("GET /users (people projection)", () => {
    it("always sends people as an array, empty when unset", async () => {
      loadUsers.mockReturnValue(usersFixture());
      const app = await makeApp();
      const res = await request(app).get("/api/admin/users").set("Authorization", `Bearer ${tokenFor("md1", "md")}`);

      expect(res.status).toBe(200);
      expect(res.body.users.desk4.people).toEqual([]);
    });

    it("projects each person's id/name/email, never anything else (e.g. trustedDevices)", async () => {
      loadUsers.mockReturnValue({
        desk4: { ...usersFixture().desk4, people: [{ id: "p1", name: "Demo Person 04", email: "manju@permaweld.com", trustedDevices: [{ id: "dev-1", tokenHash: "secret" }] }] },
      });
      const app = await makeApp();
      const res = await request(app).get("/api/admin/users").set("Authorization", `Bearer ${tokenFor("md1", "md")}`);

      expect(res.body.users.desk4.people).toEqual([{ id: "p1", name: "Demo Person 04", email: "manju@permaweld.com" }]);
    });
  });

  // RBAC audit fix (2026-11-19, Fix 2) — Enable/Disable, mirroring
  // delete's own two guard rails (never yourself, never the last one),
  // scoped to ACTIVE md users for the second rule.
  describe("POST /users/:username/active", () => {
    it("disables a non-md user and writes an audit log entry", async () => {
      loadUsers.mockReturnValue(usersFixture());
      const app = await makeApp();
      const res = await request(app)
        .post("/api/admin/users/desk4/active")
        .set("Authorization", `Bearer ${tokenFor("md1", "md")}`)
        .send({ active: false });

      expect(res.status).toBe(200);
      expect(setUserActive).toHaveBeenCalledWith("desk4", false);
      expect(pyClientPost).toHaveBeenCalledWith("/audit-log/record?role=md", {
        actor: "Test md1",
        action: "user.disabled",
        details: { target_username: "desk4", target_role: "desk4" },
      });
    });

    it("re-enables a user", async () => {
      loadUsers.mockReturnValue(usersFixture());
      const app = await makeApp();
      const res = await request(app)
        .post("/api/admin/users/desk4/active")
        .set("Authorization", `Bearer ${tokenFor("md1", "md")}`)
        .send({ active: true });

      expect(res.status).toBe(200);
      expect(setUserActive).toHaveBeenCalledWith("desk4", true);
      expect(pyClientPost).toHaveBeenCalledWith("/audit-log/record?role=md", expect.objectContaining({ action: "user.enabled" }));
    });

    it("refuses to disable the caller's own account", async () => {
      loadUsers.mockReturnValue(usersFixture());
      const app = await makeApp();
      const res = await request(app)
        .post("/api/admin/users/md1/active")
        .set("Authorization", `Bearer ${tokenFor("md1", "md")}`)
        .send({ active: false });

      expect(res.status).toBe(400);
      expect(res.body).toEqual({ error: "Cannot disable yourself" });
      expect(setUserActive).not.toHaveBeenCalled();
    });

    it("allows disabling an md user when at least one other ACTIVE md remains", async () => {
      loadUsers.mockReturnValue(usersFixture()); // md1 + md2, both active
      const app = await makeApp();
      const res = await request(app)
        .post("/api/admin/users/md2/active")
        .set("Authorization", `Bearer ${tokenFor("md1", "md")}`)
        .send({ active: false });

      expect(res.status).toBe(200);
      expect(setUserActive).toHaveBeenCalledWith("md2", false);
    });

    it("refuses to disable the last ACTIVE md user, even when the caller's own stored record is already inactive (a stale-token edge case)", async () => {
      // md_caller still holds a valid (unexpired) access token claiming
      // role "md", but their own stored record was already disabled —
      // the exact gap Fix 3's requireAuth check closes. For THIS guard,
      // what matters is that solo_md is the only currently-active md —
      // disabling them must still be blocked regardless of who's asking.
      loadUsers.mockReturnValue({
        md_caller: { password: "h", role: "md", name: "MD Caller", desk: "Office", active: false },
        solo_md: { password: "h", role: "md", name: "Solo MD", desk: "Office" },
      });
      const app = await makeApp();
      const res = await request(app)
        .post("/api/admin/users/solo_md/active")
        .set("Authorization", `Bearer ${tokenFor("md_caller", "md")}`)
        .send({ active: false });

      expect(res.status).toBe(400);
      expect(res.body).toEqual({ error: "Cannot disable the last active MD user" });
      expect(setUserActive).not.toHaveBeenCalled();
    });

    it("returns 404 for a user that does not exist, never reaching setUserActive", async () => {
      loadUsers.mockReturnValue(usersFixture());
      const app = await makeApp();
      const res = await request(app)
        .post("/api/admin/users/not_a_real_user/active")
        .set("Authorization", `Bearer ${tokenFor("md1", "md")}`)
        .send({ active: false });

      expect(res.status).toBe(404);
      expect(setUserActive).not.toHaveBeenCalled();
    });

    it("returns 403 for a non-md role, never reaching setUserActive", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/admin/users/desk4/active")
        .set("Authorization", `Bearer ${tokenFor("desk1", "desk1")}`)
        .send({ active: false });

      expect(res.status).toBe(403);
      expect(setUserActive).not.toHaveBeenCalled();
    });

    it("rejects a non-boolean active field with a clean 400", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/admin/users/desk4/active")
        .set("Authorization", `Bearer ${tokenFor("md1", "md")}`)
        .send({ active: "false" });

      expect(res.status).toBe(400);
      expect(setUserActive).not.toHaveBeenCalled();
    });
  });
});
