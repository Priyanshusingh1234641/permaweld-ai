"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { LogOut, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { getVisibleNavGroups } from "./nav-config";
import { useUiStore } from "@/stores/ui-store";
import { useAuthStore } from "@/stores/auth-store";
import { useLogout } from "@/hooks/use-logout";
import { cn } from "@/lib/utils/cn";
import { Badge } from "@/components/ui/badge";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";

function sidebarInitials(name: string) {
  return name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join("");
}

export function Sidebar() {
  const pathname = usePathname();
  const collapsed = useUiStore((s) => s.sidebarCollapsed);
  const toggleSidebar = useUiStore((s) => s.toggleSidebar);
  const user = useAuthStore((s) => s.user);
  const handleLogout = useLogout();
  // Phase 15, Part 10 — only render nav items this role's own destination
  // pages actually permit (was previously every item, for every role,
  // relying entirely on each page's own RequireRole to bounce an
  // unauthorized click to /unavailable — that backend/page enforcement is
  // unchanged; this only affects what's shown as a link in the first place).
  const visibleGroups = getVisibleNavGroups(user?.role);

  return (
    <aside
      className={cn(
        "flex h-screen shrink-0 flex-col border-r border-border bg-surface transition-[width] duration-200",
        collapsed ? "w-[68px]" : "w-64"
      )}
    >
      <div className="flex items-center gap-3 px-4 py-5">
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-primary text-primary-foreground">
          <span className="font-display text-sm font-bold">PW</span>
        </div>
        {!collapsed && (
          <div className="min-w-0">
            <p className="font-display truncate text-sm font-semibold text-foreground">Permaweld AI</p>
            <p className="truncate text-[0.65rem] uppercase tracking-wider text-muted-foreground">Command Center</p>
          </div>
        )}
      </div>

      <nav className="flex-1 space-y-4 overflow-y-auto px-3 pb-4">
        {visibleGroups.map((group) => (
          <div key={group.label}>
            {!collapsed && (
              <p className="mb-1.5 px-2 text-[0.65rem] font-semibold uppercase tracking-wider text-muted-foreground/70">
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
                      {!collapsed && (
                        <>
                          <span className="truncate">{item.label}</span>
                          <Badge variant="neutral" className="ml-auto px-1.5 py-0 text-[0.6rem]">
                            Soon
                          </Badge>
                        </>
                      )}
                    </div>
                  );
                  return collapsed ? (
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
                    className={cn(
                      "flex items-center gap-3 rounded-[var(--radius-control)] px-2.5 py-2 text-sm font-medium transition-colors",
                      isActive
                        ? "bg-primary text-primary-foreground"
                        : "text-foreground/70 hover:bg-surface-muted hover:text-foreground"
                    )}
                  >
                    <item.icon size={17} strokeWidth={isActive ? 2.25 : 1.75} />
                    {!collapsed && <span className="truncate">{item.label}</span>}
                  </Link>
                );
                return collapsed ? (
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
        {collapsed && user && (
          <Tooltip>
            <TooltipTrigger asChild>
              <div className="mb-2 flex justify-center">
                <Avatar>
                  <AvatarFallback>{sidebarInitials(user.name)}</AvatarFallback>
                </Avatar>
              </div>
            </TooltipTrigger>
            <TooltipContent side="right">
              {user.name} — {user.role}
            </TooltipContent>
          </Tooltip>
        )}
        {!collapsed && user && (
          <div className="mb-2 px-2">
            <p className="truncate text-xs font-medium text-foreground">{user.name}</p>
            <p className="truncate text-[0.65rem] uppercase tracking-wide text-muted-foreground">{user.role}</p>
          </div>
        )}
        <button
          onClick={toggleSidebar}
          className="flex w-full items-center gap-3 rounded-[var(--radius-control)] px-2.5 py-2 text-sm text-muted-foreground transition-colors hover:bg-surface-muted hover:text-foreground"
        >
          {collapsed ? <PanelLeftOpen size={17} /> : <PanelLeftClose size={17} />}
          {!collapsed && "Collapse"}
        </button>
        <button
          onClick={handleLogout}
          className="flex w-full items-center gap-3 rounded-[var(--radius-control)] px-2.5 py-2 text-sm text-muted-foreground transition-colors hover:bg-danger-soft hover:text-danger"
        >
          <LogOut size={17} />
          {!collapsed && "Sign out"}
        </button>
      </div>
    </aside>
  );
}
