"use client";

import { useState } from "react";
import { createExport } from "@/app/actions";
import { SubmitButton } from "@/components/SubmitButton";

export function ExportReportForm({ caseId, version }: { caseId: string; version: number }) {
  const [result, setResult] = useState<{ok: boolean; exportId?: string; message: string; uncertain?: boolean} | null>(null);
  async function submit(form: FormData) {
    try {
      const response = await createExport(form);
      setResult(response);
      if (response.ok && response.exportId) {
        window.location.assign(`/exports/${encodeURIComponent(response.exportId)}`);
      }
    } catch {
      setResult({ok: false, uncertain: true, message: "Could not confirm the export. Check the recorded activity before trying again."});
    }
  }
  return <form action={submit} className="inline panel">
    <input type="hidden" name="case_id" value={caseId} />
    <input type="hidden" name="version_no" value={version} />
    {!result?.uncertain && <SubmitButton>Export this version</SubmitButton>}
    <span className="muted">Reviewers and supervisors only. Unapproved versions carry a DRAFT watermark.</span>
    {result && <p role={result.ok ? "status" : "alert"}>{result.message} {result.ok && result.exportId && <a href={`/exports/${encodeURIComponent(result.exportId)}`}>Download the export</a>}</p>}
  </form>;
}
