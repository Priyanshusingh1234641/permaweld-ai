"use client";
import * as React from "react";
import { useRouter } from "next/navigation";
import { Search } from "lucide-react";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { useUiStore } from "@/stores/ui-store";
import { useAuthStore } from "@/stores/auth-store";
import { ALL_NAV_ITEMS } from "./nav-config";

// Part 23 — command/search interface scoped to real navigation only. No
// fake global data search: there is no wired backend search API for this
// app's pages, so this never pretends to search business records (see
// PHASE8_FRONTEND_ARCHITECTURE_AUDIT.md §7 on not fabricating capability).
export function CommandBar() {
  const open = useUiStore((s) => s.commandOpen);
  const setOpen = useUiStore((s) => s.setCommandOpen);
  const [query, setQuery] = React.useState("");
  const router = useRouter();
  const role = useAuthStore((s) => s.user?.role);

  React.useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen(!open);
      }
      if (e.key === "Escape") setOpen(false);
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, setOpen]);

  function handleOpenChange(next: boolean) {
    setOpen(next);
    if (!next) setQuery("");
  }

  // Phase 15, Part 10 — same role filter as the sidebar (each item's own
  // `roles`, copied from its destination page's real RequireRole gate):
  // Cmd-K previously matched by text against every item regardless of role.
  const results = ALL_NAV_ITEMS.filter(
    (item) => (role ? item.roles.includes(role) : false) && item.label.toLowerCase().includes(query.toLowerCase())
  );

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent className="top-[20%] max-w-lg translate-y-0 p-0">
        <DialogTitle className="sr-only">Search pages</DialogTitle>
        <div className="flex items-center gap-2 border-b border-border px-4 py-3">
          <Search className="size-4 text-muted-foreground" />
          <Input
            autoFocus
            placeholder="Search pages…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="h-8 border-none px-0 shadow-none focus-visible:ring-0"
          />
          <kbd className="rounded border border-border bg-surface-muted px-1.5 py-0.5 text-[0.65rem] text-muted-foreground">
            Esc
          </kbd>
        </div>
        <div className="max-h-80 overflow-y-auto p-2">
          {results.length === 0 && <p className="px-2 py-6 text-center text-sm text-muted-foreground">No pages found.</p>}
          {results.map((item) => (
            <button
              key={item.href}
              disabled={item.comingSoon}
              onClick={() => {
                if (item.comingSoon) return;
                setOpen(false);
                router.push(item.href);
              }}
              className="flex w-full items-center gap-3 rounded-[var(--radius-control)] px-3 py-2 text-left text-sm text-foreground transition-colors hover:bg-surface-muted disabled:cursor-not-allowed disabled:opacity-40"
            >
              <item.icon className="size-4 text-muted-foreground" />
              <span className="flex-1">{item.label}</span>
              {item.comingSoon && (
                <Badge variant="neutral" className="px-1.5 py-0 text-[0.6rem]">
                  Soon
                </Badge>
              )}
            </button>
          ))}
        </div>
      </DialogContent>
    </Dialog>
  );
}
