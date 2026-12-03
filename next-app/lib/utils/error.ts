import { ApiError } from "@/lib/api/client";

// Part 16 — API errors must show understandable UI, never a raw stack
// trace. This is the single place that turns any thrown value into safe,
// user-facing copy.
//
// Urgent fix, 2026-12-03: the 403 branch used to hard-code "Your role
// does not have permission to view this." for EVERY 403, discarding
// whatever specific message the backend actually sent — so a blocked
// SAVE/EDIT/DELETE was told the user couldn't "view" it, and the
// carefully-worded backend messages (e.g. "You can view awarded entries
// but not change them — that is the desk2 desk's work", or the
// middleware's own now action-aware "...permission to create this.")
// never reached anyone. detail() is now extracted once and preferred for
// every status, including 403; the hard-coded string survives only as a
// last-resort fallback for a 403 that genuinely carries no detail, and
// even that no longer claims the action was "view".
function detail(body: unknown): string | null {
  if (typeof body !== "object" || body === null) return null;
  if ("detail" in body) return String((body as { detail: unknown }).detail);
  if ("error" in body) return String((body as { error: unknown }).error);
  return null;
}

export function describeError(error: unknown): { title: string; description: string } {
  if (error instanceof ApiError) {
    if (error.status === 401) {
      return { title: "Session expired", description: "Please sign in again to continue." };
    }
    if (error.status === 403) {
      return {
        title: "Access denied",
        description: detail(error.body) ?? "Your role does not have permission to do this.",
      };
    }
    if (error.status === 429) {
      return { title: "Too many requests", description: "This action is rate-limited — please wait a moment and try again." };
    }
    return {
      title: `Request failed (${error.status})`,
      description: detail(error.body) ?? "The server rejected this request.",
    };
  }
  return { title: "Something went wrong", description: "Please try again." };
}
