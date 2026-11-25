import * as React from "react";
import { cn } from "@/lib/utils/cn";

// Dashboard 3D/motion redesign — hover-lift (reference: .card/.card:hover,
// exact translateY(-6px) + shadow swap). Default "lift" is a deliberate,
// explicit instruction (not an oversight): every real route already sits
// inside .ai-workspace, so this is the app's new default card hover
// everywhere a real page renders a bare Card. The underlying CSS rules
// (app/globals.css's .card-hover-lift/.card-hover-shadow) only ever fire
// inside .ai-workspace, so this prop is inert anywhere outside it.
// "shadow": shadow-only, no translateY — for large table/form/chart cards
// where a 6px lift would visually jump table rows or chart content.
// "none": no hover feedback at all.
export type CardHoverVariant = "lift" | "shadow" | "none";

const HOVER_CLASS: Record<CardHoverVariant, string> = {
  lift: "card-hover-lift",
  shadow: "card-hover-shadow",
  none: "",
};

export function Card({
  className,
  hoverLift = "lift",
  ...props
}: React.HTMLAttributes<HTMLDivElement> & { hoverLift?: CardHoverVariant }) {
  return (
    <div
      className={cn(
        "rounded-[var(--radius-card)] border border-border bg-surface shadow-card",
        HOVER_CLASS[hoverLift],
        className
      )}
      {...props}
    />
  );
}

export function CardHeader({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("flex flex-col gap-1 p-5 pb-3", className)} {...props} />;
}

export function CardTitle({ className, ...props }: React.HTMLAttributes<HTMLHeadingElement>) {
  return <h3 className={cn("font-display text-sm font-semibold tracking-tight text-foreground", className)} {...props} />;
}

export function CardDescription({ className, ...props }: React.HTMLAttributes<HTMLParagraphElement>) {
  return <p className={cn("text-xs text-muted-foreground", className)} {...props} />;
}

export function CardContent({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("p-5 pt-0", className)} {...props} />;
}

export function CardFooter({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("flex items-center p-5 pt-0", className)} {...props} />;
}
