"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createPerformanceTask,
  getBusinessPerformanceOverview,
  getExecutiveSummaryReportPdf,
  getPerformanceTasks,
  updatePerformanceTask,
  type CreatePerformanceTaskInput,
  type UpdatePerformanceTaskInput,
} from "@/lib/api/business-performance";

// Phase 60 — Business Performance Intelligence & Executive Decision Support.

export function useBusinessPerformanceOverview(enabled: boolean = true) {
  return useQuery({
    queryKey: ["business-performance-overview"],
    queryFn: getBusinessPerformanceOverview,
    staleTime: 5 * 60_000,
    enabled,
  });
}

export function usePerformanceTasks(enabled: boolean = true) {
  return useQuery({ queryKey: ["business-performance-tasks"], queryFn: getPerformanceTasks, staleTime: 15_000, enabled });
}

export function useCreatePerformanceTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: CreatePerformanceTaskInput) => createPerformanceTask(input),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["business-performance-tasks"] });
    },
  });
}

export function useUpdatePerformanceTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ taskId, input }: { taskId: string; input: UpdatePerformanceTaskInput }) => updatePerformanceTask(taskId, input),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["business-performance-tasks"] });
    },
  });
}

export function useGenerateExecutiveSummaryPdf() {
  return useMutation({ mutationFn: () => getExecutiveSummaryReportPdf() });
}
