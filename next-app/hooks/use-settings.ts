"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  getAllSchedulerStatus,
  getEmailSettings,
  getSchedulerStatus,
  getWhatsappSettings,
  runSchedulerJobNow,
  saveEmailSettings,
  saveWhatsappSettings,
} from "@/lib/api/settings";

export function useWhatsappSettings() {
  return useQuery({ queryKey: ["settings-whatsapp"], queryFn: getWhatsappSettings });
}

export function useSaveWhatsappSettingsMutation() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: saveWhatsappSettings, onSuccess: () => qc.invalidateQueries({ queryKey: ["settings-whatsapp"] }) });
}

export function useEmailSettings() {
  return useQuery({ queryKey: ["settings-email"], queryFn: getEmailSettings });
}

export function useSaveEmailSettingsMutation() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: saveEmailSettings, onSuccess: () => qc.invalidateQueries({ queryKey: ["settings-email"] }) });
}

export function useSchedulerStatus() {
  return useQuery({ queryKey: ["scheduler-status"], queryFn: getSchedulerStatus });
}

export function useRunSchedulerJobMutation() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: runSchedulerJobNow, onSuccess: () => qc.invalidateQueries({ queryKey: ["scheduler-status"] }) });
}

// Phase 63 — the Automation Center's "Scheduled Jobs" section: all 8
// registered schedulers (3 pre-existing routes' worth, plus the 5 that
// were running correctly but had no visible status surface at all until
// this phase).
export function useAllSchedulerStatus() {
  return useQuery({ queryKey: ["scheduler-status-all"], queryFn: getAllSchedulerStatus });
}
