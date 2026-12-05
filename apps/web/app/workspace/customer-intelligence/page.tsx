import Link from "next/link";
import { Empty, ErrorState, When } from "@/components/ui";
import { api, ApiRequestError, listCases } from "@/lib/api";
import { requireSession } from "@/lib/session";
import { ConnectedCaseNav } from "@/components/ConnectedCaseNav";

export const dynamic = "force-dynamic";
export const metadata = { title: "Recorded customer intelligence | FinAgent Enterprise" };
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
type Source = { evidence_item_id: string; source_type: string; source_ref: string; source_system: string; freshness: string; completeness: string; as_of: string | null; content?: unknown };
const isRecord = (value: unknown): value is Record<string, unknown> => value !== null && typeof value === "object" && !Array.isArray(value);
function profileValue(content: unknown, field: string): string {
  const profile = isRecord(content) && isRecord(content.profile) ? content.profile : null;
  const value = profile?.[field];
  return typeof value === "string" && value.trim().length > 0 && value.length <= 120 ? value : "Unavailable";
}

export default async function CustomerIntelligence({ searchParams }: { searchParams: Promise<{ case?: string; cursor?: string }> }) {
  const params = await searchParams;
  const selected = typeof params.case === "string" ? params.case : "";
  const valid = UUID.test(selected);
  const cursor = typeof params.cursor === "string" ? params.cursor : undefined;
  const returnTo = valid ? `/workspace/customer-intelligence?case=${selected}` : undefined;
  await requireSession(returnTo);
  let cases: Awaited<ReturnType<typeof listCases>> | null = null;
  let caseError: ApiRequestError | null = null;
  let evidence: { items?: unknown } | null = null;
  let evidenceError: ApiRequestError | null = null;
  try { cases = await listCases(undefined, cursor, returnTo); }
  catch (error) { if (!(error instanceof ApiRequestError)) throw error; caseError = error; }
  if (valid) {
    try { evidence = await api<{items?: unknown}>(`/api/v1/cases/${selected}/evidence`, { returnTo }); }
    catch (error) { if (!(error instanceof ApiRequestError)) throw error; evidenceError = error; }
  }
  const sourceList = Array.isArray(evidence?.items) ? evidence.items as unknown[] : null;
  const validSource = (item: unknown): item is Source => isRecord(item) && typeof item.source_type === "string" && typeof item.evidence_item_id === "string" && UUID.test(item.evidence_item_id) && typeof item.source_ref === "string" && typeof item.source_system === "string" && typeof item.freshness === "string" && typeof item.completeness === "string" && (item.as_of === null || typeof item.as_of === "string");
  const profiles = sourceList?.filter((item): item is Source => validSource(item) && item.source_type === "CUSTOMER_PROFILE") ?? null;
  const unreadable = sourceList?.filter(item => !isRecord(item) || typeof item.source_type !== "string" || (item.source_type === "CUSTOMER_PROFILE" && !validSource(item))).length ?? 0;
  const href = (values: Record<string, string>) => `/workspace/customer-intelligence?${new URLSearchParams(values)}`;
  return <section className="connected-workspace" aria-labelledby="customer-intelligence-heading">
    <p className="portal-eyebrow">INVESTIGATION / RECORDED SOURCES</p>
    <h1 id="customer-intelligence-heading">Customer intelligence</h1>
    {valid && evidence && <ConnectedCaseNav caseId={selected} active="customer" />}
    <div className="panel"><strong>Connected, read-only case evidence</strong><p>Shows customer-profile sources recorded for an accessible case. This is not a live customer directory or a complete ownership or risk assessment.</p></div>
    <section className="panel"><h2>Choose an accessible case</h2>
      {caseError && <ErrorState error={caseError} what="Cases" />}
      {cases?.items.length === 0 && <Empty>No cases are available on this page.</Empty>}
      {cases && cases.items.length > 0 && <ul>{cases.items.map(item => <li key={item.case_id}><Link href={href({case: item.case_id, ...(cursor ? {cursor} : {})})}>Case {item.case_id.slice(0, 8)}</Link> · {item.status}</li>)}</ul>}
      {cases?.next_cursor && <p><Link href={href({...(valid ? {case: selected} : {}), cursor: cases.next_cursor})}>Next cases →</Link></p>}
      {cursor && <p><Link href={valid ? href({case: selected}) : "/workspace/customer-intelligence"}>← First cases</Link></p>}
    </section>
    {selected && !valid && <p role="alert">The selected case identifier is invalid.</p>}
    {valid && <section className="panel"><h2>Recorded customer-profile sources</h2>
      {evidenceError && <ErrorState error={evidenceError} what="Case evidence" />}
      {evidence && profiles === null && <p role="alert">Customer-profile sources are unavailable in this response.</p>}
      {unreadable > 0 && <p role="alert">{unreadable} evidence source record(s) could not be read. Review the original case evidence.</p>}
      {profiles?.length === 0 && unreadable === 0 && <Empty>No customer-profile source was returned for this case. This does not establish that no customer data exists.</Empty>}
      {profiles && profiles.length > 0 && <ul>{profiles.map(item => <li key={item.evidence_item_id}>
        <strong>{item.source_ref}</strong> · {item.source_system} · {item.freshness} / {item.completeness} · as of <When iso={item.as_of} />
        {item.freshness === "STALE" && <p role="status" className="warn">This recorded customer source is stale. Verify current information before relying on it.</p>}
        {item.freshness !== "STALE" && item.freshness !== "FRESH" && <p role="status" className="warn">The freshness of this customer source is unknown. Verify it before relying on it.</p>}
        <dl><dt>Customer type</dt><dd>{profileValue(item.content, "customer_type")}</dd>
          <dt>Source-reported KYC status</dt><dd>{profileValue(item.content, "kyc_status")}</dd>
          <dt>Last KYC review date</dt><dd>{profileValue(item.content, "kyc_last_review")}</dd>
          <dt>Residence country</dt><dd>{profileValue(item.content, "residence_country")}</dd></dl>
        <p>These values are recorded source claims and may be incomplete or stale. They are not a current risk assessment.</p>
        {UUID.test(item.evidence_item_id) && <p><Link href={`/cases/${selected}/evidence#evidence-${item.evidence_item_id}`}>Open source in case evidence →</Link></p>}
      </li>)}</ul>}
      <p><Link href={`/workspace/evidence-briefing?${new URLSearchParams({case: selected})}`}>Open full evidence briefing →</Link></p>
    </section>}
  </section>;
}
