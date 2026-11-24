import crypto from "crypto";
import { getUser, updateUser, UserRecord } from "./users";
import { signDeviceToken, verifyDeviceToken } from "./jwt";

export interface TrustedDevice {
  id: string;
  tokenHash: string;
  label: string;
  createdAt: string;
  lastUsedAt: string;
  expiresAt: string;
}

const DEVICE_TTL_MS = 30 * 24 * 60 * 60 * 1000;

function hashToken(token: string): string {
  return crypto.createHash("sha256").update(token).digest("hex");
}

// Mints a brand-new trusted device for `username` — called once, right
// after a successful /verify-code in new_device mode. The raw token is
// returned for the caller to set as a cookie; only its hash is ever
// persisted, mirroring every password/code hash in this app.
export function issueDeviceTrust(username: string, label: string): string {
  const deviceId = crypto.randomUUID();
  const token = signDeviceToken(username, deviceId);
  const user = getUser(username);
  const now = new Date();
  const device: TrustedDevice = {
    id: deviceId,
    tokenHash: hashToken(token),
    label,
    createdAt: now.toISOString(),
    lastUsedAt: now.toISOString(),
    expiresAt: new Date(now.getTime() + DEVICE_TTL_MS).toISOString(),
  };
  const devices = [...(user?.trustedDevices ?? []), device];
  updateUser(username, { trustedDevices: devices });
  return token;
}

// Checked by /login before deciding whether a code is required at all
// (new_device mode only). A device is trusted only if the cookie's JWT
// signature/expiry/purpose are valid AND its exact id+hash still appears,
// unexpired, on the user's own record — letting md revoke one device
// (or resetUserPassword()/setUserActive(false) revoke all of them)
// without waiting for the JWT's own 30-day expiry.
export function isTrustedDevice(username: string, token: string | undefined): boolean {
  if (!token) return false;
  let claims: { username: string; deviceId: string };
  try {
    claims = verifyDeviceToken(token);
  } catch {
    return false;
  }
  if (claims.username !== username) return false;

  const user = getUser(username);
  const devices = user?.trustedDevices ?? [];
  const device = devices.find((d) => d.id === claims.deviceId);
  if (!device) return false;
  if (device.tokenHash !== hashToken(token)) return false;
  if (new Date(device.expiresAt).getTime() <= Date.now()) return false;

  const updated = devices.map((d) => (d.id === device.id ? { ...d, lastUsedAt: new Date().toISOString() } : d));
  updateUser(username, { trustedDevices: updated });
  return true;
}

// md-visible listing — never the tokenHash itself, same "never expose
// the hash" posture every password hash in this app already follows.
export function listDevices(username: string): Omit<TrustedDevice, "tokenHash">[] {
  const devices = getUser(username)?.trustedDevices ?? [];
  return devices.map(({ tokenHash, ...safe }) => safe);
}

// Returns false if the device didn't exist — admin.routes.ts turns that
// into a 404, never a silent no-op success.
export function revokeDevice(username: string, deviceId: string): boolean {
  const user = getUser(username);
  const devices = user?.trustedDevices ?? [];
  if (!devices.some((d) => d.id === deviceId)) return false;
  updateUser(username, { trustedDevices: devices.filter((d) => d.id !== deviceId) });
  return true;
}

export function revokeAllDevices(username: string): void {
  updateUser(username, { trustedDevices: [] });
}
