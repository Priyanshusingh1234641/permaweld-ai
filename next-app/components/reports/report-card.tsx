"use client";
import * as React from "react";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { downloadReportPdf } from "@/lib/api/reports";
import { downloadBlob } from "@/lib/utils/download";

// Port of web/src/pages/Reports.tsx's ReportCard — a real PDF generated
// server-side and downloaded, never a client-fabricated report.
export function ReportCard({ title, description, path, filename }: { title: string; description: string; path: string; filename: string }) {
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState("");

  async function handleClick() {
    setLoading(true);
    setError("");
    try {
      const { blob } = await downloadReportPdf(path);
      downloadBlob(blob, filename);
    } catch {
      setError("Failed to generate report");
    } finally {
      setLoading(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent>
        <Button size="sm" onClick={handleClick} disabled={loading}>
          {loading ? "Generating…" : "Download PDF"}
        </Button>
        {error && <p className="mt-2 text-xs text-danger">{error}</p>}
      </CardContent>
    </Card>
  );
}
