"use client";
import { useQuery } from "@tanstack/react-query";
import { getAlertHistory } from "@/lib/api/alert-history";

// Smart Features Phase 9. Every role can call this — the backend itself
// decides which categories come back (agent_core/alerts/
// alert_lifecycle_service.py::list_lifecycle_for_role), exactly mirroring
// how the Alert Center's own per-category `enabled` gating works, just
// enforced server-side here since there is only one combined endpoint.
export function useAlertHistory() {
  return useQuery({ queryKey: ["alert-history"], queryFn: getAlertHistory, staleTime: 60_000 });
}
