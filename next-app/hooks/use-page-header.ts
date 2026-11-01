"use client";
import * as React from "react";
import { useUiStore } from "@/stores/ui-store";

// Visual review pass — `minimal` (new, optional, defaults false so every
// existing caller is unaffected) tells TopBar this page already renders
// its own greeting block (DeskPageHeader or /dashboard's own header),
// so TopBar should hide its own title/subtitle/search/bell rather than
// showing a second, duplicate copy of the same chrome.
export function usePageHeader(title: string, subtitle?: string, minimal?: boolean) {
  const setPageHeader = useUiStore((s) => s.setPageHeader);
  React.useEffect(() => {
    setPageHeader(title, subtitle, minimal);
  }, [title, subtitle, minimal, setPageHeader]);
}
