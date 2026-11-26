import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// Fix, 2026-11-26 — tallyIngestion (10:45am) and stockMasterSync
// (10:30am) share one Tally-connection lock. Before this fix, each
// scheduler fired its OWN independent startup catch-up the moment
// FastAPI became healthy, racing each other for the lock — whichever one
// lost saw "already_running" and (at the time) gave up outright. The fix
// has index.ts sequence them explicitly instead: stockMasterSync's
// catch-up must run to completion BEFORE tallyIngestion's own catch-up
// even starts. This test exercises exactly that sequencing contract —
// not index.ts itself (which also binds a real port), but the same two
// exported catchUp*IfNeeded() functions index.ts calls, in the same
// order, asserting tallyIngestion's start never happens until
// stockMasterSync's own run has fully finished.

const pyClientPost = vi.fn();
const pyClientGet = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: pyClientPost, get: pyClientGet },
}));

describe("sequenced startup catch-up (stockMasterSync then tallyIngestion)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
    vi.doUnmock("node-cron");
    vi.useFakeTimers();
    vi.setSystemTime(new Date(2026, 10, 26, 11, 0)); // Thu Nov 26 2026, 11:00 AM — after both 10:30am and 10:45am
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("runs stockMasterSync's catch-up to completion before tallyIngestion's catch-up even starts", async () => {
    const order: string[] = [];
    let resolveStockMasterStatus!: (v: unknown) => void;

    pyClientGet.mockImplementation((path: string) => {
      if (path === "/health") return Promise.resolve({ status: "ok" });
      if (path === "/tally-connect/sync-status") {
        // Both jobs poll this SAME endpoint, keyed by job type — whichever
        // one is "in flight" right now is the one whose status this
        // returns. Since they're sequenced, there's never ambiguity about
        // which job is currently polling.
        if (order.includes("stockMasterSync:started") && !order.includes("stockMasterSync:finished")) {
          return new Promise((resolve) => {
            resolveStockMasterStatus = () => {
              order.push("stockMasterSync:finished");
              resolve({ stock_master_sync: { status: "success", result: { status: "OK", records_fetched: 1, records_added: 1, duplicates_skipped: 0, errors: [] } } });
            };
          });
        }
        return Promise.resolve({ tally_ingestion: { status: "success", result: { status: "OK", records_fetched: 1, records_added: 1, duplicates_skipped: 0, errors: [] } } });
      }
      throw new Error(`unexpected get to ${path}`);
    });

    pyClientPost.mockImplementation((path: string) => {
      if (path === "/tally-connect/stock-master-sync/background") {
        order.push("stockMasterSync:started");
        return Promise.resolve({ status: "started" });
      }
      if (path === "/tally-connect/ingest-historical/background") {
        order.push("tallyIngestion:started");
        return Promise.resolve({ status: "started" });
      }
      if (path === "/data-accuracy/rebuild?role=md") return Promise.resolve({ status: "OK", errors: [] });
      if (path === "/smart-stock/check-alerts?role=md") return Promise.resolve({ status: "OK", queued: [] });
      throw new Error(`unexpected post to ${path}`);
    });

    const { catchUpStockMasterSyncIfNeeded } = await import("../src/services/stockMasterSyncScheduler");
    const { catchUpTallyIngestionIfNeeded } = await import("../src/services/tallyIngestionScheduler");

    const sequenced = (async () => {
      await catchUpStockMasterSyncIfNeeded();
      await catchUpTallyIngestionIfNeeded();
    })();

    // Let stockMasterSync's own catch-up reach its in-flight status poll.
    await vi.advanceTimersByTimeAsync(50);
    expect(order).toEqual(["stockMasterSync:started"]);
    expect(pyClientPost).not.toHaveBeenCalledWith("/tally-connect/ingest-historical/background", {}); // tallyIngestion must NOT have started yet

    // Now let stockMasterSync's run actually finish.
    resolveStockMasterStatus(undefined);
    await vi.advanceTimersByTimeAsync(50);
    await sequenced;

    expect(order).toEqual(["stockMasterSync:started", "stockMasterSync:finished", "tallyIngestion:started"]);
  });
});
