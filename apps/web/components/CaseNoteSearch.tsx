"use client";

import { useActionState, useState } from "react";
import Link from "next/link";
import { searchCaseNotes } from "@/app/cases/[id]/note-search-action";

export function CaseNoteSearch({ caseId }: { caseId: string }) {
  const [state, action, pending] = useActionState(searchCaseNotes, {});
  const [query, setQuery] = useState("");
  const showResults = !pending && state.items && state.searchedQuery === query.trim();
  return <section aria-label="Search case notes">
    <form action={action}>
      <input type="hidden" name="case_id" value={caseId} />
      <label htmlFor="note-search">Search note text</label>{" "}
      <input id="note-search" name="query" minLength={3} maxLength={80} required value={query} onChange={(event) => setQuery(event.target.value)} />{" "}
      <button type="submit" disabled={pending}>{pending ? "Searching…" : "Search notes"}</button>
    </form>
    <p><small>Searches available note content in this case. Enter 3–80 characters.</small></p>
    {state.error && <p role="alert">{state.error} {state.sessionExpired && <Link href={`/signin?${new URLSearchParams({ returnTo: `/cases/${caseId}` })}`}>Sign in</Link>}</p>}
    {showResults && <div aria-live="polite"><p>{state.items!.length} matching notes{state.limited ? "; showing the first 20. Refine your search." : "."}</p>
      <ul>{state.items!.map((note) => <li key={note.note_id}><p style={{whiteSpace: "pre-wrap"}}>{note.body}</p><small>Author {note.author_id} · {note.created_at} · <Link href={`/cases/${caseId}?${new URLSearchParams({ notes_focus: note.note_id })}#note-${note.note_id}`}>Open note in history</Link></small></li>)}</ul>
    </div>}
  </section>;
}
