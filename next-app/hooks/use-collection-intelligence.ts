"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createCollectionTask,
  getCollectionConfig,
  getCollectionDashboard,
  getCollectionFollowupDrafts,
  getCollectionTasks,
  getRecordedReceipts,
  queueCollectionFollowupDrafts,
  runCollectionSweepNow,
  updateCollectionConfig,
  updateCollectionTask,
  type CreateCollectionTaskInput,
  type UpdateCollectionTaskInput,
} from "@/lib/api/collection-intelligence";
import type { CollectionConfig } from "@/types/collection-intelligence";

// Phase 59 — Payment Collection Intelligence & Cash Flow Monitoring.

export function useCollectionDashboard() {
  return useQuery({ queryKey: ["collection-intelligence-dashboard"], queryFn: getCollectionDashboard, staleTime: 30_000 });
}

export function useRecordedReceipts(clientName: string | null) {
  return useQuery({
    queryKey: ["collection-intelligence-receipts", clientName],
    queryFn: () => getRecordedReceipts(clientName as string),
    enabled: Boolean(clientName),
  });
}

export function useCollectionTasks() {
  return useQuery({ queryKey: ["collection-intelligence-tasks"], queryFn: getCollectionTasks, staleTime: 15_000 });
}

export function useCreateCollectionTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: CreateCollectionTaskInput) => createCollectionTask(input),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["collection-intelligence-dashboard"] });
      queryClient.invalidateQueries({ queryKey: ["collection-intelligence-tasks"] });
    },
  });
}

export function useUpdateCollectionTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ taskId, input }: { taskId: string; input: UpdateCollectionTaskInput }) => updateCollectionTask(taskId, input),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["collection-intelligence-tasks"] });
      queryClient.invalidateQueries({ queryKey: ["collection-intelligence-dashboard"] });
    },
  });
}

export function useCollectionConfig() {
  return useQuery({ queryKey: ["collection-intelligence-config"], queryFn: getCollectionConfig, staleTime: 30_000 });
}

export function useUpdateCollectionConfig() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (changes: Partial<CollectionConfig>) => updateCollectionConfig(changes),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["collection-intelligence-config"] });
      queryClient.invalidateQueries({ queryKey: ["collection-intelligence-dashboard"] });
    },
  });
}

export function useRunCollectionSweepNow() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => runCollectionSweepNow(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["collection-intelligence-dashboard"] });
      queryClient.invalidateQueries({ queryKey: ["collection-intelligence-tasks"] });
    },
  });
}

// MASTER TASK v3, Part 8 — Collections Agent, draft mode only.
export function useCollectionFollowupDrafts() {
  return useQuery({ queryKey: ["collection-followup-drafts"], queryFn: getCollectionFollowupDrafts, staleTime: 30_000 });
}

export function useQueueCollectionFollowupDrafts() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => queueCollectionFollowupDrafts(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["test-outbox"] });
    },
  });
}
