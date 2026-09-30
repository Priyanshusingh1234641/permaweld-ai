import { ApiError } from "@/lib/api/client";

// Part 16 — API errors must show understandable UI, never a raw stack
// trace. This is the single place that turns any thrown value into safe,
// user-facing copy.
export function describeError(error: unknown): { title: string; description: string } {
  if (error instanceof ApiError) {
    if (error.status === 401) {
      return { title: "Session expired", description: "Please sign in again to continue." };
    }
    if (error.status === 403) {
      return { title: "Access denied", description: "Your role does not have permission to view this." };
    }
    if (error.status === 429) {
      return { title: "Too many requests", description: "This action is rate-limited — please wait a moment and try again." };
    }
    const detail =
      typeof error.body === "object" && error.body !== null && "detail" in error.body
        ? String((error.body as { detail: unknown }).detail)
        : typeof error.body === "object" && error.body !== null && "error" in error.body
        ? String((error.body as { error: unknown }).error)
        : null;
    return {
      title: `Request failed (${error.status})`,
      description: detail ?? "The server rejected this request.",
    };
  }
  return { title: "Something went wrong", description: "Please try again." };
}
