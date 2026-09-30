"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  getClientListForOutstanding,
  getEntries,
  getOutstandingSummary,
  getTenderSubmissions,
  postBillingEntry,
  postOutstandingUpdate,
  postSalesEntry,
  postStockDispatch,
  postStockIn,
  postTenderEntry,
  postTenderSubmission,
} from "@/lib/api/data-entry";

export function useEntries(show: ("sales" | "billing" | "tender" | "stock")[]) {
  return useQuery({ queryKey: ["data-entry-entries", show.join(",")], queryFn: () => getEntries(show) });
}

export function useOutstandingSummary() {
  return useQuery({ queryKey: ["outstanding-summary"], queryFn: getOutstandingSummary });
}

export function useClientListForOutstanding() {
  return useQuery({ queryKey: ["outstanding-client-list"], queryFn: getClientListForOutstanding });
}

export function useTenderSubmissionsView() {
  return useQuery({ queryKey: ["tender-submissions"], queryFn: getTenderSubmissions });
}

// One mutation hook per entry form — each invalidates exactly the queries
// its own POST route also invalidates server-side (Express cache), so the
// "View Entries" tab and any dependent summary reflect the save immediately.
export function useSalesEntryMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: postSalesEntry,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["data-entry-entries"] }),
  });
}

export function useBillingEntryMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: postBillingEntry,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["data-entry-entries"] });
      qc.invalidateQueries({ queryKey: ["outstanding-summary"] });
      qc.invalidateQueries({ queryKey: ["outstanding-client-list"] });
    },
  });
}

export function useTenderEntryMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: postTenderEntry,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["data-entry-entries"] }),
  });
}

export function useStockInMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: postStockIn,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["data-entry-entries"] }),
  });
}

export function useStockDispatchMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: postStockDispatch,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["data-entry-entries"] }),
  });
}

export function useTenderSubmissionMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: postTenderSubmission,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["data-entry-entries"] });
      qc.invalidateQueries({ queryKey: ["tender-submissions"] });
    },
  });
}

export function useOutstandingUpdateMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: postOutstandingUpdate,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["data-entry-entries"] });
      qc.invalidateQueries({ queryKey: ["outstanding-summary"] });
    },
  });
}
