"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  confirmDispatch,
  getOpeningSnapshot,
  getQuarantineList,
  getRawDispatchLog,
  initializeOpeningSnapshot,
  listDispatchLedger,
} from "@/lib/api/dispatch-ledger";
import type { DispatchLedgerStatus } from "@/types/dispatch-ledger";

export function useOpeningSnapshot() {
  return useQuery({ queryKey: ["dispatch-ledger-opening-snapshot"], queryFn: getOpeningSnapshot, staleTime: 60_000 });
}

export function useInitializeOpeningSnapshotMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: initializeOpeningSnapshot,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["dispatch-ledger-opening-snapshot"] }),
  });
}

export function useDispatchLedger(status?: DispatchLedgerStatus) {
  return useQuery({
    queryKey: ["dispatch-ledger", status ?? "all"],
    queryFn: () => listDispatchLedger(status),
    staleTime: 30_000,
  });
}

export function useConfirmDispatchMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: confirmDispatch,
    onSuccess: () => {
      // Confirming changes this entry's status AND every other pending
      // entry's calculated-balance picture for the same product — simplest
      // safe approach is invalidating the whole ledger list, not patching
      // one row's cache entry by hand.
      queryClient.invalidateQueries({ queryKey: ["dispatch-ledger"] });
    },
  });
}

export function useQuarantineList() {
  return useQuery({ queryKey: ["dispatch-quarantine"], queryFn: getQuarantineList, staleTime: 60_000 });
}

export function useRawDispatchLog() {
  return useQuery({ queryKey: ["dispatch-log-raw"], queryFn: getRawDispatchLog, staleTime: 60_000 });
}
