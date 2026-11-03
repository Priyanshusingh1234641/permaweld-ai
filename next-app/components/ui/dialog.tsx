"use client";
import * as React from "react";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { cn } from "@/lib/utils/cn";

export const Dialog = DialogPrimitive.Root;
export const DialogTrigger = DialogPrimitive.Trigger;
export const DialogClose = DialogPrimitive.Close;

// Step 4 (AI surfaces) — "panel" is a docked-chat variant for
// VoiceAssistant: same Radix Dialog primitive underneath (focus trap /
// Escape / aria unchanged), just different positioning + a near-invisible
// desktop backdrop so it reads as a docked side panel (reference: .chat)
// rather than a centered modal. "center" (default) is byte-identical to
// every existing caller (Voice Assistant's previous look, plus every other
// Dialog in the app) — nothing about the default variant changed.
export type DialogContentVariant = "center" | "panel";

export function DialogContent({
  className,
  children,
  variant = "center",
  ...props
}: React.ComponentPropsWithoutRef<typeof DialogPrimitive.Content> & { variant?: DialogContentVariant }) {
  return (
    <DialogPrimitive.Portal>
      <DialogPrimitive.Overlay
        className={cn(
          "dialog-overlay fixed inset-0 z-50",
          // Live-review fix — bg-black/30 (the previous fix, replacing
          // the old fully-invisible lg:bg-black/0) read as "the page goes
          // dark/unreadable," the opposite problem: this Dialog only ever
          // renders the panel variant when the real docked mode (hooks/
          // use-voice-dock-state.ts) is NOT active (voice-assistant.tsx
          // gates its own <Dialog open> on `!isDocked`), so "panel" here
          // always means "overlaying, not reflowing" at a narrow (<1440px)
          // viewport — it still needs a faint cue that something is
          // covering the page, just not a dark one; the reference itself
          // never dims the page at all. bg-black/10 is barely perceptible
          // while still being closable by clicking it (Radix's own
          // default overlay-click-to-close), keeping the page genuinely
          // readable underneath.
          variant === "panel" ? "bg-black/10" : "bg-black/40"
        )}
      />
      <DialogPrimitive.Content
        className={cn(
          "fixed z-50 border border-border bg-surface shadow-popover focus:outline-none",
          variant === "center" &&
            "dialog-content left-1/2 top-1/2 w-full max-w-md -translate-x-1/2 -translate-y-1/2 rounded-[var(--radius-card)] p-6",
          variant === "panel" &&
            // Mobile (<1024px): bottom sheet, safe-area aware, max 80vh,
            // the caller supplies its own scrollable message area inside.
            // Desktop (>=1024px, Tailwind's `lg`): right-docked full-height
            // panel, matching the reference's own 380px chat column.
            "dialog-content-panel inset-x-0 bottom-0 flex max-h-[80vh] w-full flex-col rounded-t-[var(--radius-card)] p-0 pb-[env(safe-area-inset-bottom)] pl-[max(0px,env(safe-area-inset-left))] pr-[max(0px,env(safe-area-inset-right))] lg:inset-y-0 lg:right-0 lg:left-auto lg:bottom-auto lg:h-full lg:max-h-none lg:w-[380px] lg:rounded-none lg:rounded-l-[var(--radius-card)] lg:border-l lg:pb-0 lg:pl-0 lg:pr-0",
          className
        )}
        {...props}
      >
        {children}
        {variant === "center" && (
          <DialogPrimitive.Close className="absolute right-4 top-4 rounded-sm text-muted-foreground opacity-70 transition-opacity hover:opacity-100 focus-visible:outline-none">
            <X className="size-4" />
            <span className="sr-only">Close</span>
          </DialogPrimitive.Close>
        )}
      </DialogPrimitive.Content>
    </DialogPrimitive.Portal>
  );
}

export function DialogHeader({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("mb-4 flex flex-col gap-1.5", className)} {...props} />;
}

export function DialogTitle({ className, ...props }: React.ComponentPropsWithoutRef<typeof DialogPrimitive.Title>) {
  return <DialogPrimitive.Title className={cn("font-display text-base font-semibold text-foreground", className)} {...props} />;
}

export function DialogDescription({ className, ...props }: React.ComponentPropsWithoutRef<typeof DialogPrimitive.Description>) {
  return <DialogPrimitive.Description className={cn("text-sm text-muted-foreground", className)} {...props} />;
}

export function DialogFooter({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("mt-6 flex justify-end gap-2", className)} {...props} />;
}
