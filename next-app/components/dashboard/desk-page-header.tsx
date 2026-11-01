"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { Search, Bell } from "lucide-react";
import { useAuthStore } from "@/stores/auth-store";

function greeting(): string {
  const h = new Date().getHours();
  if (h < 12) return "Good morning";
  if (h < 17) return "Good afternoon";
  return "Good evening";
}

// Visual review pass — "Good afternoon, Demo Person 02 QA" (a full real name,
// or an all-caps one like "Demo Person 02" straight from a legacy record)
// read worse than a plain first name. Title-cases just the first word —
// never invents a name, never drops information the user can't still see
// (the full name/role still appear in the sidebar's own profile block and
// TopBar's avatar dropdown).
export function firstNameTitleCase(name: string): string {
  const first = name.trim().split(/\s+/)[0] ?? "";
  if (!first) return "there";
  return first[0].toUpperCase() + first.slice(1).toLowerCase();
}

export const ROLE_LABEL: Record<string, string> = {
  md: "Managing Director",
  desk1: "Sales Desk",
  desk2: "Tender Desk",
  desk3: "Accounts Desk",
  desk4: "Stock Desk",
};

// Master task Part 2 — same greeting header pattern as
// app/(dashboard)/dashboard/page.tsx's own AskSearchBar/greeting (not
// touched — that page is already finished), factored out here so the 4
// desk home pages (and any later page) share ONE implementation instead
// of 4 copies. Submits straight to Command Deck's real JARVIS chat via a
// query param — same single AI entry point every other "ask" surface in
// the app already uses, never a second AI client.
export function DeskPageHeader({ title, subtitle }: { title: string; subtitle: string }) {
  const router = useRouter();
  const user = useAuthStore((s) => s.user);
  const [q, setQ] = useState("");

  return (
    <div className="flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 className="font-display text-2xl font-semibold tracking-tight text-foreground">
          {greeting()}, {user?.name ? firstNameTitleCase(user.name) : "there"}
        </h1>
        {user?.role && ROLE_LABEL[user.role] && <p className="mt-1 text-sm font-medium text-foreground">{ROLE_LABEL[user.role]}</p>}
        <p className="mt-0.5 text-xs text-muted-foreground">{subtitle}</p>
      </div>
      <div className="flex items-center gap-3">
        <form
          className="flex h-11 w-full max-w-[320px] items-center gap-2 rounded-full border border-border bg-surface px-4 shadow-card"
          onSubmit={(e) => {
            e.preventDefault();
            const trimmed = q.trim();
            if (!trimmed) return;
            router.push(`/command-deck?ask=${encodeURIComponent(trimmed)}`);
          }}
        >
          <Search className="size-4 shrink-0 text-muted-foreground" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder={`Ask Permaweld AI about ${title}…`}
            aria-label="Ask Permaweld AI"
            className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
          />
        </form>
        <Link
          href="/alert-center"
          aria-label="Alerts"
          className="relative flex size-11 shrink-0 items-center justify-center rounded-full border border-border bg-surface shadow-card transition-[translate,box-shadow] duration-200 ease-out hover:-translate-y-0.5 hover:shadow-[var(--shadow-card-hover)]"
        >
          <Bell className="size-4 text-foreground" />
        </Link>
      </div>
    </div>
  );
}
