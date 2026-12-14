"use client";
import { AlertTriangle, VolumeX } from "lucide-react";
import { useSarvamCredits } from "@/hooks/use-sarvam-credits";

// Owner request, 2026-12-14: "warn me when the Sarvam credit balance is
// low or a TTS call fails with an out-of-credits error, so voice doesn't
// silently stop."
//
// THE SILENT PART IS THE PROBLEM. When credits run out, Sarvam returns a
// 402 and the voice layer falls back to the browser's own speech engine
// (hooks/use-speech-synthesis.ts does this deliberately, so a vendor
// outage never leaves the user with no voice at all). That fallback is
// the right behaviour and it is also why nobody notices: speech keeps
// working, just in a worse voice, indefinitely. Hence a banner.
//
// SHOWN ONLY WHEN THERE IS SOMETHING TO DO. "ok" and "unknown" render
// nothing — a permanent "credits fine" strip is banner blindness, and
// the next real warning would be read as furniture.
export function SarvamCreditBanner() {
  const { data } = useSarvamCredits();
  if (!data) return null;
  if (data.status !== "exhausted" && data.status !== "low") return null;

  const exhausted = data.status === "exhausted";
  const Icon = exhausted ? VolumeX : AlertTriangle;

  return (
    <div
      role="alert"
      data-testid="sarvam-credit-banner"
      className={`rounded-[var(--radius-control)] border px-4 py-3 text-sm ${
        exhausted
          ? "border-destructive/40 bg-destructive/10 text-destructive"
          : "border-warning/40 bg-warning-soft text-warning"
      }`}
    >
      <div className="flex items-start gap-2">
        <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
        <div className="space-y-1">
          <p className="font-medium">{data.headline}</p>
          {/* The wording comes from the BACKEND, not from here, so the
              banner and the alert email can never say different things
              about the same state. */}
          <p className="text-xs opacity-90">{data.note}</p>
          <p className="text-xs opacity-90">
            <span className="font-medium">What to do: </span>
            top up at Sarvam → Settings → Billing.
            {exhausted
              ? " Calls resume immediately — no API key change and no redeploy."
              : " Voice is still working right now."}
          </p>
        </div>
      </div>
    </div>
  );
}
