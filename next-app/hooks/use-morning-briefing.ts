"use client";
import { useQuery } from "@tanstack/react-query";
import { useAuthStore } from "@/stores/auth-store";
import { getTodaysMorningBriefing } from "@/lib/api/morning-briefing";

// MASTER TASK v3, Part 6 — md-only, matches the backend gate. A long
// staleTime is fine: the backend itself is idempotent per IST calendar
// date (see morning_briefing_service.py), so refetching never produces a
// different answer within the same day.
export function useMorningBriefing() {
  const role = useAuthStore((s) => s.user?.role);
  return useQuery({
    queryKey: ["morning-briefing-today"],
    queryFn: getTodaysMorningBriefing,
    enabled: role === "md",
    staleTime: 60 * 60_000,
  });
}
