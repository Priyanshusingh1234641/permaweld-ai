import { apiGet } from "./client";
import type { ClientProfileData } from "@/types/client-profile";

// Reuses the identical Express routes web/src/pages/ClientProfile.tsx
// calls (server/src/routes/client.routes.ts) — md-only on the backend.
export function getClientList() {
  return apiGet<{ clients: string[] }>("/api/client/list");
}

export function getClientProfile(name: string) {
  return apiGet<ClientProfileData>(`/api/client/${encodeURIComponent(name)}`);
}
