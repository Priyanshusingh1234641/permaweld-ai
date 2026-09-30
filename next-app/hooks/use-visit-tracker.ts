"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getFollowupsDue, getVisits, logVisit } from "@/lib/api/visit-tracker";

export function useVisits() {
  return useQuery({ queryKey: ["visits"], queryFn: getVisits });
}

export function useFollowupsDue(days = 7) {
  return useQuery({ queryKey: ["visits-followups-due", days], queryFn: () => getFollowupsDue(days) });
}

export function useLogVisitMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: logVisit,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["visits"] });
      qc.invalidateQueries({ queryKey: ["visits-followups-due"] });
    },
  });
}
