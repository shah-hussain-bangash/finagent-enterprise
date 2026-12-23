"use client";

import { useState } from "react";
import { reviewQuarantine } from "@/app/actions";
import { SubmitButton } from "@/components/SubmitButton";

export function QuarantineReviewForm({documentId, versionId}: {documentId: string; versionId: string}) {
  const [error, setError] = useState<string | null>(null);
  const [uncertain, setUncertain] = useState(false);
  async function submit(form: FormData) {
    try {
      const result = await reviewQuarantine(form);
      if (result.ok) window.location.assign(`/documents/${documentId}?${new URLSearchParams({ok: result.message})}`);
      else { setError(result.message); setUncertain(Boolean(result.uncertain)); }
    } catch { setUncertain(true); setError("The outcome is uncertain. Reload before trying again."); }
  }
  return <form action={submit} className="stack panel">
    <h2>Record supervisor quarantine review</h2>
    <p>Record your review of this quarantine. The original file will remain quarantined and unavailable for download.</p>
    <input type="hidden" name="document_id" value={documentId} />
    <input type="hidden" name="version_id" value={versionId} />
    {error && <p role="alert">{error}</p>}
    {uncertain ? <a href={`/documents/${documentId}`}>Reload document</a> : <>
      <label htmlFor="quarantine-review-reason">Review note</label>
      <textarea id="quarantine-review-reason" name="reason" minLength={10} maxLength={500} required />
      <SubmitButton>Record review</SubmitButton>
    </>}
  </form>;
}
