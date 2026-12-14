"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  deleteSavedTender,
  getAwardedTenders,
  getOfferOptions,
  getRecordChain,
  getSavedTenders,
  getTenderData,
  getTenderMeta,
  getTenderOverview,
  saveAwardedTender,
  saveTender,
  updateAwardedTender,
} from "@/lib/api/tender";
import type { AwardedRecord } from "@/types/tender";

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

// The searchable Offer No. dropdown. Includes already_awarded, so the
// Awarded form can warn before the user fills it in.
export function useOfferOptions() {
  return useQuery({ queryKey: ["tender-offer-options"], queryFn: getOfferOptions });
}

// Linked-records panel. Disabled until an offer is actually picked.
export function useRecordChain(offerNo: string | undefined) {
  return useQuery({
    queryKey: ["tender-chain", offerNo],
    queryFn: () => getRecordChain(offerNo!),
    enabled: Boolean(offerNo),
  });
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
    qc.invalidateQueries({ queryKey: ["tender-offer-options"] });
    qc.invalidateQueries({ queryKey: ["tender-chain"] });
    // An award flips the linked quotation's status, so Past Quotations
    // must refetch too or it keeps showing the old status.
    qc.invalidateQueries({ queryKey: ["quotation-history"] });
  };
  const save = useMutation({ mutationFn: saveTender, onSuccess: invalidateAll });
  const remove = useMutation({ mutationFn: deleteSavedTender, onSuccess: invalidateAll });
  const award = useMutation({ mutationFn: saveAwardedTender, onSuccess: invalidateAll });
  // Awarded-edit bug, 2026-12-14 (Mani) - editing an entry that already
  // exists. Separate from `award` because the backend treats them as
  // different acts: POST creates (or md-replaces), PUT corrects.
  const editAward = useMutation({
    mutationFn: ({ offerNo, data }: { offerNo: string; data: AwardedRecord }) =>
      updateAwardedTender(offerNo, data),
    onSuccess: invalidateAll,
  });
  return { save, remove, award, editAward };
}
