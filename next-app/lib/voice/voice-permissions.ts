import type { Role } from "@/types/auth";
import type { VoiceIntent, VoicePermissionResult } from "@/types/voice";

// Smart Features Phase 6 — voice permission check. This is NOT a parallel
// permission system: `intent.roles` is always one of lib/domain/roles.ts's
// existing exported arrays (see command-intents.ts), the exact same arrays
// RequireRole uses to gate the destination page and that
// tests/role-permissions.test.ts already verifies against the real
// backend requireRole() calls. This function only evaluates
// `allow.includes(role)` — byte-for-byte what RequireRole itself checks —
// so a voice "allowed" can never diverge from what clicking the page link
// would have allowed. The backend's own requireRole() remains the actual
// authorization boundary regardless of this check, unchanged.
export function checkVoicePermission(intent: VoiceIntent, role: Role | undefined): VoicePermissionResult {
  if (!role) {
    return { allowed: false, deniedMessage: "You need to be signed in to use voice commands." };
  }
  if (intent.roles.length === 0 || intent.roles.includes(role)) {
    return { allowed: true };
  }
  return {
    allowed: false,
    deniedMessage: `You don't have permission to access ${intent.label}.`,
  };
}
