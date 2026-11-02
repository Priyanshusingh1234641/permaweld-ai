"use client";
import * as React from "react";
import { useUiStore } from "@/stores/ui-store";

// MASTER TASK v2, Part A.3 — `greeting` (optional, defaults false so every
// existing caller is unaffected) tells TopBar to render a real
// "{greeting}, {firstName}" + role line instead of the plain title/
// subtitle strings — used only by the 5 "home" pages (/dashboard + the 4
// desk pages). `subtitle` in greeting mode is an optional short extra
// (e.g. "FY 2026-27") appended after the role label, not a page
// description. See stores/ui-store.ts's pageHeaderGreeting doc comment.
export function usePageHeader(title: string, subtitle?: string, greeting?: boolean) {
  const setPageHeader = useUiStore((s) => s.setPageHeader);
  React.useEffect(() => {
    setPageHeader(title, subtitle, greeting);
  }, [title, subtitle, greeting, setPageHeader]);
}
