"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { activateKillSwitch, deactivateKillSwitch, getAutomationStatus } from "@/lib/api/automation";

export function useAutomationStatus() {
  return useQuery({
    queryKey: ["automation-status"],
    queryFn: getAutomationStatus,
    refetchInterval: 15_000,
  });
}

export function useKillSwitchMutations() {
  const queryClient = useQueryClient();
  const invalidate = () => queryClient.invalidateQueries({ queryKey: ["automation-status"] });

  const activate = useMutation({
    mutationFn: (reason: string | undefined) => activateKillSwitch(reason),
    onSuccess: invalidate,
  });
  const deactivate = useMutation({
    mutationFn: (reason: string | undefined) => deactivateKillSwitch(reason),
    onSuccess: invalidate,
  });

  return { activate, deactivate };
}
