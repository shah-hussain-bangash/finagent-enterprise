"use client";

import { useState } from "react";
import { uploadDocument } from "@/app/actions";
import { SubmitButton } from "@/components/SubmitButton";
import { documentUploadReturn } from "@/lib/document-upload-return";

export function UploadDocumentForm({caseId, requestKey, returnPath}: {caseId: string; requestKey: string; returnPath?: string}) {
  const [error, setError] = useState<string | null>(null);
  const [uncertain, setUncertain] = useState(false);
  const [documentType, setDocumentType] = useState("PASSPORT");
  const path = documentUploadReturn(caseId, returnPath);
  function withNotice(kind: "ok" | "error", message: string) {
    return documentUploadReturn(caseId, returnPath, {kind, message});
  }
  function requireReload(message: string) {
    setUncertain(true);
    setError(message);
    const warning = "CONNECTION_ERROR: The outcome may be unknown; check the record before trying again.";
    window.location.assign(withNotice("error", warning));
  }
  async function submit(form: FormData) {
    try {
      const result = await uploadDocument(form);
      if (result.ok) window.location.assign(withNotice("ok", result.message));
      else if (result.uncertain) requireReload(result.message);
      else setError(result.message);
    } catch {
      requireReload("Could not confirm the request.");
    }
  }
  return <form action={submit} className="stack panel">
    <input type="hidden" name="case_id" value={caseId} />
    <input type="hidden" name="key" value={requestKey} />
    {error && <p role="alert">{error} {uncertain && <>Check the recorded documents before another action. <a href={path}>Reload documents</a></>}</p>}
    {error?.startsWith("SESSION_EXPIRED:") && <p><a href={`/signin?expired=1&returnTo=${encodeURIComponent(path)}`} target="_blank" rel="noopener noreferrer">Sign in in a new tab</a>, then return here to retry.</p>}
    {error?.startsWith("MFA_REQUIRED:") && <p><a href="/security" target="_blank" rel="noopener noreferrer">Open account security in a new tab</a>, then return here to retry.</p>}
    {!uncertain && <>
      <label htmlFor="file">File ({documentType === "CHEQUE" ? "PDF or DOCX" : "PDF, DOCX or CSV"}; up to 20 MiB; scanned before use)</label>
      <input id="file" name="file" type="file" accept={documentType === "CHEQUE" ? ".pdf,.docx" : ".pdf,.docx,.csv"} required />
      <label htmlFor="document_type">Document type</label>
      <select id="document_type" name="document_type" value={documentType} onChange={(event) => setDocumentType(event.target.value)}>
        <option value="PASSPORT">Passport</option>
        <option value="PROOF_OF_ADDRESS">Proof of address</option>
        <option value="BANK_STATEMENT">Bank statement</option>
        <option value="SOURCE_OF_FUNDS">Source of funds</option>
        <option value="CHEQUE">Cheque (synthetic PDF or DOCX)</option>
        <option value="OTHER">Other</option>
      </select>
      {documentType === "CHEQUE" && <div className="muted" id="cheque-guidance">
        <p>Use a synthetic PDF or DOCX. Image-only PDFs require optional local OCR, which is disabled by default. Cheque photos are not supported. A person must verify extracted values.</p>
        <p>Use one labeled field per line: Cheque number, Cheque date, Cheque amount, Payee and Bank name. Use an unambiguous date such as 2026-01-12 and include a currency, for example AED 100.00.</p>
        <p><a href="/synthetic-cheque-sample.pdf" download>Download a synthetic cheque sample (PDF)</a>, then choose it above. The sample contains fictional information only.</p>
        <p><a href="/synthetic-scanned-cheque.pdf" download>Download the synthetic scanned cheque sample (PDF)</a>. Local OCR must be configured before this image-only sample can be read.</p>
      </div>}
      <SubmitButton>Upload</SubmitButton>
    </>}
  </form>;
}
