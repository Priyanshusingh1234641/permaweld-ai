import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// Phase 64 — isJobEnabled() is the one function every scheduler calls
// before doing real work. Its fail-open behavior (a config-check error
// must never silently disable an automation nobody asked to disable) is
// the single most safety-relevant property of this file.

const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: (...args: unknown[]) => pyClientPost(...args) },
}));

describe("isJobEnabled", () => {
  beforeEach(() => {
    vi.resetModules();
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("returns true when the job is explicitly enabled", async () => {
    pyClientPost.mockResolvedValue({ jobs: { collectionFollowup: { enabled: true } } });
    const { isJobEnabled } = await import("../src/services/automationConfigClient");
    expect(await isJobEnabled("collectionFollowup")).toBe(true);
  });

  it("returns false when the job is explicitly disabled", async () => {
    pyClientPost.mockResolvedValue({ jobs: { collectionFollowup: { enabled: false } } });
    const { isJobEnabled } = await import("../src/services/automationConfigClient");
    expect(await isJobEnabled("collectionFollowup")).toBe(false);
  });

  it("defaults to enabled for a job key not present in the response", async () => {
    pyClientPost.mockResolvedValue({ jobs: {} });
    const { isJobEnabled } = await import("../src/services/automationConfigClient");
    expect(await isJobEnabled("neverConfiguredJob")).toBe(true);
  });

  it("fails OPEN (enabled) when the config check itself throws — a transient error must never silently disable an automation", async () => {
    pyClientPost.mockRejectedValue(new Error("ECONNREFUSED"));
    const { isJobEnabled } = await import("../src/services/automationConfigClient");
    expect(await isJobEnabled("collectionFollowup")).toBe(true);
  });

  it("fails OPEN when the response is malformed (no jobs field at all)", async () => {
    pyClientPost.mockResolvedValue({ unexpected: "shape" });
    const { isJobEnabled } = await import("../src/services/automationConfigClient");
    expect(await isJobEnabled("collectionFollowup")).toBe(true);
  });

  it("calls the real endpoint as the trusted internal scheduler caller (role=md, no username — matching every other scheduler-originated FastAPI call)", async () => {
    pyClientPost.mockResolvedValue({ jobs: {} });
    const { isJobEnabled } = await import("../src/services/automationConfigClient");
    await isJobEnabled("snapshot");
    expect(pyClientPost).toHaveBeenCalledWith("/agent-core/operations/automation-config", { role: "md" });
  });
});
