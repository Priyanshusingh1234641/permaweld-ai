"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  clearScheduleOverride,
  getAllSchedulerStatus,
  getAutomationConfig,
  getEmailSettings,
  getSchedulerStatus,
  getSchedules,
  getWhatsappSettings,
  runSchedulerJobNow,
  runScheduledJobByKey,
  saveEmailSettings,
  saveWhatsappSettings,
  setAutomationConfig,
  setScheduleOverride,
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

// Phase 64 — per-job enable/disable state, manual run-by-key, and run
// history/audit trail for every one of the 10 jobs /status/all reports.
// Both mutations invalidate scheduler-status-all too since a run or a
// toggle changes that same list's displayed state (history, lastResult,
// or the enabled flag embedded in each job's own status object).
export function useAutomationConfig() {
  return useQuery({ queryKey: ["automation-config"], queryFn: getAutomationConfig });
}

export function useSetAutomationConfigMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ jobKey, enabled }: { jobKey: string; enabled: boolean }) => setAutomationConfig(jobKey, enabled),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["automation-config"] });
      qc.invalidateQueries({ queryKey: ["scheduler-status-all"] });
    },
  });
}

export function useRunScheduledJobByKeyMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: runScheduledJobByKey,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["scheduler-status-all"] }),
  });
}

// MASTER TASK v4, Phase 8 — centralized schedule-time config. An override
// takes effect on the server's next restart, not live, so these only
// invalidate the "schedules" list itself — never scheduler-status-all,
// whose displayed `schedule` string won't actually change until then.
export function useSchedules() {
  return useQuery({ queryKey: ["schedules"], queryFn: getSchedules });
}

export function useSetScheduleOverrideMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ jobKey, cron }: { jobKey: string; cron: string }) => setScheduleOverride(jobKey, cron),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["schedules"] }),
  });
}

export function useClearScheduleOverrideMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: clearScheduleOverride,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["schedules"] }),
  });
}
