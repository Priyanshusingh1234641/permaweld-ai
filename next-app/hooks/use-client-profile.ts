"use client";
import { useQuery } from "@tanstack/react-query";
import { getClientList, getClientProfile } from "@/lib/api/client-profile";

export function useClientList() {
  return useQuery({ queryKey: ["client-list"], queryFn: getClientList, staleTime: 5 * 60_000 });
}

export function useClientProfile(name: string | undefined) {
  return useQuery({
    queryKey: ["client-profile", name],
    queryFn: () => getClientProfile(name as string),
    enabled: Boolean(name),
  });
}
