"use client";
import * as React from "react";
import Link from "next/link";
import { useTheme } from "next-themes";
import { Search, Sun, Moon, Monitor, ChevronDown, Bell, Menu } from "lucide-react";
import { useUiStore } from "@/stores/ui-store";
import { useAuthStore } from "@/stores/auth-store";
import { useVoiceStore } from "@/stores/voice-store";
import { useAlertHistory } from "@/hooks/use-alert-history";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useLogout } from "@/hooks/use-logout";
import { greeting, firstNameTitleCase, ROLE_LABEL } from "@/components/dashboard/desk-page-header";

function initials(name?: string) {
  if (!name) return "?";
  return name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join("");
}

// UI-match pass — the reference's top-bar notification bell (circular
// icon button, unread-count badge). Real count, not decorative: records
// from the existing Alert Lifecycle endpoint (already used by
// /alert-history and /command-center — one lightweight GET, already
// role-gated server-side) that are still ACTIVE and not yet acknowledged.
// Degrades silently (no badge) while loading, on error, or when there's
// nothing to flag — never a fabricated or stale count.
function NotificationBell() {
  const history = useAlertHistory();
  const unacknowledgedActive = (history.data?.records ?? []).filter(
    (r) => r.status === "ACTIVE" && r.acknowledgement_status === "ACTIVE"
  ).length;

  return (
    <Link
      href="/alert-center"
      aria-label={unacknowledgedActive > 0 ? `${unacknowledgedActive} active alert(s) need attention` : "Alert Center"}
      className="relative flex h-8 w-8 items-center justify-center rounded-full bg-surface-muted text-muted-foreground transition-colors hover:bg-border/40"
    >
      <Bell className="size-4" />
      {unacknowledgedActive > 0 && (
        <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-danger px-1 text-[0.625rem] font-semibold leading-none text-white">
          {unacknowledgedActive > 99 ? "99+" : unacknowledgedActive}
        </span>
      )}
    </Link>
  );
}

// Unify-the-assistant fix — this used to navigate to
// /command-deck?ask=<question>, a dead end for every non-md role (that
// page is RequireRole allow={["md"]}) and a second, duplicate chat
// surface from the one every other entry point (the floating orb,
// Command Deck's own orb) already opens. Now opens that SAME globally-
// mounted panel (components/voice/voice-assistant.tsx, one instance at
// the layout root — see stores/voice-store.ts's submitTextQuestion) and
// runs the question through its real handleTranscript() pipeline —
// works identically for every role, on every page, with the question
// landing in the one shared conversation history voice turns already use.
function HeaderAskInput() {
  const submitTextQuestion = useVoiceStore((s) => s.submitTextQuestion);
  const [q, setQ] = React.useState("");
  return (
    <form
      className="flex h-10 min-w-0 flex-1 items-center gap-2 rounded-full border border-border bg-surface px-4 shadow-card sm:w-72 sm:flex-none"
      onSubmit={(e) => {
        e.preventDefault();
        const trimmed = q.trim();
        if (!trimmed) return;
        submitTextQuestion(trimmed);
        setQ("");
      }}
    >
      <Search className="size-4 shrink-0 text-muted-foreground" />
      <input
        value={q}
        onChange={(e) => setQ(e.target.value)}
        placeholder="Ask Permaweld AI…"
        aria-label="Ask Permaweld AI"
        className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
      />
    </form>
  );
}

export function TopBar() {
  const mobileSidebarOpen = useUiStore((s) => s.mobileSidebarOpen);
  const setMobileSidebarOpen = useUiStore((s) => s.setMobileSidebarOpen);
  const title = useUiStore((s) => s.pageTitle);
  const subtitle = useUiStore((s) => s.pageSubtitle);
  const isGreeting = useUiStore((s) => s.pageHeaderGreeting);
  const user = useAuthStore((s) => s.user);
  const handleLogout = useLogout();
  const { theme, setTheme } = useTheme();

  return (
    // MASTER TASK v2, Part A.3 — no border/bg of its own any more: this
    // used to be a separate bordered white strip sitting above an
    // otherwise-empty gap before the page's own content started (the
    // literal "mostly-empty top white strip" complaint). It now blends
    // directly into the shared canvas (<main>, app/(dashboard)/layout.tsx)
    // and is the ONE header row every page gets — title/greeting left,
    // AI search + bell + avatar right, same single row the reference's
    // own `.top` uses, always shown (not hidden behind a `minimal` flag
    // any more — every page needs exactly these tools).
    <header className="flex flex-wrap items-center justify-between gap-3 px-2 pb-5 sm:gap-4">
      <div className="flex min-w-0 items-center gap-2">
        {/* Master task Part 3 — mobile-only (<768px) hamburger; the
            sidebar itself is always visible as an icon rail from 768px
            up (tablet) or full-width (desktop), so this control would do
            nothing at either of those sizes. */}
        <button
          onClick={() => setMobileSidebarOpen(true)}
          aria-label="Open navigation"
          aria-expanded={mobileSidebarOpen}
          aria-controls="primary-sidebar"
          className="flex size-8 shrink-0 items-center justify-center rounded-full text-foreground transition-colors hover:bg-surface-muted md:hidden"
        >
          <Menu className="size-5" />
        </button>
        <div className="min-w-0">
          {isGreeting ? (
            <>
              <h1 className="font-display truncate text-2xl font-semibold tracking-tight text-foreground">
                {greeting()}, {user?.name ? firstNameTitleCase(user.name) : "there"}
              </h1>
              {(user?.role ? ROLE_LABEL[user.role] : undefined) || subtitle ? (
                <p className="mt-1 truncate text-sm font-medium text-foreground">
                  {user?.role && ROLE_LABEL[user.role] ? ROLE_LABEL[user.role] : null}
                  {user?.role && ROLE_LABEL[user.role] && subtitle ? " · " : null}
                  {subtitle}
                </p>
              ) : null}
            </>
          ) : (
            <>
              <h1 className="font-display truncate text-lg font-semibold tracking-tight text-foreground">{title}</h1>
              {subtitle && <p className="mt-0.5 truncate text-xs text-muted-foreground">{subtitle}</p>}
            </>
          )}
        </div>
      </div>

      <div className="flex items-center gap-1.5 sm:gap-2">
        <HeaderAskInput />
        <NotificationBell />

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button
              aria-label="Toggle theme"
              className="flex h-8 w-8 items-center justify-center rounded-full bg-surface-muted text-muted-foreground transition-colors hover:bg-border/40"
            >
              {theme === "dark" ? <Moon className="size-4" /> : theme === "light" ? <Sun className="size-4" /> : <Monitor className="size-4" />}
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem onClick={() => setTheme("light")}>
              <Sun className="size-4" /> Light
            </DropdownMenuItem>
            <DropdownMenuItem onClick={() => setTheme("dark")}>
              <Moon className="size-4" /> Dark
            </DropdownMenuItem>
            <DropdownMenuItem onClick={() => setTheme("system")}>
              <Monitor className="size-4" /> System
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button className="flex items-center gap-2 rounded-[var(--radius-control)] px-1.5 py-1 transition-colors hover:bg-surface-muted">
              <Avatar>
                <AvatarFallback>{initials(user?.name)}</AvatarFallback>
              </Avatar>
              <ChevronDown className="size-3.5 text-muted-foreground" />
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuLabel>
              {user?.name}
              <div className="font-normal text-muted-foreground">{user?.role ? (ROLE_LABEL[user.role] ?? user.role) : null}</div>
            </DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuItem onClick={handleLogout}>Sign out</DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}
