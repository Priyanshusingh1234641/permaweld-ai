"use client";
import { useMutation, useQuery } from "@tanstack/react-query";
import { generateGmailReply, getGmailEmails, getGmailStatus } from "@/lib/api/gmail";
import type { GmailEmail } from "@/types/gmail";

export function useGmailStatus(role: string) {
  return useQuery({ queryKey: ["gmail-status", role], queryFn: () => getGmailStatus(role) });
}

export function useGmailEmails(role: string, enabled: boolean) {
  return useQuery({ queryKey: ["gmail-emails", role], queryFn: () => getGmailEmails(role), enabled });
}

export function useGenerateReplyMutation(role: string) {
  return useMutation({ mutationFn: (email: GmailEmail) => generateGmailReply(role, email) });
}
