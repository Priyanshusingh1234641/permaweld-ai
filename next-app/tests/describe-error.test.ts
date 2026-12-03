import { describe, expect, it } from "vitest";
import { ApiError } from "@/lib/api/client";
import { describeError } from "@/lib/utils/error";

// Urgent fix, 2026-12-03, requirement 2: "Error messages must say what
// failed (e.g. 'You don't have permission to save invoices.'), never
// 'view' when it's a save." The real bug was in describeError() itself:
// its 403 branch hard-coded "...permission to view this." for EVERY 403
// and threw away the backend's own detail/error field — so Mani's save
// attempt (a POST, blocked with a specific backend message) was reported
// to her as a VIEW permission problem regardless of what the backend
// actually said.

describe("describeError — 403 prefers the backend's own message", () => {
  it("uses the backend's detail message instead of the old hard-coded 'view' text", () => {
    const err = new ApiError(403, { detail: "Your role does not have permission to create this." });
    expect(describeError(err).description).toBe("Your role does not have permission to create this.");
  });

  it("uses the backend's portal-layer message verbatim (already action-specific)", () => {
    const err = new ApiError(403, {
      detail: "You can view awarded entries but not change them — that is the desk2 desk's work",
    });
    expect(describeError(err).description).toContain("not change them");
  });

  it("falls back to an action-neutral message, never claiming 'view', when the backend sent no detail", () => {
    const err = new ApiError(403, {});
    const description = describeError(err).description;
    expect(description).not.toMatch(/\bview\b/);
    expect(description.length).toBeGreaterThan(0);
  });

  it("also reads the Express-style 'error' field, not just 'detail'", () => {
    const err = new ApiError(403, { error: "Your role does not have permission to delete this." });
    expect(describeError(err).description).toBe("Your role does not have permission to delete this.");
  });

  it("non-403 statuses are unaffected", () => {
    expect(describeError(new ApiError(401, {})).description).toBe("Please sign in again to continue.");
    expect(describeError(new ApiError(429, {})).description).toMatch(/rate-limited/);
    expect(describeError(new ApiError(500, { detail: "boom" })).description).toBe("boom");
    expect(describeError(new ApiError(500, {})).description).toBe("The server rejected this request.");
  });

  it("a non-ApiError throwable still gets a safe generic message", () => {
    expect(describeError(new Error("raw stack trace")).description).toBe("Please try again.");
  });
});
