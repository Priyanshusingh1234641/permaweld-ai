"use client";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { logout as logoutApi } from "@/lib/api/auth";
import { useAuthStore } from "@/stores/auth-store";

// Phase 15, Part 10 — the single shared logout action, consolidated from 3
// identical duplicate copies (sidebar.tsx, topbar.tsx,
// app/unavailable/page.tsx — the same "requireMd() in 4 files" duplication
// pattern Phase 14 already fixed once for role middleware). All 3 now
// share this.
//
// Also fixes a real, evidenced gap: none of the 3 original copies cleared
// the TanStack Query cache (app/providers.tsx's QueryClient is a
// module-level browser singleton with a 30s staleTime that survives
// navigation). If a second user logged in on the same browser tab within
// that window, any query already cached under the same key (e.g.
// ["stock-intelligence"]) would be served as "fresh" with zero refetch —
// showing the PREVIOUS user's data. queryClient.clear() below closes this.
export function useLogout() {
  const router = useRouter();
  const clearSession = useAuthStore((s) => s.clearSession);
  const queryClient = useQueryClient();

  return async function logout() {
    // Sequential, matching the exact control flow all 3 original copies
    // already used — this consolidation only adds the queryClient.clear()
    // call below; it does not change what happens if logoutApi() rejects
    // (unchanged from before, and not a finding this phase's audit made).
    await logoutApi();
    clearSession();
    queryClient.clear();
    router.push("/login");
  };
}
