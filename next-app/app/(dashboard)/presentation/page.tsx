"use client";
import * as React from "react";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { INTELLIGENCE_ROLES } from "@/lib/domain/roles";
import { useBuildPresentationMutation, useGenerateContentMutation } from "@/hooks/use-presentation";
import { downloadBlob } from "@/lib/utils/download";
import { describeError } from "@/lib/utils/error";

// Port of web/src/pages/PresentationMaker.tsx — md-only
// (server/src/routes/presentation.routes.ts). Generate a real AI outline,
// review it, then download a real .pptx built server-side.
//
// KNOWN ENVIRONMENT LIMITATION: this dev environment is missing the
// `pptx` Python package (confirmed live this session — not declared in
// requirements.txt, pre-existing, unrelated to this migration). Both
// endpoints will 500 until that dependency is installed; the error state
// below surfaces that honestly rather than hiding it.
function PresentationMakerContent() {
  usePageHeader("Presentation Maker", "AI-generated PowerPoint from any topic");
  const [topic, setTopic] = React.useState("");
  const [numSlides, setNumSlides] = React.useState(8);
  const generate = useGenerateContentMutation();
  const build = useBuildPresentationMutation();
  const [buildError, setBuildError] = React.useState<string | null>(null);

  async function handleDownload() {
    if (!generate.data) return;
    setBuildError(null);
    try {
      const { blob } = await build.mutateAsync(generate.data);
      downloadBlob(blob, `${(generate.data.title || "Presentation").replace(/\s+/g, "_")}.pptx`);
    } catch (err) {
      setBuildError(describeError(err).description);
    }
  }

  return (
    // UI-match pass (app-wide sweep, batch 13) — same `.ai-workspace`
    // token scope as the other pages. Purely a token-cascade change;
    // the generate/build mutations below are untouched.
    <div className="ai-workspace rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <div className="flex max-w-xl gap-3">
        <Input placeholder="Topic, e.g. Q2 Sales Review" value={topic} onChange={(e) => setTopic(e.target.value)} className="flex-1" />
        <Input type="number" min={3} max={20} className="w-24" value={numSlides} onChange={(e) => setNumSlides(Number(e.target.value))} />
        <Button onClick={() => generate.mutate({ topic, numSlides })} disabled={generate.isPending || !topic}>
          {generate.isPending ? "Generating…" : "Generate"}
        </Button>
      </div>
      {generate.isError && <p className="mt-2 text-sm text-danger">{describeError(generate.error).description}</p>}

      {generate.data && (
        <Card className="mt-6 max-w-2xl">
          <CardContent className="p-5">
            <h3 className="font-display text-lg font-semibold text-foreground">{generate.data.title}</h3>
            {generate.data.subtitle && <p className="mb-3 text-sm text-muted-foreground">{generate.data.subtitle}</p>}
            <div className="space-y-3">
              {generate.data.slides?.map((s, i) => (
                <div key={i} className="rounded-[var(--radius-control)] border border-border bg-surface-muted p-3 text-sm">
                  <b className="text-foreground">{s.title}</b>
                  {s.bullets && (
                    <ul className="mt-1 list-disc pl-5 text-muted-foreground">
                      {s.bullets.map((b, j) => (
                        <li key={j}>{b}</li>
                      ))}
                    </ul>
                  )}
                </div>
              ))}
            </div>
            <Button onClick={handleDownload} disabled={build.isPending} className="mt-4">
              {build.isPending ? "Building…" : "Download PPTX"}
            </Button>
            {buildError && <p className="mt-2 text-sm text-danger">{buildError}</p>}
          </CardContent>
        </Card>
      )}
    </div>
  );
}

export default function PresentationMakerPage() {
  return (
    <RequireRole allow={INTELLIGENCE_ROLES}>
      <PresentationMakerContent />
    </RequireRole>
  );
}
