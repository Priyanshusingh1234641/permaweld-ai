"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  deleteSavedTender,
  getAwardedTenders,
  getSavedTenders,
  getTenderData,
  getTenderMeta,
  getTenderOverview,
  saveAwardedTender,
  saveTender,
} from "@/lib/api/tender";

export function useTenderOverview() {
  return useQuery({ queryKey: ["tender-overview"], queryFn: () => getTenderOverview() });
}

export function useTenderData() {
  return useQuery({ queryKey: ["tender-data"], queryFn: () => getTenderData() });
}

export function useTenderMeta() {
  return useQuery({ queryKey: ["tender-meta"], queryFn: getTenderMeta });
}

export function useSavedTenders() {
  return useQuery({ queryKey: ["tender-saved"], queryFn: getSavedTenders });
}

export function useAwardedTenders() {
  return useQuery({ queryKey: ["tender-awarded"], queryFn: getAwardedTenders });
}

// Part 10-style rule applied here too even though this isn't an approval
// flow: never optimistic, always invalidate + refetch real backend state
// after a save/delete/award.
export function useTenderMutations() {
  const qc = useQueryClient();
  const invalidateAll = () => {
    qc.invalidateQueries({ queryKey: ["tender-saved"] });
    qc.invalidateQueries({ queryKey: ["tender-awarded"] });
    qc.invalidateQueries({ queryKey: ["tender-meta"] });
  };
  const save = useMutation({ mutationFn: saveTender, onSuccess: invalidateAll });
  const remove = useMutation({ mutationFn: deleteSavedTender, onSuccess: invalidateAll });
  const award = useMutation({ mutationFn: saveAwardedTender, onSuccess: invalidateAll });
  return { save, remove, award };
}
