import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Phase 23 — Continuous Learning Foundation. Mounts the REAL learning
// router with pyClient mocked — no real FastAPI call, no real business
// data touched by this test file.

const pyClientPost = vi.fn().mockResolvedValue({ ok: true });

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: pyClientPost, get: vi.fn() },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: learningRoutes } = await import("../src/routes/learning.routes");
  const app = express();
  app.use(express.json());
  app.use("/api/learning", learningRoutes);
  return app;
}

describe("Learning Intelligence routes — md-only", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("returns 401 with no token on every route", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/readiness");
    expect(res.status).toBe(401);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("returns 403 for desk1 (md-only)", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/readiness").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("md can fetch training readiness, proxied with the real role from the JWT", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/readiness").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/learning/readiness", { role: "md" });
  });

  it("md can trigger recommendation evidence capture", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/learning/evidence/capture-recommendations")
      .set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/learning/evidence/capture-recommendations", {
      role: "md",
      triggered_by: "manual",
    });
  });

  it("returns 401 for dataset-readiness with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/dataset-readiness");
    expect(res.status).toBe(401);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("returns 403 for dataset-readiness for a non-md role", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/dataset-readiness").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("md can fetch dataset readiness, proxied with the real role from the JWT", async () => {
    pyClientPost.mockResolvedValue({ total_examples: 11, threshold_status: "THRESHOLD_NOT_DEFINED", blockers: ["NO_OUTCOMES"] });
    const app = await makeApp();
    const res = await request(app).get("/api/learning/dataset-readiness").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(res.body.threshold_status).toBe("THRESHOLD_NOT_DEFINED");
    expect(pyClientPost).toHaveBeenCalledWith("/learning/dataset-readiness", { role: "md" });
  });

  it("returns 401 for training-candidates with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/training-candidates");
    expect(res.status).toBe(401);
  });

  it("returns 403 for training-candidates for a non-md role", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/training-candidates").set("Authorization", `Bearer ${tokenFor("desk3")}`);
    expect(res.status).toBe(403);
  });

  it("md can fetch the training-candidate export, always labeled TRAINING_CANDIDATE, never TRAINED_DATA", async () => {
    pyClientPost.mockResolvedValue({ export_type: "TRAINING_CANDIDATE", candidate_count: 0, candidates: [] });
    const app = await makeApp();
    const res = await request(app).get("/api/learning/training-candidates").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(res.body.export_type).toBe("TRAINING_CANDIDATE");
    expect(pyClientPost).toHaveBeenCalledWith("/learning/training-candidates", { role: "md" });
  });

  it("returns 401 for observations/sweep with no token", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/learning/observations/sweep");
    expect(res.status).toBe(401);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("returns 403 for observations/sweep for a non-md role", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/learning/observations/sweep")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("md can trigger the Phase 34 automatic observation sweep, proxied with the real role from the JWT", async () => {
    pyClientPost.mockResolvedValue({ checked: 3, counts: { OBSERVED: 1, NO_RELIABLE_OUTCOME_SOURCE: 2 } });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/learning/observations/sweep")
      .set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(res.body.checked).toBe(3);
    expect(pyClientPost).toHaveBeenCalledWith("/learning/observations/sweep", { role: "md" });
  });

  it("md can list evidence", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/evidence").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/learning/evidence/list", { role: "md" });
  });

  it("md can mark a recommendation viewed, forwarding username from the JWT", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/learning/recommendations/abc123/view")
      .set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/learning/recommendations/abc123/view", {
      role: "md",
      username: "test_md",
    });
  });

  it("md can record feedback with a valid decision", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/learning/recommendations/abc123/feedback")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ decision: "ACCEPTED" });
    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/learning/recommendations/abc123/feedback", {
      role: "md",
      username: "test_md",
      decision: "ACCEPTED",
    });
  });

  it("rejects an invalid feedback decision before reaching FastAPI", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/learning/recommendations/abc123/feedback")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ decision: "MAYBE" });
    expect(res.status).toBe(400);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("forwards a real FastAPI error status (e.g. 404 unknown evidence_id) instead of collapsing to 500", async () => {
    pyClientPost.mockRejectedValueOnce({ response: { status: 404, data: { detail: "Unknown evidence_id: nope" } } });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/learning/recommendations/nope/view")
      .set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(404);
    expect(res.body).toEqual({ detail: "Unknown evidence_id: nope" });
  });

  // Phase 24 — manual outcome + dataset endpoints.
  it("md can record a manual outcome with a valid status, forwarding username/role from the JWT", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/learning/recommendations/abc123/outcome")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ outcome: "SUCCESS", explanation: "Customer paid." });
    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/learning/recommendations/abc123/outcome", {
      role: "md",
      username: "test_md",
      outcome: "SUCCESS",
      explanation: "Customer paid.",
      confirm_correction: false,
    });
  });

  it("rejects an invalid manual outcome status before reaching FastAPI", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/learning/recommendations/abc123/outcome")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ outcome: "MAYBE" });
    expect(res.status).toBe(400);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("desk1 cannot record a manual outcome (md-only)", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/learning/recommendations/abc123/outcome")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send({ outcome: "SUCCESS", explanation: "Customer paid." });
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  // Phase 36A, Part 5/19 — a real outcome must carry a real explanation.
  it("rejects a blank explanation before reaching FastAPI", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/learning/recommendations/abc123/outcome")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ outcome: "SUCCESS", explanation: "   " });
    expect(res.status).toBe(400);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("rejects a missing explanation before reaching FastAPI", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/learning/recommendations/abc123/outcome")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ outcome: "FAILURE" });
    expect(res.status).toBe(400);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  // Phase 36A, Part 11 — duplicate outcome protection: FastAPI's 409 is
  // forwarded verbatim, never collapsed to a generic 500.
  it("forwards a 409 (existing outcome) from FastAPI without masking it as a 500", async () => {
    pyClientPost.mockRejectedValue({
      response: { status: 409, data: { message: "already recorded", existing_outcome_status: "SUCCESS" } },
    });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/learning/recommendations/abc123/outcome")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ outcome: "FAILURE", explanation: "Trying again by mistake." });
    expect(res.status).toBe(409);
    expect(res.body.existing_outcome_status).toBe("SUCCESS");
  });

  it("forwards confirm_correction through to FastAPI when the MD explicitly confirms a correction", async () => {
    pyClientPost.mockResolvedValue({ ok: true });
    const app = await makeApp();
    await request(app)
      .post("/api/learning/recommendations/abc123/outcome")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ outcome: "FAILURE", explanation: "Correcting the earlier record.", confirm_correction: true });
    expect(pyClientPost).toHaveBeenCalledWith(
      "/learning/recommendations/abc123/outcome",
      expect.objectContaining({ confirm_correction: true })
    );
  });

  it("md can fetch the learning dataset", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/dataset").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/learning/dataset", { role: "md" });
  });

  // Phase 25 — Dataset Quality Validator endpoint.
  it("md can run the dataset quality validator", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/validate").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/learning/validate", { role: "md" });
  });

  it("desk1 cannot run the dataset quality validator (md-only)", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/validate").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  // Phase 26 — bundled accumulation/pending-feedback/lifecycle endpoint.
  it("md can fetch the bundled learning operations view", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/operations").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/learning/operations", { role: "md" });
  });

  it("desk1 cannot fetch the bundled learning operations view (md-only)", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/operations").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("returns 401 with no token on the operations route", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/operations");
    expect(res.status).toBe(401);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  // Phase 30 — point-in-time observation leakage validation + granular
  // training-readiness status.
  it("md can fetch point-in-time status", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/point-in-time-status").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/learning/point-in-time-status", { role: "md" });
  });

  it("desk1 cannot fetch point-in-time status (md-only)", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/point-in-time-status").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("returns 401 with no token on the point-in-time-status route", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/point-in-time-status");
    expect(res.status).toBe(401);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  // Phase 31 — training eligibility gate + model registry read-only views.
  it("md can fetch training eligibility", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/training-eligibility").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/learning/training-eligibility", { role: "md" });
  });

  it("desk1 cannot fetch training eligibility (md-only)", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/training-eligibility").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("returns 401 with no token on the training-eligibility route", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/training-eligibility");
    expect(res.status).toBe(401);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("md can fetch the model registry", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/model-registry").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/learning/model-registry", { role: "md" });
  });

  it("desk1 cannot fetch the model registry (md-only)", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/model-registry").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("returns 401 with no token on the model-registry route", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/model-registry");
    expect(res.status).toBe(401);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  // Phase 26, Part 7 — Express-process-local scheduler/collection health.
  // No FastAPI round-trip, so pyClient must never be called for this route.
  it("md can fetch scheduler/collection health (no FastAPI round-trip)", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/collection-health").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(res.body).toHaveProperty("snapshotScheduler");
    expect(res.body).toHaveProperty("learningCapture");
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("desk1 cannot fetch scheduler/collection health (md-only)", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/collection-health").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
  });

  it("returns 401 with no token on the collection-health route", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/learning/collection-health");
    expect(res.status).toBe(401);
  });
});
