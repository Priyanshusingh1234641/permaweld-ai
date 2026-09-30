"use client";
import * as React from "react";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { useSendStockReportMutation, useWhatsappStatus } from "@/hooks/use-reports";

// Port of web/src/pages/Reports.tsx's SendStockReport — this is a REAL
// send (email and/or WhatsApp) to configured recipients, not a preview.
// Preserves the legacy page's native confirm() before sending — the one
// genuinely destructive/irreversible action on this page, deliberately
// not streamlined away.
export function SendStockReport() {
  const status = useWhatsappStatus();
  const [sendEmail, setSendEmail] = React.useState(true);
  const [sendWhatsapp, setSendWhatsapp] = React.useState(false);
  const mutation = useSendStockReportMutation();
  const [result, setResult] = React.useState<{ type: "success" | "error"; text: string } | null>(null);

  async function handleSend() {
    const confirmed = window.confirm(
      `This will send a REAL ${sendEmail ? "email" : ""}${sendEmail && sendWhatsapp ? " and " : ""}${sendWhatsapp ? "WhatsApp message" : ""} to your configured recipients. Continue?`
    );
    if (!confirmed) return;

    setResult(null);
    try {
      const res = await mutation.mutateAsync({ send_email: sendEmail, send_whatsapp: sendWhatsapp });
      const parts: string[] = [];
      if (res.email) parts.push(`Email: ${res.email.success ? "sent" : "failed"}`);
      if (res.whatsapp) parts.push(`WhatsApp: ${res.whatsapp.success ? "sent" : "failed"}`);
      setResult({ type: "success", text: parts.join(", ") || "Done" });
    } catch {
      setResult({ type: "error", text: "Send failed" });
    }
  }

  return (
    <Card className="mb-6">
      <CardHeader>
        <CardTitle>Send Stock Report</CardTitle>
        <CardDescription>
          Sends the stock report as a real email (Gmail) and/or WhatsApp message
          {status.data && ` — active provider: ${status.data.active_provider}`}.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <div className="flex items-center gap-4 text-sm">
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={sendEmail} onChange={(e) => setSendEmail(e.target.checked)} />
            Email
          </label>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={sendWhatsapp} onChange={(e) => setSendWhatsapp(e.target.checked)} disabled={!status.data?.any_configured} />
            WhatsApp {!status.data?.any_configured && "(not configured)"}
          </label>
        </div>
        <Button size="sm" className="mt-3" onClick={handleSend} disabled={mutation.isPending || (!sendEmail && !sendWhatsapp)}>
          {mutation.isPending ? "Sending…" : "Send Now"}
        </Button>
        {result && <p className={`mt-2 text-xs ${result.type === "success" ? "text-success" : "text-danger"}`}>{result.text}</p>}
      </CardContent>
    </Card>
  );
}
