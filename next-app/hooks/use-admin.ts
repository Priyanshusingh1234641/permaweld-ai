"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  addPerson,
  addUser,
  clearLoginHistory,
  deleteUser,
  editUser,
  getBackupList,
  getBackupStats,
  getDevices,
  getLoginHistory,
  getUsers,
  issueLoginBypass,
  removePerson,
  resetUserPassword,
  revokeAllDevices,
  revokeDevice,
  runBackupNow,
  setUserActive,
  updatePerson,
} from "@/lib/api/admin";
import type { EditUserFormState, NewUserFormState } from "@/types/admin";

export function useAdminUsers() {
  return useQuery({ queryKey: ["admin-users"], queryFn: getUsers });
}

export function useAdminUserMutations() {
  const qc = useQueryClient();
  const invalidate = () => qc.invalidateQueries({ queryKey: ["admin-users"] });
  const add = useMutation({ mutationFn: addUser, onSuccess: invalidate });
  const edit = useMutation({ mutationFn: ({ username, patch }: { username: string; patch: EditUserFormState }) => editUser(username, patch), onSuccess: invalidate });
  const remove = useMutation({ mutationFn: deleteUser, onSuccess: invalidate });
  const resetPassword = useMutation({ mutationFn: ({ username, newPassword }: { username: string; newPassword: string }) => resetUserPassword(username, newPassword) });
  const setActive = useMutation({ mutationFn: ({ username, active }: { username: string; active: boolean }) => setUserActive(username, active), onSuccess: invalidate });
  return { add, edit, remove, resetPassword, setActive };
}

// Multi-person accounts — md-only people CRUD.
export function usePeopleMutations(username: string) {
  const qc = useQueryClient();
  const invalidate = () => qc.invalidateQueries({ queryKey: ["admin-users"] });
  const add = useMutation({ mutationFn: (data: { name: string; email?: string }) => addPerson(username, data), onSuccess: invalidate });
  const update = useMutation({ mutationFn: ({ personId, patch }: { personId: string; patch: { name?: string; email?: string } }) => updatePerson(username, personId, patch), onSuccess: invalidate });
  const remove = useMutation({ mutationFn: (personId: string) => removePerson(username, personId), onSuccess: invalidate });
  return { add, update, remove };
}

// Trusted devices — per PERSON, not per account.
export function useDevices(username: string | null, personId: string | null) {
  return useQuery({ queryKey: ["admin-devices", username, personId], queryFn: () => getDevices(username!, personId!), enabled: Boolean(username && personId) });
}

export function useDeviceMutations(username: string | null, personId: string | null) {
  const qc = useQueryClient();
  const invalidate = () => qc.invalidateQueries({ queryKey: ["admin-devices", username, personId] });
  const revoke = useMutation({ mutationFn: (deviceId: string) => revokeDevice(username!, personId!, deviceId), onSuccess: invalidate });
  const revokeAll = useMutation({ mutationFn: () => revokeAllDevices(username!, personId!), onSuccess: invalidate });
  return { revoke, revokeAll };
}

// Admin-issued one-time login bypass — no cache invalidation needed, it
// never changes anything useAdminUsers()'s own query returns.
export function useLoginBypassMutation(username: string, personId: string) {
  const issue = useMutation({ mutationFn: () => issueLoginBypass(username, personId) });
  return { issue };
}

export function useLoginHistory() {
  return useQuery({ queryKey: ["login-history"], queryFn: getLoginHistory });
}

export function useClearLoginHistoryMutation() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: clearLoginHistory, onSuccess: () => qc.invalidateQueries({ queryKey: ["login-history"] }) });
}

export function useBackupStats() {
  return useQuery({ queryKey: ["backup-stats"], queryFn: getBackupStats });
}

export function useBackupList() {
  return useQuery({ queryKey: ["backup-list"], queryFn: getBackupList });
}

export function useRunBackupMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: runBackupNow,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["backup-stats"] });
      qc.invalidateQueries({ queryKey: ["backup-list"] });
    },
  });
}

// NewUserFormState re-exported for form-state typing convenience in the
// Users tab component.
export type { NewUserFormState };
