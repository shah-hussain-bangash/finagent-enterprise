"use client";

import { useState } from "react";
import { previewCaseNoteRetention } from "@/app/actions";
import { SubmitButton } from "@/components/SubmitButton";

type Preview = Awaited<ReturnType<typeof previewCaseNoteRetention>>;

export function CaseNoteRetentionPreview() {
  const [result, setResult] = useState<Preview | null>(null);
  async function preview() {
    try { setResult(await previewCaseNoteRetention()); }
    catch { setResult({error: "The retention preview could not be completed. Try again."}); }
  }
  return <section className="panel" aria-labelledby="notes-retention-heading">
    <h2 id="notes-retention-heading">Case-note retention preview</h2>
    <p>Review eligibility under the approved case-note retention rule. This preview does not delete notes; legal holds are excluded from eligibility.</p>
    <form action={preview}><SubmitButton>Run retention preview</SubmitButton></form>
    {result?.error && <p role="alert">{result.error}</p>}
    {result && !result.error && <div role="status">
      {result.reason ? <p>{result.reason}</p> : <p>Eligible cases: {result.eligibleCases} · Eligible note contents: {result.eligiblePayloads} · Cases under legal hold: {result.heldCases}</p>}
      <p>Evaluated at: {result.evaluatedAt} {result.cutoff && <>· Approved period: {result.retentionDays} days · Case status before: {result.cutoff}</>}</p>
      <p>Results are a point-in-time preview. Note deletion is not implemented.</p>
    </div>}
  </section>;
}
