import bcrypt from "bcrypt";
import crypto from "crypto";
import fs from "fs";
import path from "path";

// md backup recovery codes — one-time use, hashed at rest. Lets an md log
// in without an email-delivered code (e.g. their own mailbox is
// unreachable) while LOGIN_EMAIL_CODE_MODE requires one. Same flat-JSON-
// file convention as otp_codes.json/users.json.
const RECOVERY_CODES_FILE = path.resolve(__dirname, "../../../recovery_codes.json");

const CODE_COUNT = 10;
const BCRYPT_COST = 10;
// 10 hex chars, grouped for readability — long enough to be visually and
// structurally distinct from a 6-digit OTP, so /verify-code (auth.routes.ts)
// can tell the two apart by shape alone.
const CODE_LENGTH = 10;

interface RecoveryCodeStore {
  [username: string]: string[]; // bcrypt hashes, unused codes only
}

function loadStore(): RecoveryCodeStore {
  if (!fs.existsSync(RECOVERY_CODES_FILE)) return {};
  try {
    return JSON.parse(fs.readFileSync(RECOVERY_CODES_FILE, "utf-8"));
  } catch {
    return {};
  }
}

function saveStore(store: RecoveryCodeStore): void {
  fs.writeFileSync(RECOVERY_CODES_FILE, JSON.stringify(store, null, 2), "utf-8");
}

function generateOneCode(): string {
  return crypto.randomBytes(Math.ceil(CODE_LENGTH / 2)).toString("hex").slice(0, CODE_LENGTH);
}

// A recovery code looks nothing like a 6-digit OTP — used by
// routes/auth.routes.ts's /verify-code to pick which verifier to call
// without the caller having to say which kind it's submitting.
export function looksLikeRecoveryCode(code: string): boolean {
  return /^[0-9a-f]{10}$/i.test(code.trim());
}

// Generating a fresh batch REPLACES any existing unused codes for this
// user outright (never appends) — the plaintext is returned exactly
// once, here, and never retrievable again.
export async function generateRecoveryCodes(username: string): Promise<string[]> {
  const codes = Array.from({ length: CODE_COUNT }, generateOneCode);
  const hashes = await Promise.all(codes.map((code) => bcrypt.hash(code, BCRYPT_COST)));
  const store = loadStore();
  store[username] = hashes;
  saveStore(store);
  return codes;
}

// Consumes the matching code on success (one-time use) — returns false
// without modifying anything on a miss, same shape as
// trustedDevices.ts's revokeDevice().
export async function consumeRecoveryCode(username: string, code: string): Promise<boolean> {
  const store = loadStore();
  const hashes = store[username] ?? [];
  for (const hash of hashes) {
    if (await bcrypt.compare(code, hash)) {
      store[username] = hashes.filter((h) => h !== hash);
      saveStore(store);
      return true;
    }
  }
  return false;
}

export function remainingRecoveryCodeCount(username: string): number {
  return (loadStore()[username] ?? []).length;
}
