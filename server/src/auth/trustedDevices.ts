import crypto from "crypto";
import { getUser, updateUser, PersonRecord } from "./users";
import { signDeviceToken, verifyDeviceToken } from "./jwt";

export type TrustedDevice = NonNullable<PersonRecord["trustedDevices"]>[number];

const DEVICE_TTL_MS = 30 * 24 * 60 * 60 * 1000;

function hashToken(token: string): string {
  return crypto.createHash("sha256").update(token).digest("hex");
}

function getPersonDevices(username: string, personId: string): TrustedDevice[] {
  const person = getUser(username)?.people?.find((p) => p.id === personId);
  return person?.trustedDevices ?? [];
}

// Replaces one person's trustedDevices array in place, leaving every
// other person on the account untouched.
function savePersonDevices(username: string, personId: string, devices: TrustedDevice[]): void {
  const user = getUser(username);
  const people = user?.people ?? [];
  const next = people.map((p) => (p.id === personId ? { ...p, trustedDevices: devices } : p));
  updateUser(username, { people: next });
}

// Mints a brand-new trusted device for one PERSON on `username` — called
// once, right after a successful /verify-code in new_device mode. The raw
// token is returned for the caller to set as a cookie; only its hash is
// ever persisted, mirroring every password/code hash in this app.
export function issueDeviceTrust(username: string, personId: string, label: string): string {
  const deviceId = crypto.randomUUID();
  const token = signDeviceToken(username, personId, deviceId);
  const now = new Date();
  const device: TrustedDevice = {
    id: deviceId,
    tokenHash: hashToken(token),
    label,
    createdAt: now.toISOString(),
    lastUsedAt: now.toISOString(),
    expiresAt: new Date(now.getTime() + DEVICE_TTL_MS).toISOString(),
  };
  savePersonDevices(username, personId, [...getPersonDevices(username, personId), device]);
  return token;
}

// Checked by /login before deciding whether a code is required at all
// (new_device mode only). A device is trusted only if the cookie's JWT
// signature/expiry/purpose are valid AND its exact id+hash still appears,
// unexpired, on THIS PERSON's own record — letting md revoke one device
// (or resetUserPassword()/setUserActive(false) revoke all of a person's)
// without waiting for the JWT's own 30-day expiry. A device trusted for
// one person on a shared login never trusts a DIFFERENT person on the
// same account, even from the same browser/cookie slot.
export function isTrustedDevice(username: string, personId: string | null, token: string | undefined): boolean {
  if (!token || !personId) return false;
  let claims: { username: string; personId: string; deviceId: string };
  try {
    claims = verifyDeviceToken(token);
  } catch {
    return false;
  }
  if (claims.username !== username || claims.personId !== personId) return false;

  const devices = getPersonDevices(username, personId);
  const device = devices.find((d) => d.id === claims.deviceId);
  if (!device) return false;
  if (device.tokenHash !== hashToken(token)) return false;
  if (new Date(device.expiresAt).getTime() <= Date.now()) return false;

  const updated = devices.map((d) => (d.id === device.id ? { ...d, lastUsedAt: new Date().toISOString() } : d));
  savePersonDevices(username, personId, updated);
  return true;
}

// md-visible listing — never the tokenHash itself, same "never expose
// the hash" posture every password hash in this app already follows.
export function listDevices(username: string, personId: string): Omit<TrustedDevice, "tokenHash">[] {
  return getPersonDevices(username, personId).map(({ tokenHash, ...safe }) => safe);
}

// Returns false if the device didn't exist — admin.routes.ts turns that
// into a 404, never a silent no-op success.
export function revokeDevice(username: string, personId: string, deviceId: string): boolean {
  const devices = getPersonDevices(username, personId);
  if (!devices.some((d) => d.id === deviceId)) return false;
  savePersonDevices(username, personId, devices.filter((d) => d.id !== deviceId));
  return true;
}

export function revokeAllDevices(username: string, personId: string): void {
  savePersonDevices(username, personId, []);
}
