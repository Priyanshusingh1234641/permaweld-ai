import { apiGet } from "./client";
import type { TallyFreshness } from "@/types/freshness";

export function getTallyFreshness() {
  return apiGet<TallyFreshness>("/api/freshness");
}
