"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  convertQuotation,
  createTask,
  getFollowUpConfig,
  getFollowUpDashboard,
  getQuotationDetail,
  getQuotationFollowupDrafts,
  getTasks,
  queueQuotationFollowupDrafts,
  runSweepNow,
  setQuotationStatus,
  updateFollowUpConfig,
  updateTask,
  type CreateTaskInput,
  type UpdateTaskInput,
} from "@/lib/api/quotation-followup";
import type { FollowUpConfig, QuotationFollowUpStatus } from "@/types/quotation-followup";

// Phase 58 — Customer Follow-up & Quotation-to-Order Automation.

export function useFollowUpDashboard() {
  return useQuery({ queryKey: ["quotation-followup-dashboard"], queryFn: getFollowUpDashboard, staleTime: 30_000 });
}

export function useQuotationDetail(quoteNo: string | null) {
  return useQuery({
    queryKey: ["quotation-followup-detail", quoteNo],
    queryFn: () => getQuotationDetail(quoteNo as string),
    enabled: Boolean(quoteNo),
  });
}

export function useSetQuotationStatus() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ quoteNo, status, notes }: { quoteNo: string; status: QuotationFollowUpStatus; notes?: string }) =>
      setQuotationStatus(quoteNo, status, notes),
    onSuccess: (_data, vars) => {
      queryClient.invalidateQueries({ queryKey: ["quotation-followup-dashboard"] });
      queryClient.invalidateQueries({ queryKey: ["quotation-followup-detail", vars.quoteNo] });
    },
  });
}

export function useConvertQuotation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ quoteNo, orderReference, notes }: { quoteNo: string; orderReference: string; notes?: string }) =>
      convertQuotation(quoteNo, orderReference, notes),
    onSuccess: (_data, vars) => {
      queryClient.invalidateQueries({ queryKey: ["quotation-followup-dashboard"] });
      queryClient.invalidateQueries({ queryKey: ["quotation-followup-detail", vars.quoteNo] });
    },
  });
}

export function useCreateTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: CreateTaskInput) => createTask(input),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["quotation-followup-dashboard"] });
      queryClient.invalidateQueries({ queryKey: ["quotation-followup-tasks"] });
    },
  });
}

export function useFollowUpTasks() {
  return useQuery({ queryKey: ["quotation-followup-tasks"], queryFn: getTasks, staleTime: 15_000 });
}

export function useUpdateTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ taskId, input }: { taskId: string; input: UpdateTaskInput }) => updateTask(taskId, input),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["quotation-followup-tasks"] });
      queryClient.invalidateQueries({ queryKey: ["quotation-followup-dashboard"] });
    },
  });
}

export function useFollowUpConfig() {
  return useQuery({ queryKey: ["quotation-followup-config"], queryFn: getFollowUpConfig, staleTime: 30_000 });
}

export function useUpdateFollowUpConfig() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (changes: Partial<FollowUpConfig>) => updateFollowUpConfig(changes),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["quotation-followup-config"] }),
  });
}

export function useRunSweepNow() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => runSweepNow(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["quotation-followup-dashboard"] });
      queryClient.invalidateQueries({ queryKey: ["quotation-followup-tasks"] });
    },
  });
}

// MASTER TASK v3, Part 8 — Tender & Quotation Agent, draft mode only.
export function useQuotationFollowupDrafts() {
  return useQuery({ queryKey: ["quotation-followup-drafts"], queryFn: getQuotationFollowupDrafts, staleTime: 30_000 });
}

export function useQueueQuotationFollowupDrafts() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => queueQuotationFollowupDrafts(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["test-outbox"] });
    },
  });
}
