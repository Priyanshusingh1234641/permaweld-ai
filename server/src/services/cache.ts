interface Entry {
  ts: number;
  value: unknown;
}

const store = new Map<string, Entry>();

export async function getOrSet<T>(key: string, ttlMs: number, loader: () => Promise<T>): Promise<{ value: T; hit: boolean }> {
  const now = Date.now();
  const existing = store.get(key);
  if (existing && now - existing.ts < ttlMs) {
    return { value: existing.value as T, hit: true };
  }
  const value = await loader();
  store.set(key, { ts: now, value });
  return { value, hit: false };
}

export function invalidate(prefix: string) {
  for (const key of store.keys()) {
    if (key.startsWith(prefix)) store.delete(key);
  }
}

// Phase 14, Part 4 — test-isolation helper only. Not called anywhere in
// production code; clears the entire in-memory store, since this module's
// singleton Map persists across test cases within the same process
// (Phase 13's PHASE13_KNOWN_LIMITATIONS.md #5).
export function resetCache() {
  store.clear();
}
