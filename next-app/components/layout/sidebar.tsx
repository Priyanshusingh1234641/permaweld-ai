"use client";
import * as React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { LogOut, PanelLeftClose, PanelLeftOpen, X } from "lucide-react";
import { getVisibleNavGroups } from "./nav-config";
import { useUiStore } from "@/stores/ui-store";
import { useAuthStore } from "@/stores/auth-store";
import { useLogout } from "@/hooks/use-logout";
import { useMediaQuery } from "@/hooks/use-media-query";
import { cn } from "@/lib/utils/cn";
import { Badge } from "@/components/ui/badge";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { ROLE_LABEL, fullNameTitleCase } from "@/components/dashboard/desk-page-header";

function sidebarInitials(name: string) {
  return name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join("");
}

// Master task Part 3 — matches Tailwind's own default `md`/`lg` scale
// (768px/1024px) already used everywhere else in this app (see every
// desk page's `sm:grid-cols-2 lg:grid-cols-4`, etc.) — not a new, bespoke
// breakpoint system.
const TABLET_QUERY = "(min-width: 768px) and (max-width: 1023px)";
const MOBILE_QUERY = "(max-width: 767px)";

export function Sidebar() {
  const pathname = usePathname();
  const collapsed = useUiStore((s) => s.sidebarCollapsed);
  const toggleSidebar = useUiStore((s) => s.toggleSidebar);
  const mobileOpen = useUiStore((s) => s.mobileSidebarOpen);
  const setMobileOpen = useUiStore((s) => s.setMobileSidebarOpen);
  const user = useAuthStore((s) => s.user);
  const handleLogout = useLogout();
  const isTablet = useMediaQuery(TABLET_QUERY);
  const isMobile = useMediaQuery(MOBILE_QUERY);
  // Phase 15, Part 10 — only render nav items this role's own destination
  // pages actually permit (was previously every item, for every role,
  // relying entirely on each page's own RequireRole to bounce an
  // unauthorized click to /unavailable — that backend/page enforcement is
  // unchanged; this only affects what's shown as a link in the first place).
  const visibleGroups = getVisibleNavGroups(user?.role);

  // Master task Part 3 — tablet (768-1023px) always renders as the icon
  // rail, regardless of the user's own desktop collapse preference
  // (there simply isn't room for labels there); mobile (<768px) is a
  // full-width drawer and always shows labels when open, regardless of
  // that same desktop preference — only at ≥1024px does the user's own
  // manual `collapsed` toggle apply. Reuses every existing
  // `collapsed`-gated render branch below unchanged, just fed this
  // combined value instead.
  const effectiveCollapsed = isMobile ? false : isTablet || collapsed;

  const drawerRef = React.useRef<HTMLElement>(null);
  const openerFocusRef = React.useRef<HTMLElement | null>(null);

  // Close on Escape, and restore focus to whatever triggered the drawer
  // (the TopBar hamburger button) — standard dialog keyboard behavior.
  React.useEffect(() => {
    if (!isMobile || !mobileOpen) return;
    openerFocusRef.current = document.activeElement as HTMLElement | null;
    const firstLink = drawerRef.current?.querySelector<HTMLElement>("a,button");
    firstLink?.focus();
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") setMobileOpen(false);
    }
    document.addEventListener("keydown", onKeyDown);
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = "";
      openerFocusRef.current?.focus();
    };
  }, [isMobile, mobileOpen, setMobileOpen]);

  // A nav click inside the mobile drawer should close it — standard
  // drawer UX (desktop/tablet navigation is unaffected, never closes
  // anything on click there).
  function handleNavClick() {
    if (isMobile) setMobileOpen(false);
  }

  return (
    <>
      {/* Master task Part 3 — backdrop, mobile only. Clicking it closes
          the drawer; it carries no content of its own so screen readers
          never need to announce it. */}
      {isMobile && mobileOpen && (
        <div className="fixed inset-0 z-40 bg-black/50 md:hidden" aria-hidden="true" onClick={() => setMobileOpen(false)} />
      )}
      <aside
        id="primary-sidebar"
        ref={drawerRef}
        role={isMobile ? "dialog" : undefined}
        aria-modal={isMobile ? mobileOpen : undefined}
        aria-label="Primary navigation"
        aria-hidden={isMobile ? !mobileOpen : undefined}
        className={cn(
          "flex h-screen shrink-0 flex-col border-r border-border bg-surface transition-[width,transform] duration-200",
          // Mobile: fixed overlay drawer, slid off-screen unless open.
          // md and up: back in normal document flow, always visible.
          "fixed inset-y-0 left-0 z-50 md:static md:z-auto md:translate-x-0",
          mobileOpen ? "translate-x-0" : "-translate-x-full",
          // Visual review pass — narrower than the original w-64 (256px),
          // closer to the reference's own slim rail proportions while
          // still keeping real labels at desktop width (the reference's
          // own rail never shows labels at all; this app's sidebar
          // deliberately does, per the original instruction to keep them).
          effectiveCollapsed ? "w-[68px]" : "w-56"
        )}
      >
        <div className="flex items-center gap-2.5 px-4 py-4">
          {/* Live-review fix — the rail's own logo block read oversized
              next to the 68px icon rail; shrunk to match the nav icons'
              own visual weight instead of dominating the header. */}
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground">
            <span className="font-display text-xs font-bold">PW</span>
          </div>
          {!effectiveCollapsed && (
            <div className="min-w-0 flex-1">
              <p className="font-display truncate text-xs font-semibold text-foreground">Permaweld AI</p>
              <p className="truncate text-[0.6rem] tracking-wider text-muted-foreground">Command Center</p>
            </div>
          )}
          {isMobile && (
            <button
              onClick={() => setMobileOpen(false)}
              aria-label="Close navigation"
              className="flex size-8 shrink-0 items-center justify-center rounded-full text-muted-foreground transition-colors hover:bg-surface-muted hover:text-foreground md:hidden"
            >
              <X size={18} />
            </button>
          )}
        </div>

        <nav className="flex-1 space-y-4 overflow-y-auto px-3 pb-4">
          {visibleGroups.map((group) => (
            <div key={group.label}>
              {!effectiveCollapsed && (
                <p className="mb-1.5 px-2 text-[0.65rem] font-semibold tracking-wider text-muted-foreground/70">
                  {group.label}
                </p>
              )}
              <div className="space-y-0.5">
                {group.items.map((item) => {
                  const isActive = pathname === item.href || pathname.startsWith(item.href + "/");
                  if (item.comingSoon) {
                    const content = (
                      <div
                        key={item.href}
                        aria-disabled="true"
                        className="group flex cursor-not-allowed items-center gap-3 rounded-[var(--radius-control)] px-2.5 py-2 text-sm text-muted-foreground/50"
                      >
                        <item.icon size={17} strokeWidth={1.75} />
                        {!effectiveCollapsed && (
                          <>
                            <span className="truncate">{item.label}</span>
                            <Badge variant="neutral" className="ml-auto px-1.5 py-0 text-[0.6rem]">
                              Soon
                            </Badge>
                          </>
                        )}
                      </div>
                    );
                    return effectiveCollapsed ? (
                      <Tooltip key={item.href}>
                        <TooltipTrigger asChild>{content}</TooltipTrigger>
                        <TooltipContent side="right">{item.label} — coming soon</TooltipContent>
                      </Tooltip>
                    ) : (
                      content
                    );
                  }
                  const link = (
                    <Link
                      key={item.href}
                      href={item.href}
                      onClick={handleNavClick}
                      className={cn(
                        "flex items-center gap-3 rounded-[var(--radius-control)] px-2.5 py-2 text-sm font-medium transition-colors",
                        // Visual review pass — was a solid dark-brown
                        // (--primary) fill; replaced with the sage
                        // "business data" identity pair (--nav-active/
                        // --nav-active-soft, app/globals.css) to match the
                        // reference's own lighter .nav.on treatment
                        // (light sage background, sage text/icon — never
                        // a heavy solid-colour pill).
                        isActive
                          ? "bg-[color:var(--nav-active-soft)] text-[color:var(--nav-active)]"
                          : "text-foreground/60 hover:bg-surface-muted hover:text-foreground"
                      )}
                    >
                      <item.icon size={17} strokeWidth={isActive ? 2.25 : 1.75} />
                      {!effectiveCollapsed && <span className="truncate">{item.label}</span>}
                    </Link>
                  );
                  return effectiveCollapsed ? (
                    <Tooltip key={item.href}>
                      <TooltipTrigger asChild>{link}</TooltipTrigger>
                      <TooltipContent side="right">{item.label}</TooltipContent>
                    </Tooltip>
                  ) : (
                    link
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        <div className="border-t border-border px-3 py-3">
          {/* UI-match pass — the reference's icon rail ends in a circular
              profile avatar. Shown only when collapsed (the expanded view
              already has the name/role text block below); real initials
              from the real authenticated user, same AvatarFallback pattern
              TopBar already uses — no new identity concept. */}
          {effectiveCollapsed && user && (
            <Tooltip>
              <TooltipTrigger asChild>
                <div className="mb-2 flex justify-center">
                  <Avatar>
                    <AvatarFallback>{sidebarInitials(user.name)}</AvatarFallback>
                  </Avatar>
                </div>
              </TooltipTrigger>
              <TooltipContent side="right">
                {fullNameTitleCase(user.name)} — {ROLE_LABEL[user.role] ?? user.role}
              </TooltipContent>
            </Tooltip>
          )}
          {!effectiveCollapsed && user && (
            <div className="mb-2 px-2">
              <p className="truncate text-xs font-medium text-foreground">{fullNameTitleCase(user.name)}</p>
              <p className="truncate text-[0.65rem] tracking-wide text-muted-foreground">{ROLE_LABEL[user.role] ?? user.role}</p>
            </div>
          )}
          {/* Master task Part 3 — the manual collapse toggle only makes
              sense at ≥1024px (tablet is always forced to the icon rail,
              mobile is always the full drawer) — hidden, never merely
              disabled, at the two breakpoints where it would do nothing.
              MASTER TASK v2, Part A.2 — the rail is now collapsed by
              default, so this and "Sign out" below are icon-only far more
              often than before. One constant button structure (never
              swapped out for a differently-shaped one depending on state)
              wrapped in the same real Tooltip every nav item above already
              uses for hover discoverability; the label itself stays in the
              DOM at all times (sr-only, not conditionally rendered) so it
              is always reachable by assistive tech and by name, exactly
              like the nav items' own tooltip label is never the only copy
              of that text. */}
          <Tooltip>
            <TooltipTrigger asChild>
              <button
                onClick={toggleSidebar}
                className="hidden w-full items-center gap-3 rounded-[var(--radius-control)] px-2.5 py-2 text-sm text-muted-foreground transition-colors hover:bg-surface-muted hover:text-foreground lg:flex"
              >
                {collapsed ? <PanelLeftOpen size={17} /> : <PanelLeftClose size={17} />}
                <span className={collapsed ? "sr-only" : undefined}>Collapse</span>
              </button>
            </TooltipTrigger>
            <TooltipContent side="right">{collapsed ? "Expand sidebar" : "Collapse sidebar"}</TooltipContent>
          </Tooltip>
          <Tooltip>
            <TooltipTrigger asChild>
              <button
                onClick={handleLogout}
                className="flex w-full items-center gap-3 rounded-[var(--radius-control)] px-2.5 py-2 text-sm text-muted-foreground transition-colors hover:bg-danger-soft hover:text-danger"
              >
                <LogOut size={17} />
                <span className={effectiveCollapsed ? "sr-only" : undefined}>Sign out</span>
              </button>
            </TooltipTrigger>
            <TooltipContent side="right">Sign out</TooltipContent>
          </Tooltip>
        </div>
      </aside>
    </>
  );
}
