import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import fs from "fs";

// MASTER TASK v4, Phase 8 — centralized schedule config. Every test
// points OVERRIDES_PATH-equivalent reads/writes at a tmp file via
// mocking `fs` directly (the module resolves its real path once at
// import time via path.resolve(__dirname, ...), so tests mock the fs
// calls themselves rather than the path).

vi.mock("fs");

describe("scheduleConfig", () => {
  beforeEach(() => {
    vi.resetModules();
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  describe("getScheduleFor", () => {
    it("returns the real default when no overrides file exists", async () => {
      vi.mocked(fs.readFileSync).mockImplementation(() => {
        throw new Error("ENOENT");
      });
      const { getScheduleFor } = await import("../src/config/scheduleConfig");
      expect(getScheduleFor("morningBriefing")).toBe("30 8 * * *");
      expect(getScheduleFor("businessReportDigest")).toBe("0 19 * * 1-6");
      expect(getScheduleFor("core.dailyAlertCheck")).toBe("0 9 * * *");
      expect(getScheduleFor("stockManagerEmailFetch")).toBe("30 10 * * 1-6");
      expect(getScheduleFor("core.autoStockReport")).toBe("0 8 * * 1");
    });

    it("returns a valid real override when one is set", async () => {
      vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify({ overrides: { morningBriefing: "0 9 * * *" } }));
      const { getScheduleFor } = await import("../src/config/scheduleConfig");
      expect(getScheduleFor("morningBriefing")).toBe("0 9 * * *");
    });

    it("falls back to the default when the override is syntactically invalid (fail open)", async () => {
      vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify({ overrides: { morningBriefing: "not a cron expression" } }));
      const { getScheduleFor } = await import("../src/config/scheduleConfig");
      expect(getScheduleFor("morningBriefing")).toBe("30 8 * * *");
    });

    it("falls back to defaults when the overrides file is corrupt JSON (fail open)", async () => {
      vi.mocked(fs.readFileSync).mockReturnValue("{not valid json");
      const { getScheduleFor } = await import("../src/config/scheduleConfig");
      expect(getScheduleFor("morningBriefing")).toBe("30 8 * * *");
    });

    it("throws for an unregistered job key — never silently treated as unscheduled", async () => {
      vi.mocked(fs.readFileSync).mockImplementation(() => {
        throw new Error("ENOENT");
      });
      const { getScheduleFor } = await import("../src/config/scheduleConfig");
      expect(() => getScheduleFor("not_a_real_job")).toThrow();
    });
  });

  describe("listSchedules", () => {
    it("lists every default with no override when the file is absent", async () => {
      vi.mocked(fs.readFileSync).mockImplementation(() => {
        throw new Error("ENOENT");
      });
      const { listSchedules } = await import("../src/config/scheduleConfig");
      const list = listSchedules();
      const briefing = list.find((s) => s.jobKey === "morningBriefing");
      expect(briefing).toEqual({ jobKey: "morningBriefing", defaultCron: "30 8 * * *", overrideCron: null, effectiveCron: "30 8 * * *" });
    });

    it("shows a real override alongside its default", async () => {
      vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify({ overrides: { morningBriefing: "0 9 * * *" } }));
      const { listSchedules } = await import("../src/config/scheduleConfig");
      const briefing = listSchedules().find((s) => s.jobKey === "morningBriefing");
      expect(briefing).toEqual({ jobKey: "morningBriefing", defaultCron: "30 8 * * *", overrideCron: "0 9 * * *", effectiveCron: "0 9 * * *" });
    });
  });

  describe("setScheduleOverride", () => {
    it("writes a real, valid override", async () => {
      vi.mocked(fs.readFileSync).mockImplementation(() => {
        throw new Error("ENOENT");
      });
      const writeSpy = vi.mocked(fs.writeFileSync);
      const { setScheduleOverride } = await import("../src/config/scheduleConfig");
      setScheduleOverride("morningBriefing", "0 9 * * *");
      expect(writeSpy).toHaveBeenCalledTimes(1);
      const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
      expect(written.overrides.morningBriefing).toBe("0 9 * * *");
    });

    it("rejects an invalid cron expression, never writing it", async () => {
      vi.mocked(fs.readFileSync).mockImplementation(() => {
        throw new Error("ENOENT");
      });
      const { setScheduleOverride } = await import("../src/config/scheduleConfig");
      expect(() => setScheduleOverride("morningBriefing", "not a cron expression")).toThrow();
      expect(fs.writeFileSync).not.toHaveBeenCalled();
    });

    it("rejects an unknown job key", async () => {
      vi.mocked(fs.readFileSync).mockImplementation(() => {
        throw new Error("ENOENT");
      });
      const { setScheduleOverride } = await import("../src/config/scheduleConfig");
      expect(() => setScheduleOverride("not_a_real_job", "0 9 * * *")).toThrow();
    });
  });

  describe("clearScheduleOverride", () => {
    it("removes a real existing override", async () => {
      vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify({ overrides: { morningBriefing: "0 9 * * *" } }));
      const writeSpy = vi.mocked(fs.writeFileSync);
      const { clearScheduleOverride } = await import("../src/config/scheduleConfig");
      clearScheduleOverride("morningBriefing");
      const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
      expect(written.overrides.morningBriefing).toBeUndefined();
    });
  });
});
