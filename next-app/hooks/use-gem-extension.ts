"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  addGemKeyword,
  confirmGemKeyword,
  getGemKeywords,
  getGemLeads,
  markGemLeadReviewed,
  removeGemKeyword,
} from "@/lib/api/gem-extension";

// MASTER TASK v4, Phase 5 — GeM Chrome Extension.

export function useGemKeywords() {
  return useQuery({ queryKey: ["gem-keywords"], queryFn: getGemKeywords, staleTime: 30_000 });
}

export function useAddGemKeywordMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: addGemKeyword,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["gem-keywords"] }),
  });
}

export function useRemoveGemKeywordMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: removeGemKeyword,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["gem-keywords"] }),
  });
}

export function useConfirmGemKeywordMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ keyword, confirmed }: { keyword: string; confirmed: boolean }) => confirmGemKeyword(keyword, confirmed),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["gem-keywords"] }),
  });
}

export function useGemLeads() {
  return useQuery({ queryKey: ["gem-leads"], queryFn: getGemLeads, staleTime: 15_000 });
}

export function useMarkGemLeadReviewedMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: markGemLeadReviewed,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["gem-leads"] }),
  });
}
