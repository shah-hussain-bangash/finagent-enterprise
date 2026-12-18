import Link from "next/link";
import { Empty, ErrorState, When } from "@/components/ui";
import { api, ApiRequestError, listCases } from "@/lib/api";
import { requireSession } from "@/lib/session";
import { ConnectedCaseNav } from "@/components/ConnectedCaseNav";

export const dynamic = "force-dynamic";
export const metadata = { title: "Recorded sanctions sources | FinAgent Enterprise" };
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
type Source = { evidence_item_id: string; source_type: string; source_ref: string; source_system: string; freshness: string; completeness: string; as_of: string | null; content?: unknown };
const isRecord = (value: unknown): value is Record<string, unknown> => value !== null && typeof value === "object" && !Array.isArray(value);
const STATUSES: Record<string, string> = { NO_MATCH: "No match reported", POTENTIAL_MATCH_PENDING_REVIEW: "Potential match pending review", CONFIRMED_MATCH: "Confirmed match reported by source", NOT_SCREENED: "Not screened" };
function summary(content: unknown) {
  const record = isRecord(content) && isRecord(content.summary) ? content.summary : null;
  const status = typeof record?.screening_status === "string" ? STATUSES[record.screening_status] : undefined;
  const version = typeof record?.list_version === "string" && record.list_version.trim() && record.list_version.length <= 120 ? record.list_version : null;
  const screenedAt = typeof record?.screened_at === "string" && Number.isFinite(Date.parse(record.screened_at)) ? record.screened_at : null;
  return {status, version, screenedAt};
}

export default async function RecordedSanctions({ searchParams }: { searchParams: Promise<{case?: string; cursor?: string}> }) {
  const params = await searchParams;
  const selected = typeof params.case === "string" ? params.case : "";
  const valid = UUID.test(selected);
  const cursor = typeof params.cursor === "string" ? params.cursor : undefined;
  const returnTo = valid ? `/workspace/recorded-sanctions?case=${selected}` : undefined;
  await requireSession(returnTo);
  let cases: Awaited<ReturnType<typeof listCases>> | null = null;
  let caseError: ApiRequestError | null = null;
  let evidence: {items?: unknown} | null = null;
  let evidenceError: ApiRequestError | null = null;
  try { cases = await listCases(undefined, cursor, returnTo); }
  catch (error) { if (!(error instanceof ApiRequestError)) throw error; caseError = error; }
  if (valid) {
    try { evidence = await api<{items?: unknown}>(`/api/v1/cases/${selected}/evidence`, {returnTo}); }
    catch (error) { if (!(error instanceof ApiRequestError)) throw error; evidenceError = error; }
  }
  const sourceList = Array.isArray(evidence?.items) ? evidence.items as unknown[] : null;
  const validSource = (item: unknown): item is Source => isRecord(item) && typeof item.source_type === "string" && typeof item.evidence_item_id === "string" && UUID.test(item.evidence_item_id) && typeof item.source_ref === "string" && typeof item.source_system === "string" && typeof item.freshness === "string" && typeof item.completeness === "string" && (item.as_of === null || typeof item.as_of === "string");
  const sources = sourceList?.filter((item): item is Source => validSource(item) && item.source_type === "SANCTIONS_SUMMARY") ?? null;
  const unreadable = sourceList?.filter(item => !isRecord(item) || typeof item.source_type !== "string" || (item.source_type === "SANCTIONS_SUMMARY" && !validSource(item))).length ?? 0;
  const href = (values: Record<string, string>) => `/workspace/recorded-sanctions?${new URLSearchParams(values)}`;
  return <section className="connected-workspace" aria-labelledby="sanctions-heading">
    <p className="portal-eyebrow">INVESTIGATION / RECORDED SOURCES</p>
    <h1 id="sanctions-heading">Recorded sanctions sources</h1>
    {valid && evidence && <ConnectedCaseNav caseId={selected} active="sanctions" />}
    <div className="panel"><strong>Connected, read-only case evidence</strong><p>Shows recorded sanctions-summary sources for an accessible case. This view does not run screening, verify list coverage, clear a match or make a sanctions decision.</p></div>
    <section className="panel"><h2>Choose an accessible case</h2>
      {caseError && <ErrorState error={caseError} what="Cases" />}
      {cases?.items.length === 0 && <Empty>No cases are available on this page.</Empty>}
      {cases && cases.items.length > 0 && <ul>{cases.items.map(item => <li key={item.case_id}><Link href={href({case: item.case_id, ...(cursor ? {cursor} : {})})}>Case {item.case_id.slice(0, 8)}</Link> · {item.status}</li>)}</ul>}
      {cases?.next_cursor && <p><Link href={href({...(valid ? {case: selected} : {}), cursor: cases.next_cursor})}>Next cases →</Link></p>}
      {cursor && <p><Link href={valid ? href({case: selected}) : "/workspace/recorded-sanctions"}>← First cases</Link></p>}
    </section>
    {selected && !valid && <p role="alert">The selected case identifier is invalid.</p>}
    {valid && <section className="panel"><h2>Recorded sanctions-summary sources</h2>
      {evidenceError && <ErrorState error={evidenceError} what="Case evidence" />}
      {evidence && sources === null && <p role="alert">Sanctions-summary sources are unavailable in this response.</p>}
      {unreadable > 0 && <p role="alert">{unreadable} evidence source record(s) could not be read. Review the original case evidence.</p>}
      {sources?.length === 0 && unreadable === 0 && <Empty>No sanctions-summary source was returned. This does not establish that screening occurred or that no match exists.</Empty>}
      {sources && sources.length > 0 && <ul>{sources.map(item => { const recorded = summary(item.content); return <li key={item.evidence_item_id}>
        <strong>{item.source_ref}</strong> · {item.source_system} · {item.freshness} / {item.completeness} · as of <When iso={item.as_of} />
        {item.freshness === "STALE" && <p role="status" className="warn">This recorded sanctions source is stale. Verify current information before relying on it.</p>}
        {item.freshness !== "STALE" && item.freshness !== "FRESH" && <p role="status" className="warn">The freshness of this sanctions source is unknown. Verify it before relying on it.</p>}
        <p>Source-reported status: <strong>{recorded.status ?? "Unavailable or unrecognized"}</strong> · List version: {recorded.version ?? "Unavailable"} · Screening time: {recorded.screenedAt ? <When iso={recorded.screenedAt} /> : "Unavailable"}.</p>
        <p>These values are recorded source claims, not a current screening result or a decision by this portal. Verify the original evidence and its freshness.</p>
        {UUID.test(item.evidence_item_id) && <p><Link href={`/cases/${selected}/evidence#evidence-${item.evidence_item_id}`}>Open source in case evidence →</Link></p>}
      </li>; })}</ul>}
      <p><Link href={`/workspace/evidence-briefing?${new URLSearchParams({case: selected})}`}>Open full evidence briefing →</Link></p>
    </section>}
  </section>;
}
