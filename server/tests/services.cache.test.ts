import { describe, expect, it, vi } from "vitest";
import { getOrSet, invalidate, resetCache } from "../src/services/cache";

// Phase 14, Part 4 — locks in the existing getOrSet/invalidate behavior
// (unchanged) and the new resetCache() test-isolation helper.

describe("cache", () => {
  it("getOrSet calls the loader once and serves subsequent calls from cache within the TTL", async () => {
    resetCache();
    const loader = vi.fn().mockResolvedValue("value-a");
    const first = await getOrSet("k1", 60_000, loader);
    const second = await getOrSet("k1", 60_000, loader);
    expect(first).toEqual({ value: "value-a", hit: false });
    expect(second).toEqual({ value: "value-a", hit: true });
    expect(loader).toHaveBeenCalledOnce();
  });

  it("invalidate removes only keys matching the given prefix", async () => {
    resetCache();
    await getOrSet("alerts:all:md", 60_000, async () => "md-data");
    await getOrSet("alerts:all:desk1", 60_000, async () => "desk1-data");
    await getOrSet("stock:summary", 60_000, async () => "stock-data");

    invalidate("alerts:");

    const alertsLoader = vi.fn().mockResolvedValue("fresh-md-data");
    const stockLoader = vi.fn().mockResolvedValue("fresh-stock-data");
    const afterInvalidateAlerts = await getOrSet("alerts:all:md", 60_000, alertsLoader);
    const afterInvalidateStock = await getOrSet("stock:summary", 60_000, stockLoader);

    expect(afterInvalidateAlerts.hit).toBe(false); // was invalidated, real reload
    expect(afterInvalidateStock.hit).toBe(true); // untouched by the "alerts:" prefix
    expect(stockLoader).not.toHaveBeenCalled();
  });

  it("resetCache clears every entry regardless of prefix", async () => {
    await getOrSet("a", 60_000, async () => 1);
    await getOrSet("b", 60_000, async () => 2);
    resetCache();
    const loader = vi.fn().mockResolvedValue(999);
    const result = await getOrSet("a", 60_000, loader);
    expect(result).toEqual({ value: 999, hit: false });
    expect(loader).toHaveBeenCalledOnce();
  });
});
