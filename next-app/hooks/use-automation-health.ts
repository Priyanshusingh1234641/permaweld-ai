"use client";
import { useQuery } from "@tanstack/react-query";
import { getAutomationHealth } from "@/lib/api/agents";

export function useAutomationHealth() {
  return useQuery({
    queryKey: ["automation-health"],
    queryFn: getAutomationHealth,
    refetchInterval: 30_000,
  });
}
