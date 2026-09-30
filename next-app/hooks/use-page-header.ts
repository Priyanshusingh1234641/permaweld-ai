"use client";
import * as React from "react";
import { useUiStore } from "@/stores/ui-store";

export function usePageHeader(title: string, subtitle?: string) {
  const setPageHeader = useUiStore((s) => s.setPageHeader);
  React.useEffect(() => {
    setPageHeader(title, subtitle);
  }, [title, subtitle, setPageHeader]);
}
