// Local admin setup CLI — for Priyanshu to perform account/person setup or
// data corrections directly (seeding test data, fixing a bad record) WITHOUT
// ever minting a JWT for a real user. Every audit entry this script writes
// uses one hardcoded actor below — it can never be impersonated via a flag,
// because the whole point of this script is that signing a token for
// "Demo Person 02" (or anyone else) to drive the real admin API is exactly the
// mistake this script replaces. See seq 44-59 in the audit log for why.
import bcrypt from "bcrypt";
import { createUser, deleteUser, loadUsers, resetUserPassword, setUserActive, UserRecord } from "../src/auth/users";
import { addPerson, getPerson, listPeople, removePerson, updatePerson } from "../src/auth/people";
import { issueBypassCode } from "../src/auth/loginBypass";
import { recordAudit } from "../src/services/auditLog";

const ACTOR = "system (Priyanshu)";

function usage(): never {
  console.error(
    [
      "Usage: ts-node scripts/adminSetup.ts <command> [args]",
      "",
      "  list-users",
      "  list-people <username>",
      "  create-user <username> <password> <name> <role> <desk>",
      "  delete-user <username>",
      "  add-person <username> <name> [email]",
      "  remove-person <username> <personId>",
      "  update-person <username> <personId> [--name=X] [--email=Y]",
      "  set-password <username> <password>",
      "  set-active <username> <true|false>",
      "  issue-login-bypass <username> <personId>",
      "  audit <action> <detailsJson>",
    ].join("\n")
  );
  process.exit(1);
}

export async function run(argv: string[]) {
  const [command, ...args] = argv;

  switch (command) {
    case "list-users": {
      const users = loadUsers();
      for (const [username, u] of Object.entries(users)) {
        console.log(`${username}\trole=${u.role}\tname=${u.name}\tactive=${u.active !== false}\tpeople=${(u.people ?? []).length}`);
      }
      break;
    }

    case "list-people": {
      const [username] = args;
      if (!username) usage();
      for (const p of listPeople(username)) console.log(`${p.id}\t${p.name}\t${p.email ?? ""}`);
      break;
    }

    case "create-user": {
      const [username, password, name, role, desk] = args;
      if (!username || !password || !name || !role || !desk) usage();
      const hash = await bcrypt.hash(password, 12);
      const record: UserRecord = { password: hash, role, name, desk, hashAlg: "bcrypt", needsReset: false };
      createUser(username, record);
      await recordAudit(ACTOR, "user.created", { target_username: username, target_role: role });
      console.log(`Created user ${username}.`);
      break;
    }

    case "delete-user": {
      const [username] = args;
      if (!username) usage();
      deleteUser(username);
      await recordAudit(ACTOR, "user.deleted", { target_username: username });
      console.log(`Deleted user ${username}.`);
      break;
    }

    case "add-person": {
      const [username, name, email] = args;
      if (!username || !name) usage();
      const person = addPerson(username, name, email || undefined);
      await recordAudit(ACTOR, "person.added", { target_username: username, person_id: person.id, person_name: name });
      console.log(`Added person ${person.id} (${name}) to ${username}.`);
      break;
    }

    case "remove-person": {
      const [username, personId] = args;
      if (!username || !personId) usage();
      const removed = removePerson(username, personId);
      if (!removed) {
        console.error(`No such person ${personId} on ${username}.`);
        process.exitCode = 1;
        return;
      }
      await recordAudit(ACTOR, "person.removed", { target_username: username, person_id: personId });
      console.log(`Removed person ${personId} from ${username}.`);
      break;
    }

    case "update-person": {
      const [username, personId, ...flags] = args;
      if (!username || !personId) usage();
      const patch: { name?: string; email?: string } = {};
      for (const flag of flags) {
        if (flag.startsWith("--name=")) patch.name = flag.slice("--name=".length);
        else if (flag.startsWith("--email=")) patch.email = flag.slice("--email=".length);
      }
      const updated = updatePerson(username, personId, patch);
      if (!updated) {
        console.error(`No such person ${personId} on ${username}.`);
        process.exitCode = 1;
        return;
      }
      await recordAudit(ACTOR, "person.updated", { target_username: username, person_id: personId, ...patch });
      console.log(`Updated person ${personId} on ${username}.`);
      break;
    }

    // Owner request, 2026-11-26 — for toggling a dedicated test account
    // (e.g. test_qa) active ONLY for the duration of a read-only
    // verification check, then back to inactive immediately after. Never
    // logs the password itself — only confirmation that it changed.
    case "set-password": {
      const [username, password] = args;
      if (!username || !password) usage();
      const hash = await bcrypt.hash(password, 12);
      resetUserPassword(username, hash);
      await recordAudit(ACTOR, "user.password_reset", { target_username: username });
      console.log(`Password updated for ${username}.`);
      break;
    }

    case "set-active": {
      const [username, activeStr] = args;
      if (!username || (activeStr !== "true" && activeStr !== "false")) usage();
      const active = activeStr === "true";
      setUserActive(username, active);
      await recordAudit(ACTOR, "user.active_changed", { target_username: username, active });
      console.log(`${username} is now ${active ? "active" : "inactive"}.`);
      break;
    }

    // Break-glass, added 2026-12-04 — the ONLY existing way to issue a
    // login-bypass code is POST /users/:username/people/:personId/
    // login-bypass, which is requireMd: if EVERY md person is locked out
    // of the OTP step (code undeliverable, every device trust expired,
    // whatever the cause), none of them can reach that endpoint either —
    // a real bootstrap gap. This calls the exact same issueBypassCode()
    // the HTTP route calls, just from a local server console instead of
    // an authenticated session, since running this script already
    // requires the same direct-server-access trust level as editing
    // .env or running set-password above. Prints the plaintext code
    // ONCE to this terminal — never written to any file or logged
    // anywhere else; use it immediately at the normal login screen's
    // code-entry step (15-minute expiry, single-use, same as the admin
    // UI's own issuance).
    case "issue-login-bypass": {
      const [username, personId] = args;
      if (!username || !personId) usage();
      const person = getPerson(username, personId);
      if (!person) {
        console.error(`No such person ${personId} on ${username}.`);
        process.exitCode = 1;
        return;
      }
      const { code, expiresAt } = await issueBypassCode(username, personId);
      await recordAudit(ACTOR, "person.login_bypass_issued", { target_username: username, person_id: personId, person_name: person.name, via: "cli_break_glass" });
      console.log(`One-time login code for ${person.name} (${username}): ${code}`);
      console.log(`Expires at: ${new Date(expiresAt).toISOString()} — use it now at the normal login screen.`);
      break;
    }

    case "audit": {
      const [action, detailsJson] = args;
      if (!action) usage();
      const details = detailsJson ? JSON.parse(detailsJson) : {};
      await recordAudit(ACTOR, action, details);
      console.log(`Recorded audit entry: ${action}`);
      break;
    }

    default:
      usage();
  }
}

if (require.main === module) {
  run(process.argv.slice(2)).catch((err) => {
    console.error(err);
    process.exit(1);
  });
}
