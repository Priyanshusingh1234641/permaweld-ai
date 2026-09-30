"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  fetchTallyConnect,
  getTallyBusinessSummary,
  getTallyConnectStatus,
  getTallyDataQuality,
  getTallyIngestionStatus,
  queryTallyAgent,
  runTallyHistoricalIngestion,
  saveTallyConnectConfig,
} from "@/lib/api/tally-connect";

export function useTallyConnectStatus() {
  return useQuery({ queryKey: ["tally-connect-status"], queryFn: getTallyConnectStatus });
}

export function useTallyConnectMutations() {
  const qc = useQueryClient();
  const saveConfig = useMutation({
    mutationFn: ({ host, port }: { host: string; port: number }) => saveTallyConnectConfig(host, port),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["tally-connect-status"] }),
  });
  const fetchType = useMutation({ mutationFn: fetchTallyConnect });
  return { saveConfig, fetchType };
}

// Tally AI Agent.
export function useTallyIngestionStatus() {
  return useQuery({ queryKey: ["tally-ingestion-status"], queryFn: getTallyIngestionStatus, staleTime: 30_000 });
}

export function useTallyDataQuality() {
  return useQuery({ queryKey: ["tally-data-quality"], queryFn: getTallyDataQuality, staleTime: 30_000 });
}

export function useTallyBusinessSummary() {
  return useQuery({ queryKey: ["tally-business-summary"], queryFn: getTallyBusinessSummary, staleTime: 30_000 });
}

export function useRunTallyHistoricalIngestion() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ fromDate, toDate }: { fromDate?: string; toDate?: string } = {}) => runTallyHistoricalIngestion(fromDate, toDate),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["tally-ingestion-status"] });
      qc.invalidateQueries({ queryKey: ["tally-data-quality"] });
      qc.invalidateQueries({ queryKey: ["tally-business-summary"] });
    },
  });
}

export function useTallyAgentQuery() {
  return useMutation({
    mutationFn: ({ question, canonicalCustomerId }: { question: string; canonicalCustomerId?: string }) => queryTallyAgent(question, canonicalCustomerId),
  });
}
