"use client";

import { useState } from "react";
import { correctDocumentType } from "@/app/actions";
import { SubmitButton } from "@/components/SubmitButton";

export function CorrectDocumentTypeForm({documentId, recordVersion}: {documentId: string; recordVersion: number}) {
  const [error, setError] = useState<string | null>(null);
  const [uncertain, setUncertain] = useState(false);
  async function submit(form: FormData) {
    try {
      const result = await correctDocumentType(form);
      if (result.ok) window.location.assign(`/documents/${documentId}?${new URLSearchParams({ok: result.message})}`);
      else if (result.uncertain) { setUncertain(true); setError("The outcome is uncertain. Reload this document before trying again."); }
      else setError(result.message);
    } catch { setUncertain(true); setError("The outcome is uncertain. Reload this document before trying again."); }
  }
  return <form action={submit} className="stack panel">
    <h2>Correct document type</h2>
    <p>The original is retained. A new version will be scanned and processed, and the correction will be recorded in the audit history.</p>
    <input type="hidden" name="document_id" value={documentId} />
    <input type="hidden" name="record_version" value={recordVersion} />
    {error && <p role="alert">{error} {uncertain && <a href={`/documents/${documentId}`}>Reload document</a>}</p>}
    {!uncertain && <><label htmlFor="correct-document-type">Correct type</label>
      <select id="correct-document-type" name="document_type" defaultValue="CHEQUE">
        <option value="CHEQUE">Cheque</option><option value="PASSPORT">Passport</option><option value="PROOF_OF_ADDRESS">Proof of address</option><option value="BANK_STATEMENT">Bank statement</option><option value="SOURCE_OF_FUNDS">Source of funds</option><option value="OTHER">Other</option>
      </select>
      <label htmlFor="type-correction-reason">Reason for correction</label><input id="type-correction-reason" name="reason" minLength={10} maxLength={300} required />
      <SubmitButton>Correct document type</SubmitButton></>}
  </form>;
}
