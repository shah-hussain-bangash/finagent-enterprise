"use client";

import { useActionState } from "react";
import { searchEvidence } from "./search-action";
import type { EvidenceSearchState } from "@/lib/evidence-search-types";
import { safeCaseQueue } from "@/lib/case-return";

const initial: EvidenceSearchState = {};
export function EvidenceSearch({ caseId, queue }: { caseId: string; queue?: string | null }) {
  const [state, action, pending] = useActionState(searchEvidence, initial);
  const safeQueue = safeCaseQueue(queue);
  const evidencePath = (item?: string) => {
    const params = new URLSearchParams({ ...(item ? { item } : {}), ...(safeQueue ? { queue: safeQueue } : {}) });
    return `/cases/${caseId}/evidence${params.size ? `?${params}` : ""}`;
  };
  return <section className="panel"><h3>Search current case evidence</h3>
    <p>Literal text search only; no AI model is used. Results are matches, not findings. Open the original evidence to review full context.</p>
    <form className="evidence-search-form" action={action} aria-busy={pending}><input type="hidden" name="case_id" value={caseId} />
      <label htmlFor="evidence-query">Search text (3–80 characters)</label>{" "}<input id="evidence-query" name="query" required minLength={3} maxLength={80} />{" "}
      <label htmlFor="evidence-source">Evidence source</label>{" "}<select id="evidence-source" name="source_type" defaultValue=""><option value="">All source types</option><option value="CUSTOMER_PROFILE">Customer profile</option><option value="TRANSACTIONS">Transactions</option><option value="KYC_DOCUMENT_LIST">KYC documents</option><option value="SANCTIONS_SUMMARY">Sanctions summary</option><option value="DOCUMENT_EXTRACTION">Document extraction</option></select>{" "}<button type="submit" disabled={pending}>{pending ? "Searching…" : "Search evidence"}</button>
    </form>
    {pending && <p role="status">Searching the current case evidence…</p>}
    {!pending && state.error && <p role="alert">{state.error}</p>}
    {!pending && state.sessionExpired && <p><a href={`/signin?expired=1&returnTo=${encodeURIComponent(evidencePath())}`} target="_blank" rel="noopener noreferrer">Sign in in a new tab</a>, then return here to search again.</p>}
    {!pending && state.matches && <div aria-live="polite"><p>Search scope: {state.sourceType ? state.sourceType.replaceAll("_", " ") : "all source types"}. {state.matches.length} match(es). {state.limited ? "Search limits were reached; results may be incomplete." : "No completeness or risk conclusion is implied."}</p>
      {state.limited && <p>Some evidence or text may not have been searched. <a href={`${evidencePath()}#current-evidence`}>Open the case evidence</a> to inspect the available records directly. Changing the search text does not increase the number of records searched.</p>}
      {state.matches.length === 0 ? <p>No matching text was returned; this does not prove the information is absent.</p> : <ul>{state.matches.map((match, index) => <li key={`${match.evidence_ref}-${index}`}><strong>{match.source_type}</strong> · {match.source_ref} · {match.evidence_ref} · v{match.version_no} · {match.freshness} / {match.completeness}<p>Field: {match.field_path}. Context excerpt{match.excerpt_truncated ? " (truncated)" : ""}: <q>{match.excerpt}</q></p>{/^ev:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(match.evidence_ref) && <p><a href={`${evidencePath(match.evidence_ref.slice(3).toLowerCase())}#evidence-${match.evidence_ref.slice(3).toLowerCase()}`}>Open source evidence →</a></p>}</li>)}</ul>}
    </div>}
  </section>;
}
