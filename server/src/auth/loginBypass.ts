import bcrypt from "bcrypt";
import fs from "fs";
import path from "path";
import { generateCode } from "./otp";

// Admin-issued one-time login bypass (owner request, 2026-11-27) — md
// generates a single-use, 15-minute code for one specific PERSON and
// shares it with them by phone, so a desk user who's stuck (no personal
// email handy, or an undeliverable login code) can complete login once.
// Using it successfully also trusts that device, exactly like a normal
// emailed code (routes/auth.routes.ts's existing new_device block runs
// for every successful /verify-code path, this one included). Single-use,
// bcrypt-hashed at rest, same flat-JSON-file convention as
// otp_codes.json/recovery_codes.json.
const BYPASS_FILE = path.resolve(__dirname, "../../../login_bypass_codes.json");

const BYPASS_TTL_MS = 15 * 60 * 1000;
// Same low-ish cost justification as otp.ts's own BCRYPT_COST — this
// hash is compared on an interactive, human-shared code with its own
// short lifetime, not a real account password.
const BCRYPT_COST = 10;

interface BypassEntry {
  codeHash: string;
  expiresAt: number;
}

// Scoped to one PERSON on one account — never usable by anyone else on
// a shared login, even another person sharing the same username.
function key(username: string, personId: string): string {
  return `${username}::${personId}`;
}

function loadStore(): Record<string, BypassEntry> {
  if (!fs.existsSync(BYPASS_FILE)) return {};
  try {
    return JSON.parse(fs.readFileSync(BYPASS_FILE, "utf-8"));
  } catch {
    return {};
  }
}

function saveStore(store: Record<string, BypassEntry>): void {
  fs.writeFileSync(BYPASS_FILE, JSON.stringify(store, null, 2), "utf-8");
}

// md-only (enforced by admin.routes.ts's requireMd). Issuing a fresh
// code replaces any still-pending one for this same person outright —
// same "a fresh issue is a fresh start" posture otp.ts's issueCode()
// takes. The plaintext code is returned exactly once, here, and never
// persisted or logged anywhere — admin.routes.ts's audit entry for this
// action records only who/for whom/when, never the code itself.
export async function issueBypassCode(username: string, personId: string): Promise<{ code: string; expiresAt: number }> {
  const code = generateCode();
  const store = loadStore();
  const expiresAt = Date.now() + BYPASS_TTL_MS;
  store[key(username, personId)] = { codeHash: await bcrypt.hash(code, BCRYPT_COST), expiresAt };
  saveStore(store);
  return { code, expiresAt };
}

// Existence check only — never consumes, never reveals the code. Lets
// auth.routes.ts's proceedWithPerson() decide whether a person who'd
// otherwise be blocked (no email on file, or whose emailed code just
// failed to send) can still be let through to the code-entry step.
export function hasActiveBypassCode(username: string, personId: string): boolean {
  const entry = loadStore()[key(username, personId)];
  return Boolean(entry && Date.now() <= entry.expiresAt);
}

// Single-use: a correct match deletes the entry immediately, same as
// otp.ts's verifyAttempt() on success. An expired entry is lazily
// cleaned up here too.
export async function consumeBypassCode(username: string, personId: string, code: string): Promise<boolean> {
  const store = loadStore();
  const k = key(username, personId);
  const entry = store[k];
  if (!entry) return false;
  if (Date.now() > entry.expiresAt) {
    delete store[k];
    saveStore(store);
    return false;
  }
  const match = await bcrypt.compare(code, entry.codeHash);
  if (!match) return false;
  delete store[k];
  saveStore(store);
  return true;
}
