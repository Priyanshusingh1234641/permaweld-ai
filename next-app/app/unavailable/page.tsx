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
// "nothing works for your role." The legacy Vite app remains available as
// a fallback for anything not yet migrated.
export default function UnavailablePage() {
  const user = useAuthStore((s) => s.user);
  const handleLogout = useLogout();

  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4 bg-background px-6 text-center">
      <ShieldAlert className="size-10 text-muted-foreground" />
      <div>
        <h1 className="font-display text-lg font-semibold text-foreground">Not available for your role</h1>
        <p className="mt-2 max-w-md text-sm text-muted-foreground">
          This page isn&apos;t available for your role{user ? ` (${user.role})` : ""}. Try your own dashboard from the
          sidebar, or use the legacy application for anything not yet migrated here.
        </p>
      </div>
      <Button variant="outline" onClick={handleLogout}>
        Sign out
      </Button>
    </div>
  );
}
