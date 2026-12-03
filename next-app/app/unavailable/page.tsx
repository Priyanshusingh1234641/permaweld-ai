"use client";
import { ShieldAlert } from "lucide-react";
import { useAuthStore } from "@/stores/auth-store";
import { Button } from "@/components/ui/button";
import { useLogout } from "@/hooks/use-logout";

// Honest, not a bug: this page is reached whenever RequireRole finds the
// signed-in role isn't in a given page's allow list (see
// components/shared/auth-guard.tsx) — every page still enforces its own
// role gate matching the backend's requireRole(...) exactly (see
// lib/domain/roles.ts). As of Batch 2 every desk role has real content
// somewhere in this app (Data Entry for all; Sales/Tender/Quotations/
// Invoices per desk) — this screen means "not this particular page," not
// "nothing works for your role."
//
// Urgent fix, 2026-12-03: dropped the "use the legacy application" line.
// It pointed users at a fallback the desks were never actually told to
// use for this, and reaching THIS page was, in both reported incidents
// (Mani blocked from saving an invoice; Lijo's sidebar "Awarded" link
// landing here), a real bug in the role gate itself rather than content
// that genuinely only exists in the old app — telling someone to go use
// a different application instead of flagging the gate as broken is the
// wrong message. The copy below just says the page isn't available and
// to ask Priyanshu, which is also correct in the one case where this
// really is "no page here for your role" rather than a bug.
export default function UnavailablePage() {
  const user = useAuthStore((s) => s.user);
  const handleLogout = useLogout();

  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4 bg-background px-6 text-center">
      <ShieldAlert className="size-10 text-muted-foreground" />
      <div>
        <h1 className="font-display text-lg font-semibold text-foreground">Not available for your role</h1>
        <p className="mt-2 max-w-md text-sm text-muted-foreground">
          This page isn&apos;t available for your login{user ? ` (${user.role})` : ""}. Please contact Priyanshu.
        </p>
      </div>
      <Button variant="outline" onClick={handleLogout}>
        Sign out
      </Button>
    </div>
  );
}
