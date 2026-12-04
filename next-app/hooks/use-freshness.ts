import { useQuery } from "@tanstack/react-query";
import { getTallyFreshness } from "@/lib/api/freshness";

// Short staleTime (matches the Express/FastAPI cache's own ~60s) — this
// is meant to reflect "how long ago did the sync job run," not a
// slow-changing business figure.
export function useTallyFreshness() {
  return useQuery({ queryKey: ["tally-freshness"], queryFn: getTallyFreshness, staleTime: 60_000 });
}
