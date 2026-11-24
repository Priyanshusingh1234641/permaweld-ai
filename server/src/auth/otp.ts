import bcrypt from "bcrypt";
import crypto from "crypto";
import fs from "fs";
import path from "path";

// Email-code login verification (LOGIN_EMAIL_CODE_MODE) — the pending
// 6-digit code for a login attempt that's passed its password check but
// not yet its second factor. Same flat-JSON-file convention as
// login_history.json/users.json: read fresh, write whole file back.
const OTP_FILE = path.resolve(__dirname, "../../../otp_codes.json");

const CODE_TTL_MS = 10 * 60 * 1000;
const MAX_ATTEMPTS = 5;
const RESEND_COOLDOWN_MS = 60 * 1000;
const RESEND_WINDOW_MS = 60 * 60 * 1000;
const MAX_RESENDS_PER_WINDOW = 3;
// Low-ish cost on purpose: this hash is compared on every verify attempt
// of a flow with its own 5-attempt cap and 10-minute code lifetime — it
// doesn't need the 12-round cost real account passwords use
// (auth/users.ts), just to not be reversible at rest.
const BCRYPT_COST = 10;

interface OtpEntry {
  codeHash: string;
  expiresAt: number;
  attempts: number;
  // Resend throttle — tracked independently of how the code got here (a
  // fresh /login's own first send is never throttled; only an explicit
  // /resend-code call checks and bumps this).
  lastSentAt: number;
  resendCount: number;
  windowStart: number;
}

function loadStore(): Record<string, OtpEntry> {
  if (!fs.existsSync(OTP_FILE)) return {};
  try {
    return JSON.parse(fs.readFileSync(OTP_FILE, "utf-8"));
  } catch {
    return {};
  }
}

function saveStore(store: Record<string, OtpEntry>): void {
  fs.writeFileSync(OTP_FILE, JSON.stringify(store, null, 2), "utf-8");
}

// Cryptographically random, zero-padded — never Math.random().
export function generateCode(): string {
  return crypto.randomInt(0, 1_000_000).toString().padStart(6, "0");
}

// Called once per fresh /login that needs a second factor — never
// throttled here (the login route itself is already rate-limited and
// lockout-guarded; this is a brand-new pending flow, not a resend).
export async function issueCode(username: string, code: string): Promise<void> {
  const store = loadStore();
  const now = Date.now();
  store[username] = {
    codeHash: await bcrypt.hash(code, BCRYPT_COST),
    expiresAt: now + CODE_TTL_MS,
    attempts: 0,
    lastSentAt: now,
    resendCount: 0,
    windowStart: now,
  };
  saveStore(store);
}

export type ResendCheck = { ok: true } | { ok: false; reason: "no_pending_code" | "cooldown" | "rate_limited"; retryAfterSeconds?: number };

export function canResend(username: string): ResendCheck {
  const entry = loadStore()[username];
  if (!entry) return { ok: false, reason: "no_pending_code" };
  const now = Date.now();
  const sinceLastSent = now - entry.lastSentAt;
  if (sinceLastSent < RESEND_COOLDOWN_MS) {
    return { ok: false, reason: "cooldown", retryAfterSeconds: Math.ceil((RESEND_COOLDOWN_MS - sinceLastSent) / 1000) };
  }
  const windowActive = now - entry.windowStart < RESEND_WINDOW_MS;
  if (windowActive && entry.resendCount >= MAX_RESENDS_PER_WINDOW) {
    return { ok: false, reason: "rate_limited", retryAfterSeconds: Math.ceil((entry.windowStart + RESEND_WINDOW_MS - now) / 1000) };
  }
  return { ok: true };
}

// Caller must have already checked canResend(). Keeps the same 10-minute
// expiry/attempt-count semantics as a brand-new code — a resend is a
// fresh code, not an extension of the old one.
export async function resendCode(username: string, code: string): Promise<void> {
  const store = loadStore();
  const now = Date.now();
  const existing = store[username];
  const windowActive = existing && now - existing.windowStart < RESEND_WINDOW_MS;
  store[username] = {
    codeHash: await bcrypt.hash(code, BCRYPT_COST),
    expiresAt: now + CODE_TTL_MS,
    attempts: 0,
    lastSentAt: now,
    resendCount: windowActive ? existing.resendCount + 1 : 1,
    windowStart: windowActive ? existing.windowStart : now,
  };
  saveStore(store);
}

export type VerifyResult = { ok: true } | { ok: false; reason: "no_pending_code" | "expired" | "incorrect" | "too_many_attempts" };

// Exceeding MAX_ATTEMPTS invalidates the pending code outright (spec:
// never locks the whole account over this — the user just has to
// request a fresh code, subject to the resend throttle above).
export async function verifyAttempt(username: string, code: string): Promise<VerifyResult> {
  const store = loadStore();
  const entry = store[username];
  if (!entry) return { ok: false, reason: "no_pending_code" };
  if (Date.now() > entry.expiresAt) {
    delete store[username];
    saveStore(store);
    return { ok: false, reason: "expired" };
  }
  const match = await bcrypt.compare(code, entry.codeHash);
  if (match) {
    delete store[username];
    saveStore(store);
    return { ok: true };
  }
  entry.attempts += 1;
  if (entry.attempts >= MAX_ATTEMPTS) {
    delete store[username];
    saveStore(store);
    return { ok: false, reason: "too_many_attempts" };
  }
  saveStore(store);
  return { ok: false, reason: "incorrect" };
}

export function clearCode(username: string): void {
  const store = loadStore();
  if (store[username]) {
    delete store[username];
    saveStore(store);
  }
}

export function hasPendingCode(username: string): boolean {
  const entry = loadStore()[username];
  return Boolean(entry && Date.now() <= entry.expiresAt);
}
