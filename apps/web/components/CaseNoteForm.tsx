"use client";

import { useState } from "react";
import { addCaseNote } from "@/app/actions";
import { SubmitButton } from "@/components/SubmitButton";
import { caseNotePath } from "@/lib/case-note-path";

export function CaseNoteForm({caseId, noteId, previousNotes = [], queue}: {caseId: string; noteId: string; previousNotes?: {note_id: string; created_at: string; body: string | null}[]; queue?: string | null}) {
  const [result, setResult] = useState<{ok: boolean; message: string; uncertain?: boolean; sessionExpired?: boolean} | null>(null);
  const [body, setBody] = useState("");
  const [followUp, setFollowUp] = useState("");
  const path = caseNotePath(caseId, queue);
  async function submit(form: FormData) {
    try { setResult(await addCaseNote(form)); }
    catch { setResult({ok: false, uncertain: true, message: "The outcome is unknown. Refresh the case and check the notes before trying again."}); }
  }
  return <form action={submit} className="panel">
    <input type="hidden" name="case_id" value={caseId} /><input type="hidden" name="note_id" value={noteId} />
    {previousNotes.length > 0 && <><label htmlFor="case-note-followup">Follow-up to (optional)</label><select id="case-note-followup" name="follow_up_to" value={followUp} onChange={(event) => setFollowUp(event.target.value)}><option value="">New note</option>{previousNotes.map((note) => {
      const excerpt = note.body?.replace(/\s+/g, " ").trim();
      const characters = Array.from(excerpt || "Note content unavailable");
      const label = characters.slice(0, 80).join("") + (characters.length > 80 ? "…" : "");
      return <option key={note.note_id} value={note.note_id}>{label} · {note.note_id.slice(0, 8)} · {note.created_at}</option>;
    })}</select><p>To follow up on an older note, open its history page first.</p></>}
    <label htmlFor="case-note-body">Analyst note</label>
    <textarea id="case-note-body" name="body" required minLength={1} maxLength={4000} value={body} onChange={(event) => setBody(event.target.value)} />
    {result?.sessionExpired ? <p role="alert">Your note remains on this page. Copy it before leaving, sign in in a new tab, then reload the case and check the notes before saving again. <a href={`/signin?expired=1&returnTo=${encodeURIComponent(path)}`} target="_blank" rel="noopener noreferrer">Sign in in a new tab</a></p> : !result?.ok && !result?.uncertain && <SubmitButton>Record note</SubmitButton>}
    {result && <p role={result.ok ? "status" : "alert"}>{result.message} {result.ok && <a href={`${path}#case-notes`} onClick={(event) => { event.preventDefault(); window.location.assign(`${caseNotePath(caseId, queue, undefined, Date.now())}#case-notes`); }}>Refresh case notes</a>}{result.uncertain && <> Your note remains on this page. <a href={`${path}#case-notes`} target="_blank" rel="noopener noreferrer">Open recorded notes in a new tab</a></>}</p>}
  </form>;
}
