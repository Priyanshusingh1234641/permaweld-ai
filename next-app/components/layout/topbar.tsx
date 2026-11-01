"use client";
import * as React from "react";
import Link from "next/link";
import { useTheme } from "next-themes";
import { Search, Sun, Moon, Monitor, ChevronDown, Bell, Menu } from "lucide-react";
import { useUiStore } from "@/stores/ui-store";
import { useAuthStore } from "@/stores/auth-store";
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

export function TopBar() {
  const setCommandOpen = useUiStore((s) => s.setCommandOpen);
  const mobileSidebarOpen = useUiStore((s) => s.mobileSidebarOpen);
  const setMobileSidebarOpen = useUiStore((s) => s.setMobileSidebarOpen);
  const title = useUiStore((s) => s.pageTitle);
  const subtitle = useUiStore((s) => s.pageSubtitle);
  const minimal = useUiStore((s) => s.pageHeaderMinimal);
  const user = useAuthStore((s) => s.user);
  const handleLogout = useLogout();
  const { theme, setTheme } = useTheme();

  return (
    <header className="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-surface px-4 py-4 sm:gap-4 sm:px-6">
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
        {/* Visual review pass — `minimal` pages already render their own
            title-equivalent greeting (DeskPageHeader/dashboard's own
            header), so this would be a second, duplicate copy. The ⌘K
            shortcut below still works globally either way (CommandBar
            listens on window, not this button) — only the visible title
            and the button that opens the SAME palette are hidden here. */}
        {!minimal && (
          <div className="min-w-0">
            <h1 className="font-display truncate text-lg font-semibold tracking-tight text-foreground">{title}</h1>
            {subtitle && <p className="mt-0.5 truncate text-xs text-muted-foreground">{subtitle}</p>}
          </div>
        )}
      </div>

      <div className="flex items-center gap-1.5 sm:gap-2">
        {!minimal && (
          <>
            {/* Responsive QA fix — real, verified defect: at a 390px viewport
                this button's label+kbd pushed the row (search + bell + theme
                + avatar) past the available width, causing horizontal page
                scroll. Below sm: it collapses to icon-only (same onClick,
                same command palette, same keyboard shortcut — nothing
                removed, just not spelled out in pixels that don't exist). */}
            <button
              onClick={() => setCommandOpen(true)}
              aria-label="Search (⌘K)"
              className="flex items-center gap-2 rounded-full border border-border bg-surface-muted px-2.5 py-1.5 text-xs text-muted-foreground transition-colors hover:bg-border/40 sm:px-3.5"
            >
              <Search className="size-3.5" />
              <span className="hidden sm:inline">Search</span>
              <kbd className="hidden rounded border border-border bg-surface px-1 py-0.5 text-[0.6rem] sm:inline">⌘K</kbd>
            </button>

            <NotificationBell />
          </>
        )}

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
              <div className="font-normal text-muted-foreground">{user?.role}</div>
            </DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuItem onClick={handleLogout}>Sign out</DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}
