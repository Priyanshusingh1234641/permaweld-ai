"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { acknowledgeAlert, listAcknowledgements } from "@/lib/api/alert-acknowledgements";
import type { AlertCategory } from "@/types/alerts";

// Smart Features Phase 8 Part 3. `enabled` lets a caller skip the fetch
// entirely for a role with no acknowledgeable category visible at all —
// mirroring the same enabled-gating pattern app/(dashboard)/alert-center
// already uses for its other role-scoped queries.
export function useAcknowledgements(enabled = true) {
  return useQuery({ queryKey: ["alert-acknowledgements"], queryFn: listAcknowledgements, enabled, staleTime: 30_000 });
}

export function useAcknowledgeAlertMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ alertId, category, explanation }: { alertId: string; category: AlertCategory; explanation: string }) =>
      acknowledgeAlert(alertId, category, explanation),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["alert-acknowledgements"] }),
  });
}
